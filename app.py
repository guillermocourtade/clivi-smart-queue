"""Panel local de CLIVI Smart Queue."""

from collections import Counter
from datetime import datetime
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

from modelo import COLUMNAS_EXPERIMENTO, MEJORA_MINIMA_AP, VARIABLES, evaluar_modelo
from preparacion_datos import leer_csv, limpiar_gasto, limpiar_solicitudes
from priorizacion import (
    CONFIGURACION_INICIAL,
    ConfiguracionPrioridad,
    generar_cola,
)


FECHA_INICIAL = datetime(2026, 11, 9, 9)
CAPACIDAD_INICIAL = 25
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
CLAVE_CONFIG = "configuracion_prioridad"


def cargar_archivo(etiqueta, nombre_local, limpiar):
    archivo = st.file_uploader(etiqueta, type=["csv"], key=nombre_local)
    if archivo is not None:
        fuente = BytesIO(archivo.getvalue())
    else:
        muestra = Path(__file__).resolve().parent / "data" / nombre_local
        fuente = muestra if muestra.is_file() else None
    if fuente is None:
        return None

    try:
        datos, _ = limpiar(leer_csv(fuente))
    except (OSError, ValueError):
        st.error(f"{etiqueta}: revisa que el CSV esté en UTF-8 y tenga las columnas esperadas.")
        return None

    origen = "CSV cargado" if archivo is not None else "CSV local"
    st.caption(f"{origen} · {len(datos):,} filas")
    return datos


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


