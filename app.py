"""Panel local de CLIVI Smart Queue."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from gestiones import RESULTADOS_GESTION, corregir_gestion, crear_gestion, gestiones_jornada, solicitudes_con_gestiones
from reparto import aplicar_reparto, completar_reparto, plan_por_capacidad
from preparacion_datos import leer_csv, limpiar_gasto, limpiar_solicitudes
from priorizacion import (
    CONFIGURACION_INICIAL,
    ConfiguracionPrioridad,
    fecha_evaluacion_inicial,
    generar_cola,
)


CAPACIDAD_INICIAL = 25
RAIZ = Path(__file__).resolve().parent
ESTADOS_VISIBLES = {
    "sin_contactar": "Sin contactar",
    "en_seguimiento": "En seguimiento",
    "no_contesta": "No contesta",
}
COLUMNAS_VISTA = {
    "posicion": "Pos.",
    "lead_id": "ID",
    "nivel_prioridad": "Prioridad",
    "espera_minutos": "Espera",
    "accion_recomendada": "Acción recomendada",
    "motivo": "Motivo",
    "asesor": "Asesor",
    "canal": "Canal",
    "estado": "Estado",
    "puntuacion_total": "Puntuación",
}
COLUMNAS_CSV = {
    **{columna: COLUMNAS_VISTA[columna] for columna in (
        "posicion", "lead_id", "asesor", "canal", "estado", "espera_minutos",
        "puntuacion_total", "nivel_prioridad", "accion_recomendada", "motivo",
    )},
    "espera_minutos": "Espera (min)",
    "puntos_estado": "Puntos por estado",
    "puntos_espera": "Puntos por espera",
    "puntos_canal": "Puntos por canal",
    "posible_duplicado": "Posible duplicado",
}
COLORES_PRIORIDAD = {
    "Crítica": "background-color: #FBE4E0; color: #8E312A",
    "Alta": "background-color: #F8ECDA; color: #784817",
    "Media": "background-color: #E1F0EE; color: #215853",
    "Baja": "background-color: #EEF2F5; color: #42525C",
}
PESOS = {
    "peso_estado": "Estado de atención",
    "peso_espera": "Tiempo de espera",
    "peso_canal": "Conversión histórica del canal",
}
ARCHIVOS = (
    ("Solicitudes", "leads_ficticios.csv", limpiar_solicitudes),
    ("Gasto por canal (opcional)", "gasto_por_canal.csv", limpiar_gasto),
)


def cargar_datos(etiqueta, nombre, limpiar):
    activo = st.session_state.get("archivos_activos", {}).get(nombre)
    try:
        contenido = activo[1] if activo else (RAIZ / "data" / nombre).read_bytes()
        datos, calidad = limpiar(leer_csv(BytesIO(contenido)))
    except (OSError, ValueError):
        st.error(f"{etiqueta}: revisa que el CSV esté en UTF-8 y tenga las columnas esperadas.")
        return None, None, None
    return datos, calidad, sha256(contenido).hexdigest()


def guardar_archivo(nombre, clave):
    activos = st.session_state.setdefault("archivos_activos", {})
    adjunto = st.session_state.get(clave)
    if adjunto is None:
        activos.pop(nombre, None)
    else:
        activos[nombre] = (adjunto.name, adjunto.getvalue())


def restaurar_archivos():
    st.session_state["archivos_activos"] = {}
    st.session_state["vers_archivos"] = st.session_state.get("vers_archivos", 0) + 1


def controles_archivos():
    with st.expander("Archivos CSV"):
        activos = st.session_state.get("archivos_activos", {})
        for etiqueta, nombre, _ in ARCHIVOS:
            clave = f"cargar_{nombre}_{st.session_state.get('vers_archivos', 0)}"
            st.file_uploader(etiqueta, type=["csv"], key=clave, on_change=guardar_archivo, args=(nombre, clave))
            st.caption(f"Archivo activo · {activos[nombre][0] if nombre in activos else nombre}")
        if activos:
            st.button("Volver a los CSV de ejemplo", on_click=restaurar_archivos)


def filtrar_cola(cola):
    filtros = (
        ("asesor", "Asesor", "Todos los asesores", sorted(set(cola["asesor"].dropna()) | {"Sin asignar"})),
        ("canal", "Canal", "Todos los canales", sorted(cola["canal"].dropna().unique())),
        ("nivel_prioridad", "Prioridad", "Todos los niveles", ["Crítica", "Alta", "Media", "Baja"]),
    )
    filtrada = cola
    for columna, etiqueta, marcador, opciones in filtros:
        valores = st.multiselect(etiqueta, opciones, placeholder=marcador, key=columna)
        if valores:
            filtrada = filtrada.loc[filtrada[columna].isin(valores)]
    return filtrada


def formato_espera(minutos, completo=False):
    if pd.isna(minutos):
        return "Sin dato"
    horas, minutos = divmod(int(minutos), 60)
    dias, horas = divmod(horas, 24)
    if dias or completo:
        return f"{dias} d {horas} h {minutos:02d} min"
    if horas:
        return f"{horas} h {minutos:02d} min"
    return f"{minutos} min"


def tarjeta(destino, titulo, valor, descripcion, clave, critica=False):
    tono = "critica" if critica else "neutra"
    with destino, st.container(key=f"tarjeta-{tono}-{clave}", border=True, gap="small"):
        st.metric(titulo, valor)
        st.caption(descripcion)


def mostrar_cobertura(titulo, incluidas, total):
    if total:
        st.progress(incluidas / total, text=f"{titulo} · {incluidas:,} de {total:,} ({incluidas / total:.0%})")
    else:
        st.caption(f"{titulo} · Sin solicitudes en este grupo.")


def mostrar_tabla(cola, altura):
    vista = cola[list(COLUMNAS_VISTA)].copy()
    vista["estado"] = vista["estado"].map({**ESTADOS_VISIBLES, "sin_contactar": "Primera atención"})
    vista["espera_minutos"] = vista["espera_minutos"].map(formato_espera)
    vista = vista.rename(columns=COLUMNAS_VISTA)
    estilo = vista.style.map(COLORES_PRIORIDAD.get, subset=["Prioridad"])
    st.dataframe(
        estilo,
        hide_index=True,
        width="stretch",
        height=altura,
        column_config={
            "Pos.": st.column_config.NumberColumn(width=54, format="%d", pinned=True),
            "ID": st.column_config.TextColumn(width=77, pinned=True),
            "Asesor": st.column_config.TextColumn(width=93),
            "Canal": st.column_config.TextColumn(width=82),
            "Estado": st.column_config.TextColumn(width=112),
            "Espera": st.column_config.TextColumn(width=112),
            "Puntuación": st.column_config.NumberColumn(width=90, format="%.2f"),
            "Prioridad": st.column_config.TextColumn(width=81),
            "Acción recomendada": st.column_config.TextColumn(width=200),
            "Motivo": st.column_config.TextColumn(width=420),
        },
    )


def csv_principal(cola):
    """Exporta columnas autorizadas en su orden de prioridad."""
    datos = cola[list(COLUMNAS_CSV)].copy()
    datos["estado"] = datos["estado"].map(ESTADOS_VISIBLES)
    datos["posible_duplicado"] = datos["posible_duplicado"].map({True: "Sí", False: "No"})
    return datos.rename(columns=COLUMNAS_CSV).to_csv(index=False).encode("utf-8-sig")


def encabezado(fecha):
    st.html("""
        <style>
        [data-testid="stMainBlockContainer"] {
            padding: 3.15rem clamp(1.2rem, 3vw, 3rem) 2rem;
        }
        .st-key-encabezado {
            background: #FFFFFF;
            border: 1px solid #D8E2E5;
            border-top: .22rem solid #0B6370;
            border-radius: .75rem;
            padding: 1.1rem clamp(1rem, 2vw, 1.8rem);
        }
        .st-key-encabezado h1 {
            color: #103D49;
            font-size: clamp(1.8rem, 2.6vw, 2.6rem);
            line-height: 1.1;
            padding: 0;
        }
        .st-key-fecha_panel {
            background: #EDF4F5;
            border-radius: .5rem;
            padding: .7rem 1rem;
        }
        [class*="st-key-tarjeta-"] { background: #FFFFFF; }
        [class*="st-key-tarjeta-critica-"] [data-testid="stMetricValue"] { color: #8E312A; }
        </style>
    """)
    with st.container(key="encabezado"):
        titulo, evaluacion = st.columns([3, 1.35], vertical_alignment="center")
        with titulo:
            st.title("CLIVI Smart Queue", anchor=False)
            st.markdown("Consulta a quién atender primero y prepara tu plan del día.")
        with evaluacion, st.container(key="fecha_panel"):
            st.caption("Jornada de simulación")
            valor = f"{fecha:%d/%m/%Y · %H:%M}" if fecha is not None else "Sin seleccionar"
            st.markdown(f"**{valor}**")


def restaurar_configuracion():
    st.session_state["umbral_activo"] = CONFIGURACION_INICIAL.horas_criticas
    st.session_state["control_umbral"] = CONFIGURACION_INICIAL.horas_criticas


def configurar_prioridad():
    horas_activas = st.session_state.get("umbral_activo", CONFIGURACION_INICIAL.horas_criticas)
    st.session_state.setdefault("control_umbral", horas_activas)
    with st.expander("Configuración del algoritmo"):
        st.caption("50 puntos de estado · 50 de espera lineal · 0 de canal.")
        horas = st.number_input(
            "Umbral crítico (horas)", min_value=0.25, value=None, step=0.25, key="control_umbral",
            help="A partir de este plazo la espera supera el objetivo de servicio. Las 24 h requieren validación operativa.",
        )
        st.button("Restaurar umbral de 24 h", on_click=restaurar_configuracion)
        st.session_state["umbral_activo"] = horas if horas is not None else horas_activas


def configurar_jornada(automatica):
    with st.expander("Simulación avanzada"):
        activa = st.session_state.get("jornada_manual")
        manual = st.checkbox("Elegir fecha y hora manualmente", value=activa is not None, key="sim_modo_manual")
        if not manual:
            st.session_state["jornada_manual"] = None
            return
        base = activa if activa is not None else automatica
        if base is None:
            st.info("Carga un CSV con fechas de registro válidas.")
            return
        dia = st.date_input("Fecha de simulación", value=base.date(), format="DD/MM/YYYY", key="sim_fecha")
        hora = st.time_input("Hora de simulación", value=base.time(), step=60, key="sim_hora")
        if dia is not None and hora is not None:
            st.session_state["jornada_manual"] = pd.Timestamp(datetime.combine(dia, hora))


def explicar_algoritmo(configuracion):
    estado, espera, canal = configuracion.peso_estado, configuracion.peso_espera, configuracion.peso_canal
    puntos_estados = configuracion.puntos_por_estado
    with st.expander("Cómo se calcula la prioridad"):
        st.markdown(f"""
- **Estado de atención (hasta {estado} puntos).** Sin contactar suma {puntos_estados["sin_contactar"]:g}, en seguimiento suma {puntos_estados["en_seguimiento"]:g} y no contesta suma {puntos_estados["no_contesta"]:g}. Los casos sin respuesta se revisan en la cola secundaria.
- **Tiempo de espera (hasta {espera} puntos).** Para primeras atenciones, se multiplica {espera} por la fracción del objetivo de {configuracion.horas_criticas:g} h ya transcurrida, con tope de {espera}. Los seguimientos aportan cero porque su última interacción histórica no tiene fecha.
- **Conversión histórica del canal ({canal} puntos).** El canal queda fuera del orden operativo.
- **Orden obligatorio.** Críticas, primeras atenciones y seguimientos, por fecha de alta dentro de cada bloque. El ID desempata altas iguales. Alcanzar 100 puntos no cambia el orden por antigüedad.

50/50/0 es una configuración interpretable entre las que reproducen el mismo orden. El estudio no identifica un óptimo estadístico único. El umbral inicial de 24 horas requiere validación operativa.
""")


def mostrar_plan(principal, plan, capacidad, disponibles, fecha):
    fuera = principal.drop(index=plan.index)
    criticas_fuera = int(fuera["nivel_prioridad"].eq("Crítica").sum())
    total_criticas = int(principal["nivel_prioridad"].eq("Crítica").sum())
    st.subheader("Plan diario")
    st.caption(f"El equipo tiene {capacidad:,} cupos diarios y quedan {disponibles:,}. Los filtros muestran una parte del plan sin redistribuir cupos.")
    atendibles, pendientes, criticas = st.columns(3)
    tarjeta(atendibles, "En el plan", len(plan), "Solicitudes de la cola principal que caben en los cupos del equipo.", "plan")
    tarjeta(pendientes, "Después del plan", len(fuera), "Solicitudes de la cola principal que quedan fuera, incluidas las críticas.", "fuera")
    tarjeta(criticas, "Críticas fuera del plan", criticas_fuera, "Parte de las pendientes que superó el plazo sin primer contacto.", "criticas-fuera", bool(criticas_fuera))
    mostrar_cobertura("Cobertura de la cola principal", len(plan), len(principal))
    mostrar_cobertura("Cobertura de solicitudes críticas", total_criticas - criticas_fuera, total_criticas)
    if criticas_fuera:
        st.warning(
            f"Se necesitan al menos {criticas_fuera:,} cupos adicionales entre los responsables de las críticas fuera del plan."
        )
    if principal.empty:
        st.info("No hay solicitudes en la cola principal con estos filtros y esta fecha.")
        return

    for destino, etiqueta, datos, nombre, tipo in zip(
        st.columns(2),
        ("Descargar plan diario", "Descargar cola completa filtrada"),
        (plan, principal),
        ("plan-diario", "cola-principal"),
        ("primary", "secondary"),
    ):
        destino.download_button(
            etiqueta,
            data=csv_principal(datos),
            file_name=f"clivi-{nombre}-{fecha:%Y-%m-%d}.csv",
            mime="text/csv",
            type=tipo,
            on_click="ignore",
        )
    if plan.empty:
        st.info("Ninguna solicitud del plan coincide con los filtros actuales.")
    else:
        mostrar_tabla(plan, 465)
        st.caption("El plan conserva el orden de la cola principal. Las revisiones de posibles duplicados también ocupan cupo.")


def mostrar_detalle(cola, configuracion):
    if cola.empty:
        st.info("No hay solicitudes para consultar con estos filtros y esta fecha.")
        return

    ids = cola["lead_id"].fillna("Sin ID")
    etiquetas = ids.where(
        ~ids.duplicated(keep=False), ids + " · " + cola["cola"] + " #" + cola["posicion"].astype(str)
    )
    elegida = st.selectbox(
        "Solicitud", etiquetas.tolist(), index=None, placeholder="Selecciona una solicitud por ID", key="detalle"
    )
    if elegida is None:
        return

    solicitud = cola.loc[etiquetas.eq(elegida)].iloc[0]
    st.subheader(f"Cola {solicitud['cola'].lower()} · posición {solicitud['posicion']}")
    tarjeta(st.container(), "Puntuación de prioridad", f"{solicitud['puntuacion_total']:.2f} / 100",
            "Puntos de atención de esta solicitud. La probabilidad de venta queda sin estimar.", "detalle",
            solicitud["nivel_prioridad"] == "Crítica")
    descripciones = {
        "estado": "Puntos por la etapa actual de atención.",
        "espera": "Puntos por tiempo desde el registro para primeras atenciones.",
        "canal": "El canal queda fuera de la puntuación operativa.",
    }
    for columna, (campo, etiqueta) in zip(st.columns(3), PESOS.items()):
        componente = campo.removeprefix("peso_")
        puntos = solicitud[f"puntos_{componente}"]
        maximo = getattr(configuracion, campo)
        tarjeta(columna, etiqueta, f"{puntos:.2f} / {maximo}" if maximo else "0 puntos",
                descripciones[componente], f"detalle-{componente}")
    espera = formato_espera(solicitud["espera_minutos"], completo=True)
    st.markdown(f"**Tiempo de espera** · {espera}")
    st.markdown(f"**Motivo** · {solicitud['motivo']}")
    if solicitud["nivel_prioridad"] == "Crítica":
        st.caption(f"Supera {configuracion.horas_criticas:g} h sin contactar. El bloque crítico se ordena por antigüedad.")
    else:
        st.caption("Dentro de su bloque, las solicitudes se ordenan por fecha de alta e ID.")
    st.markdown(f"**Acción recomendada** · {solicitud['accion_recomendada']}")
    if solicitud["posible_duplicado"]:
        st.warning("Posible duplicado. Revisa las solicitudes relacionadas antes de contactar.")


def mostrar_distribucion(cola, plan, capacidades, restantes, reparto, transferibles):
    st.caption("La app asigna responsables al iniciar la jornada. Estar en la cartera de un asesor no garantiza un cupo en el plan.")
    base = cola.loc[~cola["lead_id"].isin(transferibles)]
    equipo = pd.DataFrame({"Capacidad individual": capacidades, "Cupos restantes": restantes})
    equipo["Asignación existente"] = base["asesor"].value_counts()
    equipo["Reparto de sesión"] = cola.loc[cola["lead_id"].isin(transferibles), "asesor"].value_counts()
    equipo["En el plan"] = plan["asesor"].value_counts()
    equipo = equipo.fillna(0).astype(int).rename_axis("Asesor").reset_index()
    if not equipo.empty:
        st.bar_chart(equipo, x="Asesor", y=["Asignación existente", "Reparto de sesión"],
                     horizontal=True, stack=True, color=["#A7B6BE", "#0B6370"])
        st.caption("Las barras muestran toda la cartera pendiente filtrada, incluida la revisión. La tabla separa carga, cupos y plan.")
        st.dataframe(equipo, hide_index=True, width="stretch")
        st.caption("La capacidad individual es el límite diario de cada asesor. En el plan cuenta solo los pendientes programados.")
    movibles = cola.loc[cola["lead_id"].isin(transferibles)]
    if movibles.empty or not capacidades:
        st.info("No hay asignaciones de sesión para cambiar con estos filtros.")
        return
    with st.expander("Modificar el reparto"):
        st.caption("Puedes cambiar de asesor las solicitudes del reparto de sesión. Se conservan las asignaciones del CSV y las gestiones previas.")
        opciones = dict(zip(movibles["lead_id"], movibles["asesor"]))
        solicitud = st.selectbox("Solicitud del reparto", list(opciones), index=None,
                                 format_func=lambda lead_id: f"{lead_id} · {opciones[lead_id]}")
        if solicitud is None:
            return
        asesores = list(capacidades)
        nuevo = st.selectbox("Asesor responsable", asesores, index=asesores.index(opciones[solicitud]))
        if st.button("Cambiar asignación"):
            reparto[solicitud] = nuevo
            st.rerun()


def mostrar_analisis(principal):
    if principal.empty:
        st.info("No hay solicitudes en la cola principal para analizar con estos filtros y esta fecha.")
        return

    st.caption("Cola principal de la jornada simulada, antes de aplicar los cupos del equipo.")
    asesores, prioridades = st.columns(2)
    asesores.markdown("**Pendientes por asesor**")
    por_asesor = principal["asesor"].value_counts().rename_axis("Asesor").reset_index(name="Solicitudes")
    asesores.bar_chart(por_asesor, x="Asesor", y="Solicitudes", horizontal=True, color="#0B6370")
    asesores.caption("Cada barra cuenta pendientes de la cola principal. «Sin asignar» agrupa casos que quedaron sin responsable.")
    prioridades.markdown("**Distribución por prioridad**")
    por_nivel = principal["nivel_prioridad"].value_counts().reindex(list(COLORES_PRIORIDAD), fill_value=0)
    prioridades.bar_chart(por_nivel, x_label="Prioridad", y_label="Solicitudes", color="#387F7A", sort=False)
    prioridades.caption("Los niveles agrupan pendientes de la cola principal. Los casos sin respuesta se revisan aparte.")

    st.markdown("**Antigüedad de las solicitudes sin contactar**")
    espera = principal.loc[principal["estado"].eq("sin_contactar"), "espera_minutos"].dropna()
    if espera.empty:
        st.info("No hay solicitudes sin contactar con tiempo de espera conocido.")
        return
    tramos = pd.cut(
        espera / 60,
        bins=[0, 4, 24, 168, 720, float("inf")],
        labels=["Hasta 4 h", "4–24 h", "1–7 días", "7–30 días", "Más de 30 días"],
        include_lowest=True,
    )
    st.bar_chart(
        tramos.value_counts(sort=False), x_label="Tiempo de espera", y_label="Solicitudes", color="#0B6370", sort=False
    )
    st.caption("Tiempo desde el registro hasta el corte de simulación. Solo incluye solicitudes sin primer intento.")


def mostrar_evaluacion_modelo():
    st.subheader("Ventas observadas · ocho modelos")
    st.caption("Resultados precalculados con el CSV ficticio original. La carga de otros CSV y la fecha de simulación no cambian este informe.")
    informe = json.loads((RAIZ / "data" / "evaluacion_ml.json").read_text(encoding="utf-8"))
    resultados = informe["resultados"]
    k = st.selectbox("Cupos evaluados", informe["capacidades"], index=1)
    datos_train, datos_eval = informe["entrenamiento"], informe["evaluacion"]
    a, b, c = st.columns(3)
    tarjeta(a, "Solicitudes de entrenamiento", datos_train["registros"], "Filas con las que se ajustaron los modelos. Quedaron fuera de la evaluación final.", "ml-ajuste")
    tarjeta(b, "Solicitudes de evaluación", datos_eval["registros"], "Filas posteriores al corte temporal, reservadas para comparar.", "ml-evaluacion")
    tarjeta(c, "Ventas registradas en evaluación", datos_eval["ventas"], "Ventas observadas en evaluación. Son la base del recall y del lift.", "ml-ventas")
    columnas = {
        f"precision_{k}": "Precisión", f"recall_{k}": "Recall", f"lift_{k}": "Lift",
        f"ventas_{k}": "Ventas observadas", "roc_auc": "ROC-AUC", "ap": "Average Precision",
        "brier": "Brier",
    }
    tabla = pd.DataFrame([
        {"Modelo": nombre, **{etiqueta: m["evaluacion"][clave]["valor"] for clave, etiqueta in columnas.items()}}
        for nombre, m in resultados.items()
    ])
    tabla["Ventas observadas"] = tabla["Ventas observadas"].astype(int)
    st.dataframe(tabla, hide_index=True, width="stretch", column_config={
        "Precisión": st.column_config.NumberColumn(format="percent"),
        "Recall": st.column_config.NumberColumn(format="percent"),
        "Lift": st.column_config.NumberColumn(format="%.2f"),
        "ROC-AUC": st.column_config.NumberColumn(format="%.4f"),
        "Average Precision": st.column_config.NumberColumn(format="%.4f"),
        "Brier": st.column_config.NumberColumn(format="%.5f"),
    })
    st.caption("Se conserva el orden del informe por precisión en la capacidad de referencia, aunque cambies los cupos mostrados.")
    canal = resultados["Por canal"]["evaluacion"][f"ventas_{k}"]["valor"]
    modelos = tabla.loc[~tabla["Modelo"].isin(["Constante", "Por canal"])]
    mejor = int(modelos["Ventas observadas"].max())
    nombres = ", ".join(modelos.loc[modelos["Ventas observadas"].eq(mejor), "Modelo"])
    st.info(
        f"Con {k} cupos, la referencia por canal recuperó {int(canal)} ventas registradas. "
        f"El mejor resultado entre los modelos fue {mejor} ({nombres}). La cola conserva las reglas de atención."
    )
    with st.expander("Cómo leer las métricas"):
        st.markdown(f"""
- **ROC-AUC.** Qué tan bien quedan las ventas por delante de las solicitudes sin venta registrada.
- **Average Precision.** Cuán concentradas quedan las ventas al recorrer la lista de mayor a menor puntuación.
- **Precision@{k}.** De los primeros {k} casos, qué proporción tenía una venta registrada.
- **Recall@{k}.** De todas las ventas de evaluación, qué proporción aparece entre los primeros {k} casos.
- **Lift.** Cuántas veces supera esa precisión a la proporción de ventas en toda la muestra.
- **Brier.** Error de las probabilidades estimadas frente a las ventas observadas. Menor es mejor.
- **Ventas observadas.** Conteo de ventas ya registradas entre los casos elegidos.
""")
    with st.expander("Muestra, incertidumbre y limitaciones"):
        st.write(
            f"Corte temporal: {informe['fecha_corte']}. Entrenamiento: {informe['entrenamiento']['registros']:,} "
            f"solicitudes. Evaluación: {informe['evaluacion']['registros']} solicitudes y "
            f"{informe['evaluacion']['ventas']} ventas registradas."
        )
        st.dataframe(pd.DataFrame([
            {"Modelo": nombre, "IC 95 % de precisión": " a ".join(
                f"{limite:.1%}" for limite in m["evaluacion"][f"precision_{k}"]["ic95"]
            )} for nombre, m in resultados.items()
        ]), hide_index=True, width="stretch")
        st.caption("El intervalo muestra cuánto varió la precisión al remuestrear grupos de solicitudes. Una franja amplia indica mayor incertidumbre.")
        st.write(
            "Los intervalos exploratorios remuestrean grupos de teléfono. El CSV carece de fechas de venta "
            "y las altas recientes pueden haber tenido menos tiempo para convertir. Identificar ventas del "
            "histórico no demuestra ventas adicionales al cambiar el orden de atención."
        )
    st.download_button("Descargar informe completo", (RAIZ / "EXPERIMENTO_ML.md").read_bytes(),
                       "EXPERIMENTO_ML.md", mime="text/markdown", on_click="ignore")


def mostrar_supervision(cola_base, capacidades, restantes, capacidad, disponibles, fecha, configuracion, reparto, transferibles):
    st.header("Planificación del equipo")
    st.caption("Vista de demostración. La selección de vista no controla permisos.")
    with st.expander("Filtrar solicitudes"):
        cola = filtrar_cola(cola_base)
    principal = cola.loc[cola["cola"].eq("Principal")]
    secundaria = cola.loc[cola["cola"].eq("Secundaria")]
    plan_equipo = plan_por_capacidad(cola_base.loc[cola_base["cola"].eq("Principal")], restantes, disponibles)
    plan = plan_equipo.loc[plan_equipo.index.isin(principal.index)]
    with st.container(key="indicadores"):
        pendientes, criticas, sin_asesor, duplicadas = st.columns(4)
        total_criticas = int(cola["nivel_prioridad"].eq("Crítica").sum())
        tarjeta(pendientes, "Pendientes de atención", len(principal), "Solo cola principal. Excluye los contactos sin respuesta.", "equipo-pendientes")
        tarjeta(criticas, "Solicitudes críticas", total_criticas, f"Sin primer contacto tras {configuracion.horas_criticas:g} h. Incluye asignadas y compartidas.", "equipo-criticas", bool(total_criticas))
        tarjeta(sin_asesor, "Sin asignar", int(cola["asesor"].eq("Sin asignar").sum()), "Solicitudes sin asesor en ambas colas.", "equipo-sin-asesor")
        tarjeta(duplicadas, "Posibles duplicados", int(cola["posible_duplicado"].sum()), "Solicitudes marcadas para revisión en ambas colas. Cuenta filas.", "equipo-duplicadas")
    st.caption("Indicadores de la jornada simulada con los filtros actuales. Excluyen las solicitudes cerradas y las ya gestionadas hoy.")

    tab_principal, tab_secundaria, tab_detalle, tab_sin_asesor = st.tabs(
        ["Plan diario", "Cola de revisión", "Detalle", "Distribución"]
    )
    with tab_principal:
        mostrar_plan(principal, plan, capacidad, disponibles, fecha)
    with tab_secundaria:
        st.markdown(f"**{len(secundaria):,} solicitudes** para revisar antes de otro intento de contacto.")
        if secundaria.empty:
            st.info("No hay solicitudes en revisión con estos filtros y esta fecha.")
        else:
            mostrar_tabla(secundaria, 420)
            st.caption("Casos filtrados que requieren revisar un intento previo antes de contactar de nuevo.")
    with tab_detalle:
        mostrar_detalle(cola, configuracion)
    with tab_sin_asesor:
        mostrar_distribucion(cola, plan, capacidades, restantes, reparto, transferibles)


def formulario_gestion(solicitud, asesor, fecha, gestiones, origen):
    identificador = solicitud["lead_id"]
    with st.form(f"gestion_{origen}_{identificador}"):
        accion = st.selectbox(
            "Resultado de la gestión", list(RESULTADOS_GESTION), index=None,
            placeholder="Selecciona un resultado",
        )
        validado = True
        if solicitud["posible_duplicado"]:
            validado = st.checkbox("Confirmo que revisé el posible duplicado")
        guardar = st.form_submit_button("Registrar gestión", type="primary")
        if guardar:
            if not validado:
                st.warning("Revisa el posible duplicado antes de registrar la gestión.")
                return
            try:
                gestion = crear_gestion(identificador, asesor, accion, fecha, gestiones)
            except ValueError as error:
                st.warning(str(error))
                return
            gestiones.append(gestion)
            st.session_state["gestion_confirmada"] = gestion
            st.rerun()


def mostrar_recomendacion(solicitud, asesor, fecha, gestiones, origen, en_plan=False):
    detalle, registro = st.columns([1.65, 1], gap="large")
    with detalle:
        st.subheader(f"Solicitud {solicitud['lead_id']}")
        critica = solicitud["nivel_prioridad"] == "Crítica"
        etapa = {
            "sin_contactar": "Primera atención",
            "en_seguimiento": "Seguimiento",
            "no_contesta": "Contacto sin respuesta",
        }[solicitud["estado"]]
        st.markdown(f":red[**Atención crítica**] · {etapa}" if critica else f"**{etapa}**")
        if origen == "principal":
            st.caption("Incluida en el plan de hoy." if en_plan else "Asignada a tu cartera · fuera del plan de hoy.")
        st.markdown(f"**{solicitud['accion_recomendada']}**")
        st.write(solicitud["motivo"])
        a, b, c = st.columns(3)
        tarjeta(a, "Espera", formato_espera(solicitud["espera_minutos"]), "Desde el alta si falta un primer intento.", f"espera-{origen}")
        tarjeta(b, "Estado", ESTADOS_VISIBLES[solicitud["estado"]], "Etapa actual de atención.", f"estado-{origen}")
        tarjeta(c, "Prioridad", solicitud["nivel_prioridad"], "Las críticas van primero por antigüedad.", f"prioridad-{origen}", critica)
    with registro:
        formulario_gestion(solicitud, asesor, fecha, gestiones, origen)


def mostrar_asesor(cola, capacidades, plan, ids_gestionables, fecha, gestiones):
    st.header("Mi jornada")
    if not capacidades:
        st.info("El CSV activo no contiene asesores para esta jornada. Consulta la cola en Gestión del equipo.")
        return
    asesor = st.selectbox(
        "¿Qué asesor eres?", list(capacidades), index=None, placeholder="Selecciona tu nombre", key="asesor_jornada",
    )
    if asesor is None:
        return

    confirmacion = st.session_state.pop("gestion_confirmada", None)
    if confirmacion and confirmacion.asesor == asesor:
        st.success(f"Se registró «{confirmacion.accion}» para {confirmacion.lead_id}.")
    correccion = st.session_state.pop("gestion_corregida", None)
    if correccion:
        st.success(correccion)
    disponibles = cola.loc[cola["asesor"].eq(asesor)]
    principal = disponibles.loc[disponibles["cola"].eq("Principal")]
    secundaria = disponibles.loc[disponibles["cola"].eq("Secundaria")]
    hechas = [g for g in gestiones_jornada(gestiones, fecha) if g.asesor == asesor]
    with st.container(key="indicadores"):
        asignadas, criticas, registradas = st.columns(3)
        total_criticas = int(principal["nivel_prioridad"].eq("Crítica").sum())
        tarjeta(asignadas, "Mis pendientes", len(principal), "Cartera personal.", "mis-pendientes")
        tarjeta(criticas, "Mis críticas", total_criticas, "Requieren atención urgente.", "mis-criticas", bool(total_criticas))
        tarjeta(registradas, "Mis gestiones de hoy", len(hechas), "Atendidas por mí.", "mis-gestiones")
    st.caption("Tus críticas forman parte de tus pendientes. Los contactos sin respuesta se revisan aparte.")
    capacidad = capacidades[asesor]
    mostrar_cobertura("Avance sobre tus cupos diarios", min(len(hechas), capacidad), capacidad)
    st.caption(f"Registraste {len(hechas)} gestiones. El plan del equipo incluye {int(plan['asesor'].eq(asesor).sum())} pendientes de tu cartera.")

    gestionables = principal.loc[principal["lead_id"].isin(ids_gestionables)]
    if len(gestionables) != len(principal):
        st.warning("Las solicitudes sin un ID único requieren revisión en Gestión del equipo.")
    if gestionables.empty:
        st.info("No hay solicitudes listas para gestionar en tu cola principal.")
    else:
        st.markdown("**Siguiente acción**")
        with st.container(border=True):
            mostrar_recomendacion(gestionables.iloc[0], asesor, fecha, gestiones, "principal", gestionables.index[0] in plan.index)
        siguientes = gestionables.iloc[1:6]
        if not siguientes.empty:
            st.subheader("Después de esta solicitud")
            mostrar_tabla(siguientes, 225)
            st.caption("El orden de tu cartera se mantiene aunque algunas solicitudes queden fuera del plan.")

    with st.expander("Contactos sin respuesta"):
        st.caption(
            f"{len(secundaria)} solicitudes en la cola secundaria. Ya hubo un intento de contacto y la persona no contestó. "
            "Revisa el historial antes de intentar nuevamente. Estos casos se consultan aparte de Mis pendientes y Mis críticas."
        )
        revisar = secundaria.loc[secundaria["lead_id"].isin(ids_gestionables)]
        if not revisar.empty:
            elegido = st.selectbox(
                "Solicitud para revisar", revisar["lead_id"].tolist(), index=None,
                placeholder="Selecciona una solicitud", key="revision_asesor",
            )
            if elegido is not None:
                fila = revisar.loc[revisar["lead_id"].eq(elegido)].iloc[0]
                mostrar_recomendacion(fila, asesor, fecha, gestiones, "revision")
        else:
            st.caption("Sin solicitudes disponibles para revisión.")

    mostrar_historial(hechas, gestiones)


def mostrar_historial(hechas, gestiones):
    with st.expander("Mis gestiones de hoy"):
        st.caption("Historial de esta sesión. Si recargas la página, las gestiones se pierden.")
        if not hechas:
            st.info("Aún no has registrado gestiones en esta jornada.")
            return
        st.dataframe(pd.DataFrame([
            {"Solicitud": g.lead_id, "Resultado": g.accion,
             "Registro UTC": g.registrada_utc.strftime("%d/%m/%Y %H:%M:%S")}
            for g in reversed(hechas)
        ]), hide_index=True, width="stretch")
        st.caption("Solo aparecen las gestiones del asesor seleccionado en esta jornada.")
        seleccionada = st.selectbox("Gestión a corregir", [g.lead_id for g in reversed(hechas)], index=None)
        if seleccionada is None:
            return
        gestion = next(g for g in hechas if g.lead_id == seleccionada)
        resultados = list(RESULTADOS_GESTION)
        with st.form(f"corregir_{gestion.lead_id}_{gestion.registrada_utc.isoformat()}"):
            accion = st.selectbox("Resultado corregido", resultados, index=resultados.index(gestion.accion))
            guardar, deshacer = st.columns(2)
            editar = guardar.form_submit_button("Guardar corrección", type="primary")
            retirar = deshacer.form_submit_button("Deshacer gestión")
            if editar or retirar:
                try:
                    corregir_gestion(gestiones, gestion, accion if editar else None)
                except ValueError as error:
                    st.warning(str(error))
                    return
                verbo = "Se corrigió" if editar else "Se deshizo"
                st.session_state["gestion_corregida"] = f"{verbo} la gestión de {gestion.lead_id}."
                st.rerun()


def mostrar_calidad(calidad_solicitudes, calidad_gasto):
    for titulo, calidad in [("Solicitudes", calidad_solicitudes), ("Gasto por canal", calidad_gasto)]:
        if calidad is None:
            continue
        st.subheader(titulo)
        filas, columnas = calidad["dimensiones_origen"]
        st.caption(f"{filas:,} filas · {columnas} columnas del CSV activo")
        faltantes = pd.Series(calidad["faltantes_origen"], name="Valores faltantes")
        st.dataframe(faltantes.rename_axis("Campo").reset_index(), hide_index=True, width="stretch")
        st.caption("Cuenta celdas vacías del archivo activo por campo. Una fila puede tener varios campos vacíos.")
        with st.expander(f"Comprobaciones de {titulo.lower()}"):
            st.json({k: v for k, v in calidad.items() if k not in ("faltantes_origen", "columnas", "dimensiones_origen")},
                    expanded=False)


def mostrar_metodologia(configuracion):
    st.subheader("Calibración de prioridad")
    st.write(
        "Los informes comparan configuraciones de pesos y muestran cuáles reproducen el orden por antigüedad."
    )
    explicar_algoritmo(configuracion)
    for fichero, nombre in [
        ("CALIBRACION_PRIORIDAD.md", "Descargar estudio de prioridad"),
        ("CALIBRACION_PESOS.md", "Descargar estudio de pesos"),
    ]:
        st.download_button(nombre, (RAIZ / fichero).read_bytes(), fichero, mime="text/markdown", on_click="ignore")


def mostrar_informes(cola, calidad, configuracion):
    tab_graficas, tab_modelo, tab_calibracion, tab_calidad = st.tabs(
        ["Gráficas de atención", "Evaluación del modelo", "Calibración", "Calidad de datos"]
    )
    with tab_graficas:
        mostrar_analisis(cola.loc[cola["cola"].eq("Principal")])
    with tab_modelo:
        mostrar_evaluacion_modelo()
    with tab_calibracion:
        mostrar_metodologia(configuracion)
    with tab_calidad:
        mostrar_calidad(*calidad)


def main():
    st.set_page_config(page_title="CLIVI Smart Queue", layout="wide", initial_sidebar_state="expanded")
    cabecera = st.container()
    vista = st.radio("Vista de trabajo", ["Asesor", "Gestión del equipo", "Análisis"], horizontal=True)
    gestion_equipo = vista == "Gestión del equipo"
    if gestion_equipo:
        with st.sidebar:
            st.header("Planificación")
            controles_archivos()

    solicitudes, calidad, clave_datos = cargar_datos(*ARCHIVOS[0])
    automatica = None
    if solicitudes is not None and solicitudes["fecha_registro"].notna().any():
        automatica = fecha_evaluacion_inicial(solicitudes)
    capacidad = st.session_state.get("capacidad_activa", CAPACIDAD_INICIAL)
    if gestion_equipo:
        with st.sidebar:
            cupos = st.number_input(
                "Tope diario del equipo", min_value=0, value=capacidad, step=1, key="control_capacidad",
                help="Límite total de gestiones de la jornada. El plan también está limitado por los cupos individuales.",
            )
            if cupos is not None:
                capacidad = st.session_state["capacidad_activa"] = cupos
            configurar_prioridad()
            configurar_jornada(automatica)

    fecha = st.session_state.get("jornada_manual") or automatica
    configuracion = ConfiguracionPrioridad(
        horas_criticas=st.session_state.get("umbral_activo", CONFIGURACION_INICIAL.horas_criticas),
    )
    with cabecera:
        encabezado(fecha)
    if solicitudes is None or fecha is None:
        st.info("En Gestión del equipo puedes cargar un CSV de solicitudes con fechas válidas.")
        return

    gestiones = st.session_state.setdefault("gestiones_por_csv", {}).setdefault(clave_datos, [])
    operativas = solicitudes_con_gestiones(solicitudes, gestiones, fecha)
    cola = generar_cola(operativas, fecha, configuracion)
    gestiones_hoy = gestiones_jornada(gestiones, fecha)
    hechas = {g.lead_id for g in gestiones_hoy}
    cola = cola.loc[~cola["lead_id"].isin(hechas)].copy()
    cola["posicion"] = cola.groupby("cola", sort=False).cumcount() + 1
    asesores_del_corte = operativas.loc[operativas["fecha_registro"].le(fecha), "asesor"]
    asesores = sorted(set(asesores_del_corte.dropna()) - {"Sin asignar"})
    configuradas = st.session_state.setdefault("capacidades_por_csv", {}).setdefault(clave_datos, {})
    if asesores:
        base, resto = divmod(CAPACIDAD_INICIAL, len(asesores))
        for i, asesor in enumerate(asesores):
            configuradas.setdefault(asesor, base + (i < resto))
    if gestion_equipo and asesores:
        with st.sidebar, st.expander("Capacidad individual"):
            st.caption("Cupos diarios por asesor. Cambiarlos ajusta el plan sin mover asignaciones existentes.")
            for asesor in asesores:
                cupos = st.number_input(asesor, min_value=0, value=configuradas[asesor], step=1,
                                        key=f"capacidad_{clave_datos}_{asesor}")
                if cupos is not None:
                    configuradas[asesor] = cupos
    capacidades = {asesor: configuradas[asesor] for asesor in asesores}
    por_asesor = Counter(g.asesor for g in gestiones_hoy)
    restantes = {asesor: max(cupos - por_asesor[asesor], 0) for asesor, cupos in capacidades.items()}
    capacidad_total = min(capacidad, sum(capacidades.values()))
    disponibles = min(max(capacidad - len(gestiones_hoy), 0), sum(restantes.values()))

    ids = solicitudes["lead_id"]
    ids_gestionables = set(ids.loc[ids.notna() & ~ids.duplicated(keep=False)])
    transferibles = set(cola.loc[cola["asesor"].eq("Sin asignar"), "lead_id"]) & ids_gestionables
    repartos = st.session_state.setdefault("repartos_por_csv", {}).setdefault(clave_datos, {})
    jornada = fecha.date()
    if jornada not in repartos:
        anterior = max((dia for dia in repartos if dia < jornada), default=None)
        repartos[jornada] = repartos.get(anterior, {}).copy()
    reparto = repartos[jornada]
    if transferibles.difference(reparto):
        completar_reparto(cola, reparto, restantes, ids_gestionables)
    cola = aplicar_reparto(cola, reparto, ids_gestionables)

    if vista == "Asesor":
        plan = plan_por_capacidad(cola.loc[cola["cola"].eq("Principal")], restantes, disponibles)
        mostrar_asesor(cola, capacidades, plan, ids_gestionables, fecha, gestiones)
    elif gestion_equipo:
        mostrar_supervision(cola, capacidades, restantes, capacidad_total, disponibles, fecha, configuracion, reparto, transferibles)
    else:
        _, calidad_gasto, _ = cargar_datos(*ARCHIVOS[1])
        mostrar_informes(cola, (calidad, calidad_gasto), configuracion)


if __name__ == "__main__":
    main()
