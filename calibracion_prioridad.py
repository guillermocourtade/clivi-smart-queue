"""Compara políticas de atención sobre la fotografía y sobre cortes fechados."""

import argparse
import json
from math import floor, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

from preparacion_datos import leer_csv, limpiar_gasto, limpiar_solicitudes
from priorizacion import (
    CONFIGURACION_HISTORICA,
    MINUTOS_MAXIMA_ESPERA,
    PUNTOS_ESPERA_CRITICA,
    TRAMOS_ESPERA,
    generar_cola,
)


FOTO = pd.Timestamp("2026-11-28 09:00")
CORTES = pd.date_range("2026-10-05 09:00", "2026-11-09 09:00", freq="7D")
CAPACIDADES = (10, 25, 50, 100)
UMBRALES = (4, 12, 24, 48, 72)
H_REF = CONFIGURACION_HISTORICA.horas_criticas
PESOS = ((50, 40, 10), (50, 50, 0), (60, 35, 5), (40, 40, 20), (30, 20, 50))
POLITICAS = ("A", "B", "C", "D", "E")
CANALES_AUDITADOS = ("TikTok", "Meta", "Google", "Referido", "Orgánico")
TRAMOS = ("<15 min", "15–<60 min", "1–<4 h", "4–24 h", ">24 h")


