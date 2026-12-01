# CLIVI Smart Queue

Aplicación interna de demostración para decidir qué solicitudes de información atender primero y por qué. Está pensada para asesores que empiezan el día con una lista de casos pendientes y una capacidad de atención limitada.

Proyecto independiente para un reto de contratación del puesto Growth & AI Builder. Utiliza exclusivamente datos ficticios de demostración y no está afiliado a CLIVI.

## Vistas de trabajo

- **Asesor.** Selecciona tu nombre para ver tu cartera personal, tus críticas y tus gestiones. La siguiente solicitud muestra el motivo, la espera y si tiene cupo en el plan. Los contactos sin respuesta de tu cartera se revisan por separado. Puedes registrar, corregir y deshacer gestiones. Un posible duplicado exige confirmar la revisión.
- **Gestión del equipo.** Consulta la carga por asesor, los cupos individuales y del equipo, la cobertura del plan y las críticas que quedan fuera. Puedes ajustar capacidades, modificar el reparto de la sesión, filtrar y descargar el plan diario o la cola filtrada. Aquí también se cargan los CSV y se ajustan el umbral crítico y la fecha simulada.
- **Análisis.** Consulta gráficas de atención, calidad de los CSV, los informes de calibración y la evaluación retrospectiva de Machine Learning.

El reparto funciona desde el inicio de la jornada. Conserva los responsables existentes y distribuye los casos sin asesor en el orden vigente, según la carga y los cupos de cada persona. Las asignaciones se mantienen al registrar o corregir gestiones. El plan incluye únicamente solicitudes de la cola principal que caben en los cupos restantes individuales y del equipo. Una solicitud asignada puede quedar fuera del plan. Elegir una vista o un asesor es parte de la demostración y no verifica identidad ni permisos.

## Cómo se ordena la cola

La puntuación operativa combina **estado de atención (50 puntos)**, **espera lineal (50)** y **canal (0)**. Para primeras atenciones, los puntos de espera son `50 × min(espera / umbral, 1)`. El umbral inicial es **24 horas** y requiere validación operativa.

El orden se decide por bloques: críticas, primeras atenciones y seguimientos. Dentro de cada bloque se ordena por fecha de alta exacta e ID. Varias solicitudes pueden alcanzar 100 y conservar su orden por antigüedad. Ventas y casos sin interés salen de la cola. Los intentos sin respuesta van a revisión y los posibles duplicados conservan su marca.

El **50/50/0** es una opción interpretable entre configuraciones equivalentes. Se probaron **5,151 ternas** en **51,510 configuraciones**, y **1,002** del frente robusto reprodujeron el orden lexicográfico. Con 25 cupos, la fotografía de calibración dejaba 92 de 117 críticas fuera del plan. La simulación permite comparar reglas y no mide ventas adicionales ni una reducción de la espera. [Estudio de pesos](CALIBRACION_PESOS.md) · [Estudio de prioridad](CALIBRACION_PRIORIDAD.md)

## Experimento de Machine Learning

La pestaña **Evaluación del modelo** muestra resultados precalculados de ocho modelos y dos referencias sobre la misma evaluación temporal de 363 solicitudes y 21 ventas. A 25 cupos, el canal identificó 6 ventas frente a 5 de Random Forest y XGBoost. Random Forest tuvo la mayor Average Precision (0.2312). El mejor método varió por capacidad. Con 21 ventas y sin fechas de cierre, los intervalos son amplios y la fotografía no permite medir ventas adicionales por cambiar el orden de atención. La cola conserva la regla operativa. [Informe ampliado](EXPERIMENTO_ML.md) · [Script reproducible](experimento_modelos.py)

### Referencia histórica de la Fase 6

Se comparó una regresión logística con dos referencias simples. Se usaron **1,442 solicitudes para entrenamiento y 363 para evaluación**, con 81 y 21 ventas observadas respectivamente. El corte por fecha de registro fue el **30 de octubre de 2026 a las 17:07**. Se excluyeron seis filas del entrenamiento por compartir teléfono con la evaluación.

