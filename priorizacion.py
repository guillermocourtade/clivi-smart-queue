"""Genera colas de atención sobre una fotografía histórica de solicitudes."""

import argparse
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import pandas as pd

from preparacion_datos import leer_csv, limpiar_solicitudes, resumir_conversion


PUNTOS_ESTADO = {"sin_contactar": 50, "en_seguimiento": 25, "no_contesta": 10}
TRAMOS_ESPERA = ((0, 5), (15, 10), (60, 20), (240, 30))  # Mínimos inclusivos en minutos
MINUTOS_CRITICOS = 24 * 60  # Umbral crítico predeterminado
MINUTOS_MAXIMA_ESPERA = 24 * 60  # Límite fijo del último tramo de espera
PUNTOS_ESPERA_CRITICA = 40
MAX_PUNTOS_CANAL = 10
PUNTAJE_ALTO = 70
PUNTAJE_MEDIO = 25


@dataclass(frozen=True)
class ConfiguracionPrioridad:
    peso_estado: int = max(PUNTOS_ESTADO.values())
    peso_espera: int = 50
    peso_canal: int = 0
    horas_criticas: float = MINUTOS_CRITICOS / 60

    def __post_init__(self):
        pesos = (self.peso_estado, self.peso_espera, self.peso_canal)
        if any(not 0 <= peso <= 100 for peso in pesos) or sum(pesos) != 100:
            raise ValueError("Los pesos deben estar entre 0 y 100 y sumar 100.")
        if not isfinite(self.horas_criticas) or self.horas_criticas <= 0:
            raise ValueError("El umbral crítico debe ser un número positivo de horas.")

    @property
    def puntos_por_estado(self) -> dict[str, float]:
        maximo = max(PUNTOS_ESTADO.values())
        return {estado: puntos / maximo * self.peso_estado for estado, puntos in PUNTOS_ESTADO.items()}


CONFIGURACION_INICIAL = ConfiguracionPrioridad()
CONFIGURACION_HISTORICA = ConfiguracionPrioridad(50, PUNTOS_ESPERA_CRITICA, MAX_PUNTOS_CANAL)

COLUMNAS_COLA = [
    "cola", "posicion", "lead_id", "canal", "asesor", "estado", "espera_minutos",
    "puntos_estado", "puntos_espera", "puntos_canal", "puntuacion_total",
    "nivel_prioridad", "motivo", "accion_recomendada", "posible_duplicado",
]


def fecha_evaluacion_inicial(solicitudes: pd.DataFrame) -> pd.Timestamp:
    """Devuelve las 09:00 del día siguiente al último evento fechado válido."""
    registro = solicitudes["fecha_registro"]
    contacto = solicitudes["primer_contacto"]
    ultimo_evento = pd.concat([registro, contacto.where(contacto.ge(registro))]).max()
    if pd.isna(ultimo_evento):
        raise ValueError("Se requiere al menos una fecha de registro válida o una fecha de evaluación.")
    return ultimo_evento.normalize() + pd.Timedelta(days=1, hours=9)


def _puntos_por_canal(solicitudes, peso_canal):
    _, por_canal = resumir_conversion(solicitudes.dropna(subset=["canal"]))
    tasas = por_canal["venta"] / por_canal["solicitudes"]
    mejor_tasa = tasas.max()
    if pd.isna(mejor_tasa) or mejor_tasa == 0:
        return tasas * 0
    return tasas / mejor_tasa * peso_canal


def _motivo(fila, historico):
    if fila.estado == "sin_contactar":
        horas, minutos = divmod(int(fila.espera_minutos), 60)
        espera = f"{horas} h {minutos:02d} min de espera"
        detalle = f"Sin contactar · {espera}"
        if fila.nivel_prioridad == "Crítica":
            detalle = f"Espera crítica · {detalle}"
        if not historico:
            detalle += " · orden por antigüedad"
    else:
        estado = "En seguimiento" if fila.estado == "en_seguimiento" else "No contesta"
        detalle = f"{estado} · " + (
            "falta fecha del último seguimiento" if historico else
            "requiere revisión antes de otro intento" if fila.estado == "no_contesta" else
            "después de las primeras atenciones · orden por fecha de alta"
        )
    duplicado = " · posible duplicado" if fila.posible_duplicado else ""
    comercial = f" · +{fila.puntos_canal:.2f} por canal" if historico else ""
    return f"{detalle}{comercial}{duplicado}"