def tasa(ventas, total):
    """Intervalo de Wilson de 95 %, con denominador explícito."""
    if not total:
        return {"n": 0, "eventos": 0, "tasa": None, "ic95": None}
    p = ventas / total
    z = 1.959963984540054
    centro = (p + z**2 / (2 * total)) / (1 + z**2 / total)
    radio = z * sqrt(p * (1 - p) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return {
        "n": int(total),
        "eventos": int(ventas),
        "tasa": float(p),
        "ic95": [max(0.0, centro - radio), min(1.0, centro + radio)],
    }


def tasas_por(grupos, ventas):
    tabla = ventas.groupby(grupos, observed=True).agg(["sum", "size"])
    return {str(grupo): tasa(fila["sum"], fila["size"]) for grupo, fila in tabla.iterrows()}


def percentiles(valores):
    if valores.empty:
        return {}
    return {f"p{q}": float(valores.quantile(q / 100)) for q in (10, 25, 50, 75, 90, 95, 100)}


def contraste_agrupado(datos):
    """Remuestrea teléfonos completos para el contraste <60 min frente a >=60."""
    temprano = datos["minutos"].lt(60)
    ventas = datos["resultado"].eq("venta")
    sin_telefono = pd.Series("sin-dato-" + datos.index.astype(str), index=datos.index)
    clave = datos["telefono_normalizado"].fillna(sin_telefono)
    conteos = pd.DataFrame({
        "temprano": temprano,
        "venta_temprana": ventas & temprano,
        "tarde": ~temprano,
        "venta_tardia": ventas & ~temprano,
    }).groupby(clave).sum().to_numpy()
    n1, v1, n2, v2 = conteos.sum(axis=0)
    if not n1 or not n2:
        return None
    rng = np.random.default_rng(20261128)
    n1_b, v1_b, n2_b, v2_b = conteos[rng.integers(len(conteos), size=(2000, len(conteos)))].sum(axis=1).T
    validos = (n1_b > 0) & (n2_b > 0)
    diferencias = v1_b[validos] / n1_b[validos] - v2_b[validos] / n2_b[validos]
    return {
        "antes_60": tasa(v1, n1),
        "desde_60": tasa(v2, n2),
        "diferencia": float(v1 / n1 - v2 / n2),
        "ic95_diferencia_por_telefono": np.quantile(diferencias, [0.025, 0.975]).tolist(),
        "grupos_remuestreados": len(conteos),
    }


def describir(datos, foto):
    ventas = datos["resultado"].eq("venta").fillna(False)
    contactadas = datos.loc[datos["minutos"].notna()]
    tramos = pd.Series(
        np.select(
            [contactadas.minutos.lt(15), contactadas.minutos.lt(60),
             contactadas.minutos.lt(240), contactadas.minutos.le(1440)],
            TRAMOS[:-1], default=TRAMOS[-1],
        ), index=contactadas.index,
    )
    por_tramo = tasas_por(tramos, ventas.loc[contactadas.index])
    cortes_cuartiles = sorted(set(contactadas["minutos"].quantile([0, 0.25, 0.50, 0.75, 1]).dropna()))
    por_cuartil = []
    if len(cortes_cuartiles) >= 2:
        cuartiles = pd.cut(contactadas["minutos"], cortes_cuartiles, include_lowest=True)
        por_cuartil = list(tasas_por(cuartiles, ventas.loc[contactadas.index]).values())
    por_canal = tasas_por(datos["canal"].fillna("(sin canal)"), ventas)
    cruce = {
        str(canal): tasas_por(
            grupo["minutos"].lt(60).map({True: "<60 min", False: ">=60 min"}),
            ventas.loc[grupo.index],
        )
        for canal, grupo in contactadas.groupby("canal", dropna=False)
    }
    madurez = (foto - datos["fecha_registro"]).dt.total_seconds() / 60
    altas = datos["fecha_registro"].dt.normalize().value_counts()
    if len(altas):
        altas = altas.reindex(pd.date_range(altas.index.min(), altas.index.max()), fill_value=0)
    servicio = {}
    for h in UMBRALES:
        elegibles = madurez.ge(h * 60)
        servicio[h] = tasa(int((elegibles & datos["minutos"].le(h * 60)).sum()), int(elegibles.sum()))
    return {
        "total": len(datos),
        "ventas": int(ventas.sum()),
        "contactadas_validas": len(contactadas),
        "sin_espera_observada": int(datos["minutos"].isna().sum()),
        "dias_de_altas": len(altas),
        "media_altas_por_dia": float(altas.mean()) if len(altas) else None,
        "horas_primera_respuesta": percentiles(contactadas["minutos"] / 60),
        "ventas_por_tramo": {tramo: por_tramo.get(tramo, tasa(0, 0)) for tramo in TRAMOS},
        "cortes_cuartiles_min": [float(corte) for corte in cortes_cuartiles],
        "ventas_por_cuartil": por_cuartil,
        "ventas_por_canal": por_canal,
        "ventas_antes_desde_60_por_canal": cruce,
        "contraste_antes_desde_60": contraste_agrupado(contactadas) if len(contactadas) else None,
        "primer_contacto_dentro_del_umbral": servicio,
    }


def preparar_foto(datos, foto):
    if foto < FOTO.normalize():
        raise ValueError("La fecha de fotografía debe ser del 28 de noviembre de 2026 o posterior.")
    ultimos = datos[["fecha_registro", "primer_contacto"]].max()
    if ultimos.gt(foto).any():
        raise ValueError("La fotografía tiene eventos posteriores. Usa una fecha posterior a esos eventos.")
    cola = generar_cola(datos, foto, historico=True)
    principal = cola.loc[cola["cola"].eq("Principal")].copy()
    principal["c"] = principal["puntos_canal"] / CONFIGURACION_HISTORICA.peso_canal
    # Registro e ID son claves originales del algoritmo. El índice vincula el mismo universo en cada ranking.
    fechas = datos.drop_duplicates("lead_id").set_index("lead_id")["fecha_registro"]
    principal["alta"] = principal["lead_id"].map(fechas)
    resumen = {
        "fecha": str(foto),
        "principal": len(principal),
        "secundaria": int(cola["cola"].eq("Secundaria").sum()),
        "principal_sin_contactar": int(principal["estado"].eq("sin_contactar").sum()),
        "principal_en_seguimiento": int(principal["estado"].eq("en_seguimiento").sum()),
        "principal_sin_asesor": int(principal["asesor"].eq("Sin asignar").sum()),
        "principal_revision_duplicado": int(principal["posible_duplicado"].sum()),
        "horas_pendientes_sin_contactar": percentiles(principal["espera_minutos"].dropna() / 60),
        "sin_contactar_por_canal": {
            str(canal): int(n) for canal, n in principal.loc[principal["espera_minutos"].notna(), "canal"].value_counts().items()
        },
    }
    return principal, resumen


def riesgo_primera_atencion(datos, corte):
    """Altas acumuladas menos primeros contactos válidos registrados al corte."""
    ya_contactadas = datos["minutos"].notna() & datos["primer_contacto"].le(corte)
    pendientes = datos.loc[datos["fecha_registro"].le(corte) & ~ya_contactadas, [
        "lead_id", "fecha_registro", "canal", "telefono_normalizado",
    ]].rename(columns={"fecha_registro": "alta"})
    telefonos = datos.loc[datos["fecha_registro"].le(corte), "telefono_normalizado"]
    repetidos = telefonos[telefonos.notna() & telefonos.duplicated(keep=False)]
    pendientes["posible_duplicado"] = pendientes["telefono_normalizado"].isin(repetidos)
    pendientes["estado"] = "sin_contactar"
    pendientes["espera_minutos"] = (corte - pendientes["alta"]).dt.total_seconds() / 60
    pendientes["c"] = 0.0
    return pendientes


def calibrar_b(datos):
    inicio = CORTES[0]
    prefijo = datos.loc[
        datos["fecha_registro"].le(inicio - pd.Timedelta(days=2))
        & datos["primer_contacto"].le(inicio), "minutos"
    ].dropna()
    if prefijo.empty:
        return {"n": 0, "delta_min": None, "peso_canal": 0, "peso_espera": 50, "peso_estado": 50}
    delta = float(prefijo.quantile(0.75))
    comercial = peso_b(delta, H_REF)
    return {"n": len(prefijo), "delta_min": delta, "peso_canal": comercial,
            "peso_espera": 50 - comercial, "peso_estado": 50}


def peso_b(delta, h):
    if delta is None:
        return 0
    # Mayor entero estrictamente menor que el tope, con máximo comercial de 10.
    # nextafter conserva la desigualdad estricta cuando el tope es un entero.
    limite = 50 * delta / (60 * h + delta)
    return max(0, min(10, floor(float(np.nextafter(limite, -np.inf)))))


def ranking(cola, politica, h, k, calibracion, pesos=PESOS[0]):
    espera = cola["espera_minutos"]
    critica = espera.gt(h * 60)
    primera = espera.notna()
    c = cola["c"]
    orden = cola.assign(critica=critica, primera=primera)
    if politica == "A":
        tramos = pd.Series(0, index=cola.index)
        for minimo, puntos in TRAMOS_ESPERA:
            tramos.loc[espera.ge(minimo)] = puntos
        tramos.loc[espera.gt(MINUTOS_MAXIMA_ESPERA)] = PUNTOS_ESPERA_CRITICA
        estado, demora, comercial = pesos
        score = cola["estado"].map(CONFIGURACION_HISTORICA.puntos_por_estado) / 50 * estado
        score = score + tramos / PUNTOS_ESPERA_CRITICA * demora + c * comercial
        orden["puntaje"] = score.mask(critica, 0)
        return orden.sort_values(["critica", "puntaje", "alta", "lead_id"], ascending=[False, False, True, True])

    if politica in ("B", "D"):
        u = (espera / (60 * h)).fillna(0).clip(upper=1)
        if politica == "B":
            comercial = peso_b(calibracion["delta_min"], h)
            score = cola["estado"].map(CONFIGURACION_HISTORICA.puntos_por_estado) + (50 - comercial) * u + comercial * c
        else:
            # Crédito comercial limitado a un equivalente de 30 minutos.
            score = u + (0.5 / h) * c
        orden["puntaje"] = score.mask(critica, 0)
        return orden.sort_values(
            ["critica", "primera", "puntaje", "alta", "lead_id"],
            ascending=[False, False, False, True, True],
        )

    edad = orden.sort_values(["critica", "primera", "alta", "c", "lead_id"], ascending=[False, False, True, False, True])
    if politica == "C":
        return edad

    # E fija los casos críticos y al menos el 80 % del top de primeras atenciones.
    top = edad.head(k)
    primeras = int(top["primera"].sum())
    if primeras == 0:
        return edad
    fijas = max(int(top["critica"].sum()), primeras - primeras // 5)
    if fijas == primeras:
        return edad
    margen = float(top.iloc[primeras - 1]["espera_minutos"]) - 60
    flexibles = edad.iloc[fijas:]
    candidatas = flexibles.loc[flexibles["espera_minutos"].ge(margen)]
    seleccion = candidatas.sort_values(
        ["c", "alta", "lead_id"], ascending=[False, True, True]
    ).head(primeras - fijas)
    return pd.concat([edad.head(fijas), seleccion, flexibles.drop(index=seleccion.index)])


def metricas_plan(orden, referencia, k, h):
    plan, fuera = orden.head(k), orden.iloc[k:]
    primera = orden["espera_minutos"].notna()
    x = plan["espera_minutos"].dropna() / 60
    criticas = orden["espera_minutos"].gt(H_REF * 60)
    criticas_h = orden["espera_minutos"].gt(h * 60)
    cruces = len(plan.index.intersection(referencia.head(k).index))
    ambos = len(plan.index.union(referencia.head(k).index))
    posicion = pd.Series(range(len(orden)), index=orden.index, dtype=float)
    base = pd.Series(range(len(referencia)), index=referencia.index, dtype=float)
    return {
        "cupos_usados": len(plan),
        "criticas_24h_total": int(criticas.sum()),
        "criticas_24h_plan": int(criticas.reindex(plan.index).sum()),
        "criticas_24h_fuera": int(criticas.reindex(fuera.index).sum()),
        "cobertura_criticas_24h": float(criticas.reindex(plan.index).sum() / criticas.sum()) if criticas.any() else None,
        "criticas_umbral_total": int(criticas_h.sum()),
        "criticas_umbral_fuera": int(criticas_h.reindex(fuera.index).sum()),
        "sin_contactar_plan": len(x),
        "sin_contactar_fuera": int(primera.sum()) - len(x),
        "cobertura_sin_contactar": len(x) / int(primera.sum()) if primera.any() else None,
        "duplicados_revision_plan": int(plan["posible_duplicado"].sum()),
        "horas_mediana_seleccionadas": float(x.median()) if len(x) else None,
        "horas_acumuladas_seleccionadas": float(x.sum()),
        "mayor_espera_fuera_h": float(fuera["espera_minutos"].max() / 60) if fuera["espera_minutos"].notna().any() else None,
        "spearman": float(posicion.corr(base)) if len(orden) > 1 else None,
        "coincidencias_top": cruces,
        "jaccard_top": cruces / ambos if ambos else None,
    }


def escenarios(cola, calibracion, incluir_estres=False):
    referencia = ranking(cola, "A", H_REF, 25, calibracion)
    pruebas = [
        (p, h, PESOS[0], "políticas") for h in UMBRALES for p in POLITICAS
    ] + [
        ("A", h, pesos, "pesos A") for h in UMBRALES for pesos in PESOS[1:]
    ]
    if incluir_estres:
        # Prueba contrafactual de reglas en la foto: umbral superior a todo el stock de espera.
        h_sin_guardia = float(cola["espera_minutos"].max() / 60 + 1) if cola["espera_minutos"].notna().any() else H_REF
        pruebas += [(p, h_sin_guardia, PESOS[0], "estrés sin bloque crítico") for p in POLITICAS]
        pruebas += [("A", h_sin_guardia, pesos, "estrés pesos A") for pesos in PESOS[1:]]
    filas = []
    for politica, h, pesos, familia in pruebas:
        for k in CAPACIDADES:
            orden = ranking(cola, politica, h, k, calibracion, pesos)
            filas.append({
                "familia": familia, "politica": politica, "horas_umbral": h,
                "pesos_a": pesos if politica == "A" else None, "k": k,
                **metricas_plan(orden, referencia, k, h),
            })
    return filas, referencia


def auditar_canales(cola, calibracion):
    if not cola["espera_minutos"].notna().any():
        return []
    h = float(cola["espera_minutos"].max() / 60 + 1)
    filas = []
    for politica in POLITICAS:
        for k in (25, 100):
            orden = ranking(cola, politica, h, k, calibracion)
            sin_contactar = orden.loc[orden["espera_minutos"].notna()]
            elegidas = orden.head(k)
            fuera = orden.iloc[k:]
            for canal in CANALES_AUDITADOS:
                candidatas = sin_contactar["canal"].eq(canal)
                seleccionadas = elegidas["canal"].eq(canal) & elegidas["espera_minutos"].notna()
                omitidas = fuera.loc[fuera["canal"].eq(canal), "espera_minutos"].dropna()
                filas.append({
                    "politica": politica, "k": k, "canal": canal,
                    "sin_contactar": int(candidatas.sum()), "seleccionadas": int(seleccionadas.sum()),
                    "mayor_espera_fuera_h": float(omitidas.max() / 60) if len(omitidas) else None,
                })
    return filas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", nargs="?", type=Path,
                        default=Path(__file__).with_name("data") / "leads_ficticios.csv")
    parser.add_argument("--gasto", type=Path, default=Path(__file__).with_name("data") / "gasto_por_canal.csv")
    parser.add_argument("--foto", type=pd.Timestamp, default=FOTO, help="Fecha local posterior a la recepción del CSV.")
    args = parser.parse_args()
    datos, _ = limpiar_solicitudes(leer_csv(args.solicitudes))
    gasto, _ = limpiar_gasto(leer_csv(args.gasto))
    if datos["lead_id"].isna().any() or datos["lead_id"].duplicated().any():
        parser.error("El análisis requiere IDs de solicitud completos y únicos.")
    if pd.isna(args.foto) or args.foto.tzinfo is not None:
        parser.error("Usa una fecha de fotografía válida sin zona horaria.")
    minutos = (datos["primer_contacto"] - datos["fecha_registro"]).dt.total_seconds() / 60
    datos["minutos"] = minutos.where(minutos.ge(0))
    foto, pendientes = preparar_foto(datos, args.foto)
    b = calibrar_b(datos)
    escenarios_foto, referencia = escenarios(foto, b, incluir_estres=True)
    assert referencia.index.equals(foto.index), "La reconstrucción de A debe coincidir con priorizacion.py."
    historicos = []
    for corte in CORTES:
        cola = riesgo_primera_atencion(datos, corte)
        pruebas, _ = escenarios(cola, b)
        historicos.append({"corte": str(corte), "sin_primer_contacto_registrado": len(cola), "escenarios": pruebas})
    informe = {
        "descripcion": describir(datos, args.foto),
        "cobertura_gasto_original": {
            "filas": len(gasto),
            "dias": int(gasto["fecha"].nunique()),
            "canales": sorted(gasto["canal"].dropna().unique().tolist()),
        },
        "fotografia": pendientes,
        "calibracion_b": b,
        "escenarios_foto": escenarios_foto,
        "cortes_fechados_sin_senal_comercial": historicos,
        "auditoria_canales_sin_bloque_critico": auditar_canales(foto, b),
    }
    print(json.dumps(informe, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
