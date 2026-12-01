"""Evalúa la cuadrícula de pesos de CLIVI sin cambiar el algoritmo operativo."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from calibracion_prioridad import (
    CAPACIDADES, CORTES, FOTO, UMBRALES, preparar_foto, riesgo_primera_atencion, tasa,
)
from preparacion_datos import leer_csv, limpiar_solicitudes
from priorizacion import MINUTOS_MAXIMA_ESPERA, PUNTOS_ESPERA_CRITICA, TRAMOS_ESPERA


PESOS = np.array([(s, w, 100 - s - w) for s in range(101) for w in range(101 - s)])
BASE = int(np.flatnonzero((PESOS == [50, 40, 10]).all(axis=1))[0])
CURVAS = ("tramos", "lineal_SLO", "percentil", "lineal_P90", "log_P50")
ESTADOS = {"actual": 0.5, "binario": 0.0}
TOLERANCIAS = (0, 30, 60)
COLUMNAS_PESOS = ("estado", "espera", "canal")
OBJETIVOS = ("min_espera_relativa_FIFO", "min_senal_comercial_relativa", "max_brecha_canal_vs_FIFO")
OBJETIVOS_LOCALES = ("espera_relativa_FIFO", "senal_comercial_relativa", "brecha_canal_vs_FIFO")


def curva_espera(curva, espera, h_min, prefijo):
    """Puntuación interna en [0, 1] para una primera atención."""
    if curva == "tramos":
        puntos = np.full_like(espera, TRAMOS_ESPERA[0][1], dtype=float)
        for minimo, valor in TRAMOS_ESPERA[1:]:
            puntos[espera >= minimo] = valor
        puntos[espera > MINUTOS_MAXIMA_ESPERA] = PUNTOS_ESPERA_CRITICA
        return puntos / PUNTOS_ESPERA_CRITICA
    if curva == "percentil":
        return np.searchsorted(prefijo, espera, side="right") / len(prefijo)
    if curva == "log_P50":
        p50 = np.quantile(prefijo, 0.5)
        return np.log1p(np.minimum(espera, h_min) / p50) / np.log1p(h_min / p50)
    escala = np.quantile(prefijo, 0.9) if curva == "lineal_P90" else h_min
    return np.minimum(espera / escala, 1)


def sensibilidad_minima(curva, h_min, delta, prefijo):
    """Menor ventaja de espera a distancia delta en el rango no crítico."""
    if delta == 0:
        return 0.0
    if curva == "lineal_SLO":
        return delta / h_min
    if curva in ("lineal_P90", "log_P50"):
        a, b = curva_espera(curva, np.array([h_min - delta, h_min]), h_min, prefijo)
        return float(b - a)

    # En una escalera el incremento solo cambia cuando cualquiera de los dos
    # extremos cruza un salto. Se prueban los límites y ambos lados de cada salto.
    saltos = (np.array([m for m, _ in TRAMOS_ESPERA[1:]] + [MINUTOS_MAXIMA_ESPERA])
              if curva == "tramos" else prefijo)
    puntos = np.r_[0, h_min - delta, saltos, saltos - delta]
    muestras = np.clip((puntos[:, None] + [-1e-7, 0, 1e-7]).ravel(), 0, h_min - delta)
    diferencias = curva_espera(curva, muestras + delta, h_min, prefijo)
    diferencias -= curva_espera(curva, muestras, h_min, prefijo)
    return float(max(0, diferencias.min()))


def restricciones(curva, seguimiento, prefijo, umbrales):
    tablas = {}
    estado, espera, canal = PESOS.T
    for delta in TOLERANCIAS:
        acumulado = np.ones(len(PESOS), dtype=bool)
        detalles = []
        for horas in umbrales:
            h = horas * 60
            inicio = curva_espera(curva, np.array([0.0]), h, prefijo)[0]
            minimo = sensibilidad_minima(curva, h, delta, prefijo)
            primera_antes = (1 - seguimiento) * estado + inicio * espera > canal
            demora_acotada = canal <= espera * minimo + 1e-12
            factibles = primera_antes & demora_acotada
            acumulado &= factibles
            detalles.append({
                "h": horas, "ventaja_minima": minimo, "factibles": int(factibles.sum()),
                "max_canal": int(canal[factibles].max()) if factibles.any() else None,
            })
        tablas[delta] = (acumulado, detalles)
    return tablas


def ordenar(espera, c, curva, seguimiento, h_min, prefijo):
    primera = ~np.isnan(espera)
    critica = espera > h_min
    s = np.where(primera, 1.0, seguimiento)
    w = np.where(primera, curva_espera(curva, np.nan_to_num(espera), h_min, prefijo), 0)
    resto = np.flatnonzero(~critica)
    pesos_estado, pesos_espera, pesos_canal = PESOS.T[:, :, None]
    score = pesos_estado * s[resto] + pesos_espera * w[resto] + pesos_canal * c[resto]
    ranking = resto[np.argsort(-np.round(score, 12), axis=1, kind="stable")]
    prefijo_critico = np.broadcast_to(np.flatnonzero(critica), (len(PESOS), int(critica.sum())))
    return np.concatenate([prefijo_critico, ranking], axis=1)


def oportunidad_maxima(c, critica, primera, k):
    criticas = np.flatnonzero(critica)[:k]
    ordinarias = np.sort(c[primera & ~critica])[::-1][:k - len(criticas)]
    seguimientos = np.sort(c[~primera])[::-1][:k - len(criticas) - len(ordinarias)]
    return float(c[criticas].sum() + ordinarias.sum() + seguimientos.sum())


def correlacion_posiciones(orden, referencia):
    n = len(referencia)
    if n < 2:
        return np.ones(len(orden))
    posicion = np.empty(n, dtype=int)
    posicion[referencia] = np.arange(n)
    distancia = posicion[orden] - np.arange(n)
    return 1 - 6 * np.square(distancia).sum(axis=1) / (n * (n**2 - 1))


def diagnostico_plan(orden, lex, base, espera, c, critica, canales, k):
    plan = orden[:k]
    w = espera[plan]
    conocidas = w[~np.isnan(w)]
    seleccion = set(plan)
    coincidencias = len(seleccion.intersection(lex[:k]))
    coincidencias_a = len(seleccion.intersection(base[:k]))
    primera = ~np.isnan(espera)
    max_c = oportunidad_maxima(c, critica, primera, k)
    return {
        "k": k,
        "criticas_en_plan": int(critica[plan].sum()),
        "criticas_fuera": int(critica.sum() - critica[plan].sum()),
        "cobertura_criticas": int(critica[plan].sum()) / int(critica.sum()) if critica.any() else None,
        "primeras_en_plan": len(conocidas),
        "primeras_fuera": int(primera.sum()) - len(conocidas),
        "cobertura_primeras": len(conocidas) / int(primera.sum()) if primera.any() else None,
        "suma_horas": float(conocidas.sum() / 60),
        "mediana_horas": float(np.median(conocidas) / 60) if len(conocidas) else None,
        "top_comun_lex": coincidencias,
        "top_comun_A": coincidencias_a,
        "jaccard_lex": coincidencias / (len(seleccion.union(lex[:k]))) if len(plan) else None,
        "spearman_lex": float(correlacion_posiciones(orden[None, :], lex)[0]),
        "spearman_A": float(correlacion_posiciones(orden[None, :], base)[0]),
        "senal_comercial": float(c[plan].sum() / max_c) if max_c else None,
        "primeras_por_canal": {
            str(canal): int(((canales[plan] == canal) & primera[plan]).sum())
            for canal in np.unique(canales[primera])
        },
    }


def resumen_candidato(estudio, prefijo, curva, seguimiento):
    n = len(PESOS)
    minimo_espera = np.ones(n)
    minimo_comercial = np.ones(n)
    max_desplazamiento = np.zeros(n)
    minimo_top = np.ones(n)
    minimo_spearman = np.ones(n)
    minimo_spearman_base = np.ones(n)
    minimo_primeras = np.ones(n)
    mismo_orden = np.ones(n, dtype=bool)
    mismo_plan = np.ones(n, dtype=bool)
    local = {}
    for normal in estudio:
        nombre, h, espera, c, canales, lex, base = normal
        criticas = espera > h * 60
        primera = ~np.isnan(espera)
        ranking = ordenar(espera, c, curva, seguimiento, h * 60, prefijo)
        mismo_orden &= (ranking == lex).all(axis=1)
        minimo_spearman = np.minimum(minimo_spearman, correlacion_posiciones(ranking, lex))
        minimo_spearman_base = np.minimum(minimo_spearman_base, correlacion_posiciones(ranking, base))
        for k in CAPACIDADES:
            plan = ranking[:, :k]
            elegidas_lex = lex[:k]
            suma_lex = float(np.nansum(espera[elegidas_lex]))
            espera_relativa = np.ones(n)
            if suma_lex:
                horas = np.nansum(espera[plan], axis=1)
                espera_relativa = horas / suma_lex
                minimo_espera = np.minimum(minimo_espera, espera_relativa)
            mejor = oportunidad_maxima(c, criticas, primera, k)
            comercio_relativo = np.ones(n)
            if mejor:
                comercio_relativo = c[plan].sum(axis=1) / mejor
                minimo_comercial = np.minimum(minimo_comercial, comercio_relativo)
            if primera.any():
                minimo_primeras = np.minimum(minimo_primeras, primera[plan].sum(axis=1) / primera.sum())
            comunes = np.isin(plan, elegidas_lex).sum(axis=1)
            minimo_top = np.minimum(minimo_top, comunes / (2 * len(elegidas_lex) - comunes))
            mismo_plan &= comunes == len(elegidas_lex)
            brecha_peor = np.zeros(n)
            for canal in np.unique(canales[primera]):
                grupo = (canales == canal) & primera
                brecha = (grupo[elegidas_lex].sum() - grupo[plan].sum(axis=1)) / grupo.sum()
                brecha_peor = np.maximum(brecha_peor, brecha)
            max_desplazamiento = np.maximum(max_desplazamiento, brecha_peor)
            if nombre in ("pocas_criticas", "atraso_bajo") and h == 24 and k == 25:
                local[nombre] = pd.DataFrame({
                    "espera_relativa_FIFO": espera_relativa,
                    "senal_comercial_relativa": comercio_relativo,
                    "brecha_canal_vs_FIFO": brecha_peor,
                    "mismos_planes_FIFO": comunes == len(elegidas_lex),
                    "mismo_orden_FIFO": (ranking == lex).all(axis=1),
                }).round(10)
    resumen = pd.DataFrame({
        "min_espera_relativa_FIFO": minimo_espera,
        "min_senal_comercial_relativa": minimo_comercial,
        "max_brecha_canal_vs_FIFO": max_desplazamiento,
        "min_cobertura_primeras": minimo_primeras,
        "min_jaccard_FIFO": minimo_top,
        "min_spearman_FIFO": minimo_spearman,
        "min_spearman_A": minimo_spearman_base,
        "mismo_orden_FIFO": mismo_orden,
        "mismos_planes_FIFO": mismo_plan,
    }).round(10)
    return resumen, local


def estadisticas_pesos(x):
    return {
        "n": len(x),
        "positivos_canal": int(x["canal"].gt(0).sum()),
        "mismos_planes_FIFO": int(x["mismos_planes_FIFO"].sum()),
        "mismo_orden_FIFO": int(x["mismo_orden_FIFO"].sum()),
        "rangos": {k: [int(x[k].min()), int(x[k].max())] for k in COLUMNAS_PESOS} if len(x) else None,
    }


def pareto(tabla, objetivos=OBJETIVOS):
    grupos = tabla.groupby(list(objetivos), sort=False)
    puntos = grupos.size().index.to_numpy()
    matriz = np.array(puntos.tolist(), dtype=float)
    if not len(matriz):
        return []
    matriz[:, -1] *= -1
    # Dominancia no compensatoria. Las filas con tres métricas iguales se agrupan.
    pendientes = np.ones(len(matriz), dtype=bool)
    for i, punto in enumerate(matriz):
        if pendientes[i]:
            subordinados = (punto >= matriz).all(axis=1) & (punto > matriz).any(axis=1)
            pendientes &= ~subordinados
    return [
        {**dict(zip(objetivos, punto)), **estadisticas_pesos(grupos.get_group(punto))}
        for punto in puntos[pendientes]
    ]


def pesos_informativos(x):
    rango = np.ptp(x, axis=0)
    variables = rango > 0
    salida = {}
    if not variables.any():
        return salida
    z = (x[:, variables] - x[:, variables].min(axis=0)) / rango[variables]
    p = z / z.sum(axis=0)
    entropia = -np.sum(p * np.log(np.where(p > 0, p, 1)), axis=0) / np.log(len(z))
    r = np.atleast_2d(np.corrcoef(z, rowvar=False))
    critic = z.std(axis=0) * (1 - r).sum(axis=1) if z.shape[1] > 1 else np.ones(1)
    for nombre, info in [("entropia", 1 - entropia), ("critic", np.maximum(critic, 0))]:
        valores = np.zeros(len(variables))
        if info.sum() > 1e-12:
            valores[variables] = 100 * info / info.sum()
            salida[nombre] = dict(zip(COLUMNAS_PESOS, valores.round(4).tolist()))
        else:
            salida[nombre] = None
    return salida


def fuentes_canal(datos):
    ventas = datos["resultado"].eq("venta").fillna(False)
    tabla = ventas.groupby(datos["canal"]).agg(["sum", "size"])
    posterior = (tabla["sum"] + 0.5) / (tabla["size"] + 1)
    return {
        str(canal): {
            **tasa(int(fila["sum"]), int(fila["size"])),
            "score_actual": float(fila["sum"] / fila["size"] / (tabla["sum"] / tabla["size"]).max()),
            "score_jeffreys": float(posterior.loc[canal] / posterior.max()),
        }
        for canal, fila in tabla.iterrows()
    }


def analizar(datos, detalle=None):
    datos = datos.copy()
    minutos = (datos["primer_contacto"] - datos["fecha_registro"]).dt.total_seconds() / 60
    datos["minutos"] = minutos.where(minutos.ge(0))
    inicial = CORTES[0]
    prefijo = np.sort(datos.loc[
        datos["fecha_registro"].le(inicial - pd.Timedelta(days=2))
        & datos["primer_contacto"].le(inicial), "minutos",
    ].dropna().to_numpy(dtype=float))
    if not len(prefijo) or np.median(prefijo) <= 0:
        raise ValueError("El prefijo requiere tiempos observados y mediana positiva.")

    foto, _ = preparar_foto(datos, FOTO)
    por_alta = foto.sort_values(["alta", "lead_id"])
    w_foto = por_alta["espera_minutos"].to_numpy(dtype=float)
    c = por_alta["c"].to_numpy(dtype=float)
    canales = por_alta["canal"].fillna("(sin canal)").to_numpy(str)
    primera = ~np.isnan(w_foto)
    # Mismo stock conocido en la foto; solo se comprime la escala de espera.
    muestras = {
        "foto": w_foto,
        "pocas_criticas": w_foto * (24 * 60 / np.nanquantile(w_foto, 0.95)),
        "atraso_bajo": w_foto * (12 * 60 / np.nanmax(w_foto)),
    }
    lex = np.r_[np.flatnonzero(primera), np.flatnonzero(~primera)]
    estudio, casos = [], {}
    for nombre, espera in muestras.items():
        casos[nombre] = {}
        for h in UMBRALES:
            a = ordenar(espera, c, "tramos", ESTADOS["actual"], h * 60, prefijo)[BASE]
            if nombre == "foto" and h == 24:
                assert por_alta.index[a].equals(foto.index), "La referencia A debe coincidir con la app."
            critica = espera > h * 60
            assert np.array_equal(a[:critica.sum()], np.flatnonzero(critica))
            estudio.append((nombre, h, espera, c, canales, lex, a))
            casos[nombre][h] = {
                "criticas": int(critica.sum()), "primeras": int(primera.sum()), "n": len(espera),
                "lex": [diagnostico_plan(lex, lex, a, espera, c, critica, canales, k) for k in CAPACIDADES],
                "A": [diagnostico_plan(a, lex, a, espera, c, critica, canales, k) for k in CAPACIDADES],
            }
        x = np.column_stack([np.where(primera, 1, 0.5),
                             np.nan_to_num(curva_espera("lineal_SLO", espera, 1440, prefijo)), c])
        casos[nombre]["pesos_informativos"] = pesos_informativos(x)

    historico = {}
    for corte in CORTES:
        riesgo = riesgo_primera_atencion(datos, corte).sort_values(["alta", "lead_id"])
        espera = riesgo["espera_minutos"].to_numpy(dtype=float)
        n = len(riesgo)
        comunes = np.arange(n)
        canales_hist = riesgo["canal"].fillna("(sin canal)").to_numpy(str)
        # Todas son primeras atenciones y c=0. Toda curva es monótona, los
        # pesos son no negativos y el desempate es por alta. Hay un solo orden.
        historico[str(corte)] = {
            "n": n, "pesos_con_orden_FIFO_por_curva_estado": len(PESOS),
            "umbrales": {
                h: [diagnostico_plan(comunes, comunes, comunes, espera, np.zeros(n),
                                     espera > h * 60, canales_hist, k) for k in CAPACIDADES]
                for h in UMBRALES
            },
        }

    familias, tablas = {}, []
    locales = {"pocas_criticas": [], "atraso_bajo": []}
    for curva in CURVAS:
        for estado, seguimiento in ESTADOS.items():
            resultados, local = resumen_candidato(estudio, prefijo, curva, seguimiento)
            resultados[list(COLUMNAS_PESOS)] = PESOS
            resultados["curva"], resultados["escala_estado"] = curva, estado
            familia = {}
            for delta, (mascara, por_h) in restricciones(curva, seguimiento, prefijo, UMBRALES).items():
                resultados[f"factible_{delta}m"] = mascara
                familia[delta] = {
                    **estadisticas_pesos(resultados.loc[mascara]),
                    "por_umbral": por_h,
                }
            familias[f"{curva}/{estado}"] = familia
            tablas.append(resultados)
            factible_24 = restricciones(curva, seguimiento, prefijo, [24])[60][0]
            for nombre, metricas in local.items():
                metricas[list(COLUMNAS_PESOS)] = PESOS
                locales[nombre].append(metricas.loc[factible_24])
    tabla = pd.concat(tablas, ignore_index=True)
    if detalle is not None:
        tabla.to_csv(detalle, index=False, encoding="utf-8-sig")

    return {
        "pesos_explorados_por_familia": len(PESOS),
        "configuraciones": len(tabla),
        "prefijo": {"corte": str(inicial), "n": len(prefijo), "p50_min": float(np.quantile(prefijo, 0.5)),
                    "p90_min": float(np.quantile(prefijo, 0.9))},
        "canales_foto": fuentes_canal(datos),
        "escenarios_foto": casos,
        "cortes_fechados": historico,
        "familias": familias,
        "frentes": {delta: pareto(tabla.loc[tabla[f"factible_{delta}m"]]) for delta in TOLERANCIAS},
        "frentes_locales_24h_60min_25cupos": {
            nombre: pareto(pd.concat(filas), OBJETIVOS_LOCALES) for nombre, filas in locales.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", nargs="?", type=Path,
                        default=Path(__file__).with_name("data") / "leads_ficticios.csv")
    parser.add_argument("--detalle", type=Path, help="CSV opcional con una fila por combinación y escala.")
    args = parser.parse_args()
    try:
        datos, _ = limpiar_solicitudes(leer_csv(args.solicitudes))
        if datos["lead_id"].isna().any() or datos["lead_id"].duplicated().any():
            raise ValueError("Se requieren IDs de solicitud completos y únicos.")
        informe = analizar(datos, args.detalle)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(json.dumps(informe, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
