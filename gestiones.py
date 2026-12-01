"""Registra gestiones de demostración sobre una copia de la fotografía."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone

import pandas as pd


RESULTADOS_GESTION = {
    "Contacto realizado": "en_seguimiento",
    "No contestó": "no_contesta",
    "Seguimiento": "en_seguimiento",
    "No interesado": "no_interesado",
    "Venta realizada": "venta",
}


@dataclass(frozen=True)
class Gestion:
    lead_id: str
    asesor: str
    accion: str
    fecha_operativa: pd.Timestamp
    registrada_utc: datetime


def crear_gestion(lead_id, asesor, accion, fecha, gestiones):
    if accion not in RESULTADOS_GESTION:
        raise ValueError("Selecciona el resultado de la gestión.")
    for anterior in gestiones:
        if anterior.lead_id == lead_id and anterior.fecha_operativa.normalize() >= fecha.normalize():
            raise ValueError("La solicitud ya tiene una gestión en esta jornada o en una posterior.")
    return Gestion(lead_id, asesor, accion, fecha, datetime.now(timezone.utc))


def corregir_gestion(gestiones, gestion, accion=None):
    """Sustituye el resultado o retira la gestión sin agregar un evento nuevo."""
    if accion is not None and accion not in RESULTADOS_GESTION:
        raise ValueError("Selecciona un resultado válido.")
    if gestion not in gestiones:
        raise ValueError("Esta gestión ya no está disponible.")
    if any(g.lead_id == gestion.lead_id and g.fecha_operativa > gestion.fecha_operativa for g in gestiones):
        raise ValueError("La solicitud ya tiene una gestión posterior. Corrige esa gestión primero.")
    indice = gestiones.index(gestion)
    if accion is None:
        del gestiones[indice]
    else:
        gestiones[indice] = replace(gestion, accion=accion)


def solicitudes_con_gestiones(solicitudes, gestiones, fecha):
    """Reproduce los cambios registrados hasta el instante simulado."""
    datos = solicitudes.copy()
    ids = datos["lead_id"]
    validos = ids.notna() & ~ids.duplicated(keep=False)
    indices = {lead_id: indice for indice, lead_id in ids.loc[validos].items()}
    for gestion in sorted(gestiones, key=lambda fila: (fila.fecha_operativa, fila.registrada_utc)):
        indice = indices.get(gestion.lead_id)
        if indice is None or gestion.fecha_operativa > fecha:
            continue
        datos.at[indice, "resultado"] = RESULTADOS_GESTION[gestion.accion]
        datos.at[indice, "asesor"] = gestion.asesor
        if pd.isna(datos.at[indice, "primer_contacto"]):
            datos.at[indice, "primer_contacto"] = gestion.fecha_operativa
    return datos


def gestiones_jornada(gestiones, fecha):
    """Aplica la pausa de toda la jornada, incluso si se mueve el reloj dentro de ella."""
    return [g for g in gestiones if g.fecha_operativa.normalize() == fecha.normalize()]