def generar_cola(
    solicitudes: pd.DataFrame,
    fecha_evaluacion: str | pd.Timestamp | None = None,
    configuracion: ConfiguracionPrioridad | None = None,
    *,
    historico: bool = False,
) -> pd.DataFrame:
    """Recibe solicitudes preparadas y devuelve una tabla ordenada por cola."""
    if configuracion is None:
        configuracion = CONFIGURACION_HISTORICA if historico else CONFIGURACION_INICIAL
    if not historico and configuracion.peso_canal != 0:
        raise ValueError("El orden definitivo usa cero puntos por conversión de canal.")
    fecha = (
        fecha_evaluacion_inicial(solicitudes)
        if fecha_evaluacion is None
        else pd.Timestamp(fecha_evaluacion)
    )
    if pd.isna(fecha) or fecha.tzinfo is not None:
        raise ValueError("Usa una fecha de evaluación válida sin zona horaria.")

    registradas = solicitudes.loc[solicitudes["fecha_registro"].le(fecha)]
    primer_contacto = registradas["primer_contacto"]
    sin_contactar = registradas["resultado"].eq("sin_contactar")
    contacto_en_plazo = primer_contacto.between(registradas["fecha_registro"], fecha)
    # Se usa el estado de la fotografía solo cuando las fechas permiten incluir la fila.
    disponibles = registradas.loc[contacto_en_plazo | (sin_contactar & primer_contacto.isna())]

    telefono = registradas["telefono_normalizado"]
    telefonos_repetidos = telefono[telefono.notna() & telefono.duplicated(keep=False)]
    cola = disponibles.loc[disponibles["resultado"].isin(PUNTOS_ESTADO), [
        "lead_id", "canal", "asesor", "resultado", "fecha_registro", "telefono_normalizado",
    ]].rename(columns={"resultado": "estado"})
    cola["asesor"] = cola["asesor"].fillna("Sin asignar")
    sin_contactar = cola["estado"].eq("sin_contactar")
    no_contesta = cola["estado"].eq("no_contesta")
    espera = (fecha - cola["fecha_registro"]).dt.total_seconds().div(60).where(sin_contactar)
    umbral_minutos = configuracion.horas_criticas * 60
    critica = espera.gt(umbral_minutos)
    cola["espera_minutos"] = espera
    cola["puntos_estado"] = cola["estado"].map(configuracion.puntos_por_estado)
    if historico:
        tramos = pd.Series(0, index=cola.index)
        for minimo, puntos in TRAMOS_ESPERA:
            tramos.loc[espera.ge(minimo)] = puntos
        tramos.loc[espera.gt(MINUTOS_MAXIMA_ESPERA)] = PUNTOS_ESPERA_CRITICA
        cola["puntos_espera"] = tramos / PUNTOS_ESPERA_CRITICA * configuracion.peso_espera
        puntos_canal = _puntos_por_canal(disponibles, configuracion.peso_canal)
        cola["puntos_canal"] = cola["canal"].map(puntos_canal).fillna(0.0)
    else:
        cola["puntos_espera"] = espera.div(umbral_minutos).clip(0, 1).fillna(0) * configuracion.peso_espera
        cola["puntos_canal"] = 0.0
    cola["puntuacion_total"] = cola[["puntos_estado", "puntos_espera", "puntos_canal"]].sum(axis=1)

    cola["nivel_prioridad"] = "Baja"
    cola.loc[cola["puntuacion_total"].ge(PUNTAJE_MEDIO), "nivel_prioridad"] = "Media"
    cola.loc[cola["puntuacion_total"].ge(PUNTAJE_ALTO), "nivel_prioridad"] = "Alta"
    cola.loc[critica, "nivel_prioridad"] = "Crítica"

    cola["cola"] = "Principal"
    cola.loc[no_contesta, "cola"] = "Secundaria"
    cola["posible_duplicado"] = cola["telefono_normalizado"].isin(telefonos_repetidos)
    cola["accion_recomendada"] = "Revisar historial para seguimiento"
    cola.loc[sin_contactar, "accion_recomendada"] = "Realizar primer contacto"
    cola.loc[no_contesta, "accion_recomendada"] = "Revisar intento previo"
    cola.loc[cola["posible_duplicado"], "accion_recomendada"] = "Revisar posible duplicado"
    cola["motivo"] = [_motivo(fila, historico) for fila in cola.itertuples(index=False)]

    cola["_critica"] = critica
    cola["_orden_bloque"] = cola["puntuacion_total"].where(~critica, 0) if historico else sin_contactar
    cola = cola.sort_values(
        ["cola", "_critica", "_orden_bloque", "fecha_registro", "lead_id"],
        ascending=[True, False, False, True, True],
    ).reset_index(drop=True)
    cola["posicion"] = cola.groupby("cola", sort=False).cumcount() + 1
    return cola[COLUMNAS_COLA]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", type=Path, help="Ruta a leads_ficticios.csv")
    parser.add_argument("--evaluacion", help='Fecha y hora local en formato ISO, p. ej. "2026-11-09 09:00"')
    args = parser.parse_args()
    try:
        solicitudes, _ = limpiar_solicitudes(leer_csv(args.solicitudes))
        fecha = fecha_evaluacion_inicial(solicitudes) if args.evaluacion is None else pd.Timestamp(args.evaluacion)
        cola = generar_cola(solicitudes, fecha)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error al generar la cola: {error}\n")

    print(f"Simulación sobre una fotografía histórica · evaluación {fecha:%Y-%m-%d %H:%M}")
    conteos = cola["cola"].value_counts()
    criticas = cola["nivel_prioridad"].eq("Crítica").sum()
    print(f"Principal: {conteos.get('Principal', 0)} · Secundaria: {conteos.get('Secundaria', 0)} · Críticas: {criticas}")
    if cola.empty:
        print("Sin solicitudes elegibles.")
    else:
        vista = cola[["lead_id", "puntuacion_total", "motivo"]].head(10)
        print(vista.to_string(index=False, formatters={"puntuacion_total": "{:.2f}".format}))


if __name__ == "__main__":
    main()