| Referencia | ROC-AUC | Average Precision | Brier Score ↓ | Precisión@25 | Lift@25 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tasa constante | 0.5000 | 0.0579 | 0.05451 | 4 % | 0.69× |
| Tasa por canal | 0.7306 | 0.1205 | **0.05204** | **24 %** | **4.15×** |
| Regresión logística | **0.7533** | **0.1692** | 0.05250 | 16 % | 2.77× |

La regresión ordenó mejor el conjunto completo, pero recuperó cuatro ventas entre las primeras 25 frente a seis de la referencia por canal. La aplicación conserva las reglas como único modo operativo. Este experimento retrospectivo no mide un efecto sobre ventas ni tiempos de espera.

## Tecnologías y estructura

Python, Pandas, Streamlit y Scikit-learn.

| Archivo | Función |
| --- | --- |
| `app.py` | Interfaz de Streamlit |
| `preparacion_datos.py` | Carga, limpieza y calidad de los datos |
| `priorizacion.py` | Puntuación y orden de las colas |
| `gestiones.py` | Captura y reproducción de gestiones de demostración |
| `reparto.py` | Reparto temporal y plan sujeto a cupos individuales y de equipo |
| `modelo.py` | Experimento predictivo reproducible |
| `calibracion_prioridad.py`, `optimizacion_pesos.py` | Análisis reproducibles y comparación de políticas |
| `data/` | CSV ficticios de solicitudes y gasto por canal |
| `requirements.txt` | Dependencias |
| `.streamlit/config.toml` | Tema y configuración compartida |
| [BITACORA.md](BITACORA.md) | Decisiones, limitaciones y comprobaciones |
| [PRUEBAS_USUARIOS.md](PRUEBAS_USUARIOS.md) | Protocolo para dos sesiones de usabilidad, pendiente de resultados reales |

## Instalación y ejecución

Desde la carpeta del repositorio:

```bash
python -m venv .venv
```

Activa el entorno con `.\.venv\Scripts\Activate.ps1` en PowerShell o con `source .venv/bin/activate` en macOS y Linux. Después ejecuta:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Abre [http://127.0.0.1:8501](http://127.0.0.1:8501). La app inicia en **Asesor** con los archivos de `data/`. La jornada simulada se fija a las 09:00 del día siguiente al último evento válido del CSV. Con los archivos de ejemplo es el **10 de noviembre de 2026**. Para cargar archivos o mover el reloj, abre **Gestión del equipo**.

Para reproducir el experimento:

```bash
python modelo.py data/leads_ficticios.csv
python calibracion_prioridad.py
python optimizacion_pesos.py
```

**Streamlit Community Cloud.** Selecciona `app.py` como punto de entrada. La app usa `requirements.txt`, rutas relativas al proyecto y Session State para las gestiones y el reparto. [Dependencias en Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)

## Limitaciones

La cola parte de una fotografía histórica. Los CSV carecen de fechas de cambio de resultado y de último seguimiento. Las gestiones nuevas registran el instante simulado y la hora de captura en UTC. Tanto las gestiones como las asignaciones son temporales. Se guardan en Session State por archivo de solicitudes y se pierden al recargar la página o reiniciar la app. Cada navegador tiene su propia sesión, sin sincronización ni cambios en los CSV. Al avanzar la fecha simulada, un caso pendiente puede volver en seguimiento o revisión.

La puntuación describe atención y la probabilidad individual de venta queda sin estimar. Los teléfonos se usan para detectar coincidencias y se omiten de la interfaz y las descargas. La evaluación de usabilidad con participantes sigue pendiente. [Estado de sesión de Streamlit](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state)

## Uso de inteligencia artificial

Se utilizó Codex para asistir en la implementación, las comprobaciones y la documentación. Las cifras publicadas provienen de ejecuciones sobre los CSV ficticios. El protocolo de usabilidad queda disponible para registrar pruebas reales.
