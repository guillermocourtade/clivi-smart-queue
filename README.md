# CLIVI Smart Queue

Aplicación interna de demostración para decidir qué solicitudes de información atender primero y por qué. Está pensada para asesores que empiezan el día con una lista de casos pendientes y una capacidad de atención limitada.

Proyecto independiente para un reto de contratación del puesto Growth & AI Builder. Utiliza exclusivamente datos ficticios de demostración y no está afiliado a CLIVI.

## Qué permite hacer

- Consultar la cola principal y revisar los intentos sin respuesta en una cola secundaria.
- Filtrar por asesor, canal y prioridad. Abrir el detalle de cada solicitud y ver su puntuación, motivo y acción recomendada.
- Planificar el día según la capacidad del equipo, identificar críticas que quedarían pendientes y descargar el plan o la cola filtrada en CSV.
- Proponer un reparto de solicitudes sin asesor, manteniendo el orden de prioridad y el límite de capacidad.
- Consultar indicadores, gráficas y los resultados del experimento de aprendizaje automático.

## Cómo se ordena la cola

La puntuación operativa va de 0 a 100. Por defecto combina **estado de atención (50 puntos)**, **tiempo de espera (40)** y **conversión histórica del canal (10)**. La configuración avanzada permite ajustar los pesos y el umbral crítico.

Las solicitudes sin contactar que superan el umbral crítico, inicialmente 24 horas, van primero por antigüedad. Las demás se ordenan por puntuación y luego por antigüedad. Las ventas y los casos sin interés quedan fuera, los intentos sin respuesta van a la cola secundaria y los posibles duplicados requieren revisión.

## Experimento de Machine Learning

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
| `modelo.py` | Experimento predictivo reproducible |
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

Abre [http://127.0.0.1:8501](http://127.0.0.1:8501). La app carga los archivos de `data/` por defecto. Puedes sustituirlos desde **Archivos CSV** en la barra lateral.

Para reproducir el experimento:

```bash
python modelo.py data/leads_ficticios.csv
```

**Streamlit Community Cloud** · El punto de entrada para un futuro despliegue es `app.py` en `main`. Las dependencias y los datos de demostración están en el repositorio.

## Limitaciones

La fecha de la cola corresponde a una simulación histórica. Los CSV no contienen fechas para los cambios de resultado ni para el último seguimiento. La puntuación ordena la atención y la probabilidad individual de venta queda sin estimar. El reparto es una propuesta calculada con la capacidad global y la carga visible en el plan. Los teléfonos se usan internamente para detectar coincidencias y no se muestran ni se exportan.

## Uso de inteligencia artificial

Se utilizó Codex para asistir en la implementación, las comprobaciones y la documentación. Las cifras publicadas provienen de ejecuciones sobre los CSV ficticios. El protocolo de usabilidad queda disponible para registrar pruebas reales.