def mostrar_tabla(cola, altura):
    vista = cola[list(COLUMNAS_VISTA)].copy()
    vista["estado"] = vista["estado"].map(ESTADOS_VISIBLES)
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
        .st-key-indicadores [data-testid="stMetric"] { background: #FFFFFF; }
        .st-key-indicadores [data-testid="stColumn"]:nth-child(2) [data-testid="stMetricValue"] {
            color: #8E312A;
        }
        .st-key-resumen_plan { background: #FFFFFF; }
        </style>
    """)
    with st.container(key="encabezado"):
        titulo, evaluacion = st.columns([3, 1.35], vertical_alignment="center")
        with titulo:
            st.title("CLIVI Smart Queue", anchor=False)
            st.markdown("Consulta a quién atender primero y prepara tu plan del día.")
        with evaluacion, st.container(key="fecha_panel"):
            st.caption("Simulación histórica")
            valor = f"{fecha:%d/%m/%Y · %H:%M}" if fecha is not None else "Sin seleccionar"
            st.markdown(f"**{valor}**")


def restaurar_configuracion():
    for campo in (*PESOS, "horas_criticas"):
        st.session_state[campo] = getattr(CONFIGURACION_INICIAL, campo)
    st.session_state[CLAVE_CONFIG] = CONFIGURACION_INICIAL


def configurar_prioridad():
    if CLAVE_CONFIG not in st.session_state:
        restaurar_configuracion()
    with st.expander("Configuración avanzada"):
        st.caption("Ajusta los puntos máximos de cada componente. Los tres pesos deben sumar 100.")
        pesos = {
            campo: st.number_input(etiqueta, min_value=0, max_value=100, value=None, step=1, key=campo)
            for campo, etiqueta in PESOS.items()
        }
        horas = st.number_input(
            "Umbral crítico (horas)", min_value=0.25, value=None, step=0.25, key="horas_criticas"
        )
        st.button("Restaurar valores originales", on_click=restaurar_configuracion)
        if None in (*pesos.values(), horas) or sum(pesos.values()) != 100:
            st.warning("Completa el umbral y ajusta los pesos para que sumen 100. Sigue activa la última configuración válida.")
        else:
            st.session_state[CLAVE_CONFIG] = ConfiguracionPrioridad(**pesos, horas_criticas=horas)
    return st.session_state[CLAVE_CONFIG]


def explicar_algoritmo(configuracion):
    estado, espera, canal = configuracion.peso_estado, configuracion.peso_espera, configuracion.peso_canal
    puntos_estados = configuracion.puntos_por_estado
    with st.expander("Cómo se calcula la prioridad"):
        st.markdown(f"""
- **Estado de atención (hasta {estado} puntos).** Sin contactar suma {puntos_estados["sin_contactar"]:g}, en seguimiento suma {puntos_estados["en_seguimiento"]:g} y no contesta suma {puntos_estados["no_contesta"]:g}. Los casos sin respuesta se revisan en la cola secundaria.
- **Tiempo de espera (hasta {espera} puntos).** Se mide desde el registro para las solicitudes sin contactar. Los tramos mantienen sus límites. Las ya atendidas reciben cero puntos provisionales porque falta la fecha del último seguimiento.
- **Conversión histórica del canal (hasta {canal} puntos).** La tasa de cada canal se divide entre la mayor tasa al corte. El resultado se multiplica por {canal}.
- **Prioridad obligatoria.** Las solicitudes sin contactar que superan {configuracion.horas_criticas:g} horas van primero por antigüedad. Las demás se ordenan por puntuación y, en empate, por fecha de registro.

La puntuación se basa en reglas. La fotografía histórica permite verificar el corte para eventos fechados. La fecha de cambio de resultado y la del último seguimiento siguen siendo desconocidas.
""")


def mostrar_plan(principal, plan, capacidad, fecha):
    fuera = principal.iloc[capacidad:]
    criticas_fuera = int(fuera["nivel_prioridad"].eq("Crítica").sum())
    st.subheader("Plan diario")
    with st.container(key="resumen_plan", border=True):
        atendibles, pendientes, criticas = st.columns(3)
        atendibles.metric("En el plan", len(plan))
        pendientes.metric("Después del plan", len(fuera))
        criticas.metric("Críticas fuera del plan", criticas_fuera)
    if criticas_fuera:
        st.warning(
            f"La capacidad de {capacidad:,} cupos deja {criticas_fuera:,} solicitudes críticas fuera del plan."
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
        st.info("El plan está vacío. Aumenta la capacidad diaria para incluir solicitudes.")
    else:
        mostrar_tabla(plan, 465)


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
    st.metric("Puntuación de prioridad", f"{solicitud['puntuacion_total']:.2f} / 100")
    st.caption("La puntuación ordena la atención. La probabilidad individual de venta queda sin estimar.")
    for columna, (campo, etiqueta) in zip(st.columns(3), PESOS.items()):
        componente = campo.removeprefix("peso_")
        puntos = solicitud[f"puntos_{componente}"]
        columna.metric(etiqueta, f"{puntos:.2f} / {getattr(configuracion, campo)}", border=True)
    espera = formato_espera(solicitud["espera_minutos"], completo=True)
    st.markdown(f"**Tiempo de espera** · {espera}")
    st.markdown(f"**Motivo** · {solicitud['motivo']}")
    if solicitud["nivel_prioridad"] == "Crítica":
        st.caption(f"Supera {configuracion.horas_criticas:g} h sin contactar. El bloque crítico se ordena por antigüedad.")
    else:
        st.caption("Su cola se ordena por puntuación y, en caso de empate, por antigüedad.")
    st.markdown(f"**Acción recomendada** · {solicitud['accion_recomendada']}")
    if solicitud["posible_duplicado"]:
        st.warning("Posible duplicado. Revisa las solicitudes relacionadas antes de contactar.")


def proponer_asesores(plan, asesores):
    """Equilibra los cupos ya ocupados y los propuestos dentro del plan diario."""
    carga = Counter(plan["asesor"])
    propuesta = {}
    if asesores:
        for indice in plan.index[plan["asesor"].eq("Sin asignar")]:
            asesor = min(asesores, key=lambda nombre: (carga[nombre], nombre))
            propuesta[indice] = asesor
            carga[asesor] += 1
    return pd.Series(propuesta, dtype="string")


def mostrar_sin_asignar(cola, plan, asesores):
    disponibles = st.multiselect(
        "Asesores disponibles", asesores, placeholder="Elige uno o más asesores", key="asesores_reparto"
    )
    st.caption("La propuesta usa los cupos de la cola principal y equilibra la carga de los asesores seleccionados.")
    sin_asesor = cola.loc[cola["asesor"].eq("Sin asignar")]
    if sin_asesor.empty:
        st.info("No hay solicitudes sin asesor con estos filtros y esta fecha.")
        return

    propuesta = proponer_asesores(plan, disponibles)
    st.markdown(f"**{len(propuesta):,} de {len(sin_asesor):,} solicitudes** con asesor propuesto")
    st.caption("La propuesta es solo para consulta. Cada solicitud conserva su acción de contacto o revisión.")
    vista = sin_asesor[["cola", "posicion", "lead_id", "nivel_prioridad", "accion_recomendada"]].rename(
        columns={"cola": "Cola", **COLUMNAS_VISTA}
    )
    vista["Situación"] = "Fuera del plan"
    vista.loc[vista["Cola"].eq("Secundaria"), "Situación"] = "Revisión secundaria"
    vista.loc[vista.index.isin(plan.index), "Situación"] = "En el plan"
    vista["Asesor propuesto"] = propuesta.reindex(vista.index).fillna("—")
    st.dataframe(vista, hide_index=True, width="stretch")


def mostrar_analisis(principal):
    if principal.empty:
        st.info("No hay solicitudes en la cola principal para analizar con estos filtros y esta fecha.")
        return

    st.caption("Datos de la cola principal con los filtros actuales, antes del límite de capacidad.")
    asesores, prioridades = st.columns(2)
    asesores.markdown("**Pendientes por asesor**")
    por_asesor = principal["asesor"].value_counts().rename_axis("Asesor").reset_index(name="Solicitudes")
    asesores.bar_chart(por_asesor, x="Asesor", y="Solicitudes", horizontal=True, color="#0B6370")
    prioridades.markdown("**Distribución por prioridad**")
    por_nivel = principal["nivel_prioridad"].value_counts().reindex(list(COLORES_PRIORIDAD), fill_value=0)
    prioridades.bar_chart(por_nivel, x_label="Prioridad", y_label="Solicitudes", color="#387F7A", sort=False)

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


@st.cache_data(show_spinner=False, max_entries=4)
def informe_modelo(solicitudes):
    return evaluar_modelo(solicitudes)


def mostrar_evaluacion_modelo(solicitudes):
    st.subheader("Ventas observadas en el histórico")
    st.caption("Experimento retrospectivo. Las métricas corresponden al CSV cargado y son independientes de la fecha de la cola.")
    try:
        informe = informe_modelo(solicitudes[COLUMNAS_EXPERIMENTO])
    except ValueError as error:
        st.info(f"No hay datos suficientes para comparar las referencias. {error}")
        return

    k = informe["k"]
    entrenamiento, prueba = informe["entrenamiento"], informe["evaluacion"]
    a, b, c = st.columns(3)
    a.metric("Registros de entrenamiento", entrenamiento["registros"], border=True)
    b.metric("Registros de evaluación", prueba["registros"], border=True)
    c.metric("Ventas observadas en evaluación", prueba["ventas"], border=True)

    metricas = pd.DataFrame.from_dict(informe["metricas"], orient="index").rename(columns={
        "roc_auc": "ROC-AUC",
        "average_precision": "Average Precision (AP)",
        "brier": "Brier Score",
        "precision_k": f"Precision@{k}",
        "lift_k": f"Lift@{k}",
        "ventas_k": f"Ventas en {k}",
    }).reset_index(names="Referencia")
    st.markdown("**Métricas comparativas**")
    st.dataframe(
        metricas, hide_index=True, width="stretch",
        column_config={
            nombre: st.column_config.NumberColumn(format="%.4f")
            for nombre in metricas.columns[1:-1]
        },
    )
    st.caption(
        "ROC-AUC y Average Precision resumen la capacidad de ordenar ventas observadas. "
        f"Un Brier menor indica menos error en las estimaciones. Precision@{k} es la proporción "
        f"de ventas entre las primeras {k} y Lift@{k} la compara con el {informe['tasa_evaluacion']:.2%} de la muestra."
    )

    canal = informe["metricas"]["Por canal"]["ventas_k"]
    modelo = informe["metricas"]["Regresión logística"]["ventas_k"]
    st.markdown("**Conclusión operativa**")
    lectura = (
        "El resultado comercial merece una validación con etiquetas fechadas."
        if informe["supera_canal"]
        else "La regresión quedó por debajo del criterio de adopción."
    )
    st.info(
        f"Se conserva la cola basada en reglas. Entre las primeras {k} solicitudes, "
        f"la regresión encontró {modelo} ventas observadas y la referencia por canal encontró {canal}. {lectura}"
    )
    with st.expander("Metodología, variables y limitaciones"):
        st.markdown(
            f"El corte por fecha de registro fue el **{informe['fecha_corte']}**. "
            f"El entrenamiento conservó **{entrenamiento['ventas']} ventas** y la evaluación **{prueba['ventas']}**. "
            f"Se retiraron **{informe['excluidos_por_telefono']}** filas del entrenamiento por compartir teléfono "
            f"con la evaluación y **{informe['excluidos_sin_fecha_o_resultado']}** filas sin fecha o resultado."
        )
        st.markdown(
            "Las referencias usan la tasa global o la tasa por canal del entrenamiento. "
            "La regresión logística codifica las categorías de registro. Los faltantes tienen una categoría propia "
            "y las categorías nuevas quedan sin coeficiente. Los empates en el top se resuelven por antigüedad."
        )
        st.markdown("**Variables** · " + ", ".join(VARIABLES.values()))
        st.markdown(
            f"El criterio experimental exige mejorar Average Precision al menos {MEJORA_MINIMA_AP:.2f}, "
            "encontrar más ventas en el top y mantener o reducir el error Brier frente al canal."
        )
        st.markdown(
            "La etiqueta indica una venta registrada en la fotografía. Seguimiento, sin respuesta y sin contactar "
            "pueden terminar en una venta. Las solicitudes recientes pudieron tener menos tiempo para madurar. "
            "El CSV carece de fecha de venta, así que se desconoce cuándo estuvo disponible cada etiqueta. "
            "La puntuación de la cola ordena la atención. Este experimento tampoco mide el efecto de contactar en las ventas o la espera."
        )
    with st.expander("Factores principales de la regresión"):
        st.caption("Los coeficientes positivos elevan la estimación y los negativos la reducen. Describen asociaciones del histórico.")
        factores = pd.DataFrame(informe["factores"]).rename(columns={
            "variable": "Variable", "categoria": "Categoría", "coeficiente": "Coeficiente",
        })
        st.dataframe(
            factores, hide_index=True, width="stretch",
            column_config={"Coeficiente": st.column_config.NumberColumn(format="%+.3f")},
        )


def main():
    st.set_page_config(page_title="CLIVI Smart Queue", layout="wide", initial_sidebar_state="expanded")
    with st.sidebar:
        st.header("Planificación")
        with st.expander("Archivos CSV"):
            solicitudes = cargar_archivo("Solicitudes", "leads_ficticios.csv", limpiar_solicitudes)
            cargar_archivo("Gasto por canal (opcional)", "gasto_por_canal.csv", limpiar_gasto)
        configuracion = configurar_prioridad()
        dia = st.date_input("Fecha", value=FECHA_INICIAL.date(), format="DD/MM/YYYY")
        hora = st.time_input("Hora", value=FECHA_INICIAL.time(), step=60)
        fecha = datetime.combine(dia, hora) if dia is not None and hora is not None else None
        if solicitudes is not None and fecha is not None:
            cola_base = generar_cola(solicitudes, fecha, configuracion)
            st.subheader("Filtros")
            cola = filtrar_cola(cola_base)
        capacidad = st.number_input(
            "Capacidad diaria", min_value=0, value=CAPACIDAD_INICIAL, step=1,
            help="Cupos de trabajo de la cola principal, incluidos los casos que requieren revisión.",
        )
        if capacidad is None:
            capacidad = CAPACIDAD_INICIAL

    encabezado(fecha)
    if fecha is None:
        st.info("Selecciona una fecha y una hora de evaluación en la barra lateral.")
        explicar_algoritmo(configuracion)
        return
    if solicitudes is None:
        st.info("Carga el CSV de solicitudes en la barra lateral para generar la cola.")
        explicar_algoritmo(configuracion)
        return

    principal = cola.loc[cola["cola"].eq("Principal")]
    secundaria = cola.loc[cola["cola"].eq("Secundaria")]
    plan = principal.head(capacidad)
    with st.container(key="indicadores"):
        pendientes, criticas, sin_asesor, duplicadas = st.columns(4)
        pendientes.metric("Pendientes de atención", len(principal), border=True)
        criticas.metric("Solicitudes críticas", int(cola["nivel_prioridad"].eq("Crítica").sum()), border=True)
        sin_asesor.metric("Sin asignar", int(cola["asesor"].eq("Sin asignar").sum()), border=True)
        duplicadas.metric("Posibles duplicados", int(cola["posible_duplicado"].sum()), border=True)

    tab_principal, tab_secundaria, tab_detalle, tab_sin_asesor, tab_analisis, tab_modelo = st.tabs(
        ["Cola principal", "Cola secundaria", "Detalle", "Sin asignar", "Análisis", "Evaluación del modelo"]
    )
    with tab_principal:
        mostrar_plan(principal, plan, capacidad, fecha)
    with tab_secundaria:
        st.markdown(f"**{len(secundaria):,} solicitudes** para revisar antes de otro intento de contacto.")
        if secundaria.empty:
            st.info("No hay solicitudes en revisión con estos filtros y esta fecha.")
        else:
            mostrar_tabla(secundaria, 420)
    with tab_detalle:
        mostrar_detalle(cola, configuracion)
    with tab_sin_asesor:
        asesores = sorted(set(cola_base["asesor"].dropna()) - {"Sin asignar"})
        mostrar_sin_asignar(cola, plan, asesores)
    with tab_analisis:
        mostrar_analisis(principal)
    with tab_modelo:
        mostrar_evaluacion_modelo(solicitudes)

    explicar_algoritmo(configuracion)


if __name__ == "__main__":
    main()
