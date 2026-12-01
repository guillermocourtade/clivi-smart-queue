"""Asignaciones temporales y plan de atención para una jornada."""

from collections import Counter
from math import inf


SIN_ASIGNAR = "Sin asignar"


def aplicar_reparto(cola, reparto, ids_validos):
    cola = cola.copy()
    sin_asesor = cola["asesor"].eq(SIN_ASIGNAR) & cola["lead_id"].isin(ids_validos)
    asignables = sin_asesor & cola["lead_id"].isin(reparto)
    if asignables.any():
        cola.loc[asignables, "asesor"] = cola.loc[asignables, "lead_id"].map(reparto)
    return cola


def completar_reparto(cola, reparto, capacidades, ids_validos):
    """Agrega únicamente solicitudes nuevas, por el orden de la cola vigente."""
    if not capacidades:
        return
    temporal = aplicar_reparto(cola, reparto, ids_validos)
    carga = Counter(temporal["asesor"])
    anteriores = Counter()
    hay_capacidad = any(capacidades.values())
    for fila in temporal.itertuples(index=False):
        asesor = fila.asesor
        principal = fila.cola == "Principal"
        if asesor == SIN_ASIGNAR and fila.lead_id in ids_validos:
            def orden(nombre):
                cupos = capacidades[nombre]
                tiene_cupo = principal and anteriores[nombre] < cupos
                ocupacion = anteriores[nombre] / cupos if tiene_cupo else 0
                carga_relativa = carga[nombre] / cupos if cupos else (inf if hay_capacidad else carga[nombre])
                return (not tiene_cupo, ocupacion, carga_relativa, nombre)

            asesor = min(capacidades, key=orden)
            reparto[fila.lead_id] = asesor
            carga[asesor] += 1
        if principal:
            anteriores[asesor] += 1


def plan_por_capacidad(principal, restantes, cupo_equipo):
    """Respeta el orden de la cola y ambos límites de capacidad."""
    elegidas = []
    usadas = Counter()
    for fila in principal.itertuples():
        if len(elegidas) >= cupo_equipo:
            break
        if usadas[fila.asesor] < restantes.get(fila.asesor, 0):
            elegidas.append(fila.Index)
            usadas[fila.asesor] += 1
    return principal.loc[elegidas]
