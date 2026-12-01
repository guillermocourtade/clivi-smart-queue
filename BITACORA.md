# CLIVI Smart Queue · Fase 1

**27 de noviembre de 2026**

## Archivos de origen

Ambos CSV usan coma como separador y se leen como UTF-8. Se conservan los originales en Descargas. La carga inicial es textual para preservar los identificadores y los ceros iniciales de los teléfonos.

| Archivo | Dimensiones | Columnas y tipos preparados |
| --- | ---: | --- |
| `leads_ficticios.csv` | 1,811 filas × 13 columnas | Texto: `lead_id`, `canal`, `anuncio`, `estado`, `objetivo`, `telefono`, `asesor`, `resultado`. Fecha y hora: `fecha_registro`, `primer_contacto`. Numérico: `edad`, `plan_de_interes`, `monto_venta`. |
| `gasto_por_canal.csv` | 126 filas × 3 columnas | Fecha: `fecha`. Texto: `canal`. Numérico: `gasto_mxn`. |

## Decisiones y supuestos

- Las fechas de solicitudes usan día/mes/año y hora de 24 horas (`DD/MM/AAAA HH:MM`). Aparecen días mayores que 12, lo que confirma el orden. El gasto usa `AAAA-MM-DD`. Los archivos carecen de zona horaria, así que las marcas conservan las horas registradas.
- Se recortan espacios exteriores y se normalizan las variantes de mayúsculas y acentos para los catálogos conocidos. Por ejemplo, `Organico` pasa a `Orgánico`. Las categorías fuera del catálogo se conservan y se cuentan. Los campos vacíos y las conversiones inválidas se representan como faltantes y se contabilizan por separado.
- Se preserva el teléfono de origen y se agrega un número normalizado de diez dígitos. Se retiran separadores usuales y el prefijo mexicano 52 si antecede a diez dígitos. Un teléfono repetido con edad y estado coincidentes en todo el grupo se marca como coincidencia clara para revisión. Si esos datos difieren o faltan, se marca como ambiguo. Una coincidencia clara indica un perfil compatible. Las distintas fechas de registro permiten conservar cada fila como una solicitud y el criterio por teléfono no confirma identidad.
- Las edades menores de 18, mayores de 120 y las fraccionarias se señalan para revisión. El umbral inferior supone un programa de adultos y sirve para señalar casos sin descartar registros. Se mantienen los montos cero.
- La conversión histórica es el número de solicitudes con resultado `venta` dividido entre todas las solicitudes del grupo, incluidas las que siguen abiertas o tienen monto cero. Se mide por solicitud.
- El informe de consola muestra agregados y omite teléfonos, identificadores, asesores y filas individuales. Las funciones mantienen los datos preparados en memoria para su uso posterior.

## Hallazgos de calidad

- **Vacíos en solicitudes.** Hay 170 anuncios vacíos, todos de Referido u Orgánico. Las 117 solicitudes `sin_contactar` carecen de asesor y fecha de primer contacto. Las 1,709 filas con un resultado distinto de `venta` carecen de monto. Los demás campos están completos. El archivo de gasto está completo.
- **Edades y ventas.** Hay 14 edades atípicas (cinco de 0, cinco de 3, una de 140 y tres de 199) y cinco ventas con monto cero. Las otras 97 ventas tienen monto positivo.
- **Duplicados.** Hay 70 teléfonos repetidos en 140 filas. 68 teléfonos (136 filas) tienen perfil compatible y dos (cuatro filas) son ambiguos. Las fechas de registro difieren dentro de los 70 pares. Se conservaron las 1,811 filas. Hay cero filas idénticas, cero IDs repetidos y cero claves de gasto fecha–canal repetidas.
- **Fechas.** Los registros van del 28 de septiembre al 8 de noviembre de 2026. Los primeros contactos van del 28 de septiembre al 9 de noviembre de 2026. Los 1,694 contactos registrados ocurrieron entre 3 y 2,471 minutos después del registro. Hay cero fechas inválidas y cero contactos anteriores al registro.
- **Gasto.** Hay 42 fechas del 28 de septiembre al 8 de noviembre de 2026, con una fila diaria para cada uno de Meta, TikTok y Google. Los importes diarios por canal van de 319 a 3,636 MXN. Todas las solicitudes de esos canales tienen una fila de gasto para su fecha. Referido y Orgánico carecen de filas en el archivo de gasto.

## Resultados de referencia

| Canal | Sin contactar | No contesta | En seguimiento | No interesado | Venta | Solicitudes | Conversión |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Meta | 57 | 366 | 316 | 188 | 52 | 979 | 5.31 % |
| TikTok | 37 | 227 | 123 | 99 | 3 | 489 | 0.61 % |
| Google | 12 | 44 | 50 | 40 | 27 | 173 | 15.61 % |
| Referido | 8 | 24 | 38 | 24 | 15 | 109 | 13.76 % |
| Orgánico | 3 | 21 | 19 | 13 | 5 | 61 | 8.20 % |
| **Total** | **117** | **682** | **546** | **364** | **102** | **1,811** | **5.63 %** |

## Comprobación

Desde la carpeta del proyecto, en PowerShell:

```powershell
python -m pip install -r .\requirements.txt
python -B .\preparacion_datos.py .\data\leads_ficticios.csv .\data\gasto_por_canal.csv
```

Si el alias `python` abre Microsoft Store o da error en este equipo, usa `& "$env:LOCALAPPDATA\Python\bin\python.exe"` al inicio de ambos comandos en lugar de `python`.

Se ejecutó el informe con Python 3.15.2 y Pandas 3.1.1 sobre ambos CSV. Los conteos y las tasas de cada canal coincidieron con un cálculo independiente usando la biblioteca estándar de Python. También se probaron en memoria una fecha ambigua por su formato, una fecha inválida, un teléfono con cero inicial y prefijo 52, un perfil incompleto y tablas vacías.

## Asistencia de IA

Codex asistió en la inspección agregada, la implementación de las funciones, la comprobación numérica y la redacción de esta bitácora. Los datos se procesaron localmente y las salidas usadas para revisar la calidad se limitaron a agregados.

# Fase 2 · Priorización de solicitudes

**27 de noviembre de 2026**

## Decisiones

- `priorizacion.py` reutiliza la carga, limpieza y agregación por canal de la Fase 1. Los pesos y umbrales se editan al inicio del módulo. Los niveles de presentación son Crítica tras más de 24 h sin contactar, Alta desde 70 puntos, Media desde 25 y Baja por debajo de 25.
- La evaluación predeterminada es el **9 de noviembre de 2026 a las 09:00**, el día siguiente al último registro. Se trata de una simulación sobre una fotografía histórica. Se filtran altas posteriores al corte y filas cuyo primer contacto quedó fuera del intervalo entre el alta y la evaluación. Un estado distinto de `sin_contactar` requiere primer contacto registrado para que la fila se use en la simulación. Esta regla deja 38 filas fuera de la evaluación inicial, tanto para la cola como para la conversión. El CSV carece de fechas de cambio de resultado, cierre y último seguimiento. Solo se puede verificar el corte de los eventos fechados.
- La conversión se recalcula entre las filas admitidas por el corte, con las ventas divididas entre las solicitudes de cada canal. Los puntos del canal usan las tasas sin redondear. Un canal sin tasa recibe cero, al igual que todos los canales si faltan ventas en la muestra.
- Las solicitudes críticas encabezan la cola principal por antigüedad. Las demás se ordenan dentro de su cola por puntuación descendente y luego por fecha de registro ascendente. El ID desempata cuando coinciden ambas claves. Las posiciones empiezan en 1 en cada cola. `no_contesta` va a revisión en la cola secundaria. Las filas ya contactadas tienen espera desconocida y cero puntos provisionales de espera.
- Si un teléfono normalizado aparece en más de una solicitud registrada al corte, se marcan todas las filas elegibles de ese grupo y su acción pasa a revisión de posible duplicado. Se conservan los registros ambiguos y su puntuación. La detección usa el teléfono normalizado como señal de repetición. La edad, el objetivo de salud y el monto de venta quedan fuera de la priorización. El teléfono se usa internamente y se excluye de la tabla de salida.

## Resultados comprobados

La ejecución sobre el CSV original produjo **651 solicitudes en la cola principal y 667 en la secundaria**. Las 117 solicitudes sin contactar aparecieron como «Sin asignar». De ellas, 116 superaban las 24 h. Se marcaron 109 filas de ambas colas para revisión por posible duplicado.

| Canal | Conversión al corte | Puntos de canal |
| --- | ---: | ---: |
| Google | 15.98 % | 10.00 |
| Referido | 14.02 % | 8.77 |
| Orgánico | 8.47 % | 5.30 |
| Meta | 5.43 % | 3.40 |
| TikTok | 0.63 % | 0.39 |

En una comprobación breve con Pandas 3.1.1 se verificaron la exclusión de ventas y no interesados, el corte temporal, el cálculo de puntos por canal, el rango de 0 a 100, el orden y las posiciones de ambas colas, el tratamiento de asesores vacíos, las acciones ante posibles duplicados y la espera desconocida de las solicitudes contactadas. Un ejemplo en memoria verificó los límites de los tramos, incluidas las 24 h exactas.

```powershell
python -B .\priorizacion.py .\data\leads_ficticios.csv
```

La consola muestra los 10 primeros IDs, sus puntuaciones y motivos. El argumento `--evaluacion "2026-11-09 09:00"` permite cambiar el corte. El DataFrame completo se obtiene con `generar_cola(solicitudes_preparadas, fecha_evaluacion)`.

Codex asistió en la implementación, las comprobaciones de la cola y la documentación de la simulación.

# Fase 3 · Aplicación local en Streamlit

**28 de noviembre de 2026**

## Implementación y decisiones

- `app.py` reutiliza las funciones de preparación y priorización. La interfaz usa español, diseño amplio, tema azul petróleo y componentes nativos de Streamlit. Los niveles se distinguen por texto y color en la tabla.
- La barra lateral permite cargar el CSV de solicitudes y el CSV opcional de gasto. Si no se adjunta un archivo, la app busca el nombre original en la carpeta del proyecto y en Descargas. El gasto se valida por separado y la puntuación sigue usando la conversión de las solicitudes.
- El corte inicial de la demostración es el **9 de noviembre de 2026 a las 09:00** y puede editarse. Los filtros por asesor, canal y prioridad se aplican a ambas colas. Los indicadores reflejan los registros filtrados antes del límite de capacidad. Críticas, sin asignar y posibles duplicados cuentan filas de ambas colas.
- La cola principal muestra hasta 25 solicitudes por defecto. La capacidad es configurable. Los filtros y la capacidad conservan las posiciones y el orden del algoritmo. La cola secundaria reserva los casos para revisión previa a otro contacto.
- La descarga incluye la cola principal filtrada completa en UTF-8, con la posición original, las puntuaciones, las recomendaciones y la marca de posible duplicado. La tabla y el CSV omiten los teléfonos.
- Se añadió Streamlit como dependencia directa. El tema y el acceso por loopback se configuran en `.streamlit/config.toml`, con las métricas de uso de Streamlit desactivadas.

## Comprobación

La app se inició con Streamlit 1.67.0 y respondió en `http://127.0.0.1:8501`. Con los originales, los indicadores mostraron **651 pendientes en la cola principal, 116 críticas, 117 sin asignar y 109 filas con posibles duplicados**. En Chrome se comprobó la vista y se descargó el CSV principal de 651 filas ordenadas. Con AppTest se cargaron ambos archivos y se contrastó el orden de las tablas con `generar_cola`. Al combinar «Sin asignar», «Meta» y «Crítica» con capacidad de tres, la tabla mostró tres filas y el CSV conservó las 57 filas filtradas en orden. [Documentación de AppTest](https://docs.streamlit.io/develop/api-reference/app-testing)

## Limitaciones

La app trabaja sobre una fotografía histórica. El corte se comprueba para los eventos fechados del CSV. Los cambios de resultado y los últimos seguimientos carecen de marca temporal. La capacidad limita la vista de trabajo y la descarga conserva toda la selección filtrada.

## Ejecución local

Desde la carpeta del proyecto en PowerShell:

```powershell
& "$env:LOCALAPPDATA\Python\bin\python.exe" -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
& .\.venv\Scripts\python.exe -m streamlit run .\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Abre [CLIVI Smart Queue](http://127.0.0.1:8501).

Codex asistió en la implementación, la comprobación local y la documentación.

# Fase 4 · Operación diaria

**28 de noviembre de 2026**

## Decisiones

- La configuración avanzada empieza en **50/40/10** y **24 horas**. Una configuración válida recalcula la cola al editar los controles. Si los pesos no suman 100 o falta un valor, sigue activa la última configuración válida. El botón de restaurar recupera los valores originales de la sesión.
- Los pesos cambian el máximo de cada componente y conservan las proporciones y los tramos existentes. El umbral configurable decide qué solicitudes entran en el bloque crítico, que siempre se ordena por antigüedad. Los puntos de espera conservan el tramo máximo de más de 24 horas.
- El detalle muestra la posición, los puntos obtenidos sobre el máximo de cada componente, la espera conocida en días, horas y minutos, el motivo y la acción. Un posible duplicado conserva la acción de revisión y muestra una advertencia. La puntuación sigue siendo operativa y la probabilidad individual de venta queda sin estimar.
- El plan diario toma los primeros casos de la cola principal filtrada hasta llenar la capacidad. Cada fila ocupa un cupo, incluidos los casos de la cola principal que requieren revisión. La cola secundaria se consulta aparte. Los dos CSV conservan las posiciones y las acciones sin incluir teléfonos.
- La vista «Sin asignar» muestra las solicitudes filtradas sin asesor. La propuesta recorre las que caben en el plan por prioridad. Para cada caso elige al asesor seleccionado con menor carga dentro del plan actual, contando sus solicitudes ya previstas y las propuestas anteriores. Los empates se resuelven por nombre. La disponibilidad la indica la persona usuaria y el cálculo usa la capacidad global. Las propuestas permanecen en la vista y no cambian los CSV ni el CRM.
- La pestaña «Análisis» usa tres gráficas nativas sobre la cola principal filtrada antes del límite diario. Muestra pendientes por asesor, nivel de prioridad y antigüedad de las solicitudes sin contactar. Se conservaron las dependencias existentes. [Referencia de gráficas de Streamlit](https://docs.streamlit.io/1.50.0/develop/api-reference/charts/st.bar_chart)

## Comprobación

- Con el CSV original, el plan de **25 cupos** dejó **626 solicitudes pendientes**, incluidas **91 críticas**, y mostró la advertencia.
- Con cinco cupos y dos asesores seleccionados, las cinco propuestas siguieron el orden del plan y se repartieron **3/2**. Se comprobaron los dos CSV por separado, con **5** y **651** filas respectivamente, y el detalle de un posible duplicado.
- Con pesos **20/20/60** y umbral de **48 horas**, el bloque crítico quedó en **113 solicitudes**, ordenadas por antigüedad. El primer caso obtuvo **42.35 puntos**. Se verificaron la validación de la suma, el botón de restauración y la presencia de las tres gráficas.

## Limitaciones

Los ajustes viven en la sesión de Streamlit. La propuesta usa la carga visible en el plan y se desconoce la disponibilidad individual fuera de ese plan. La aplicación sigue siendo una simulación sobre una fotografía histórica, con fechas de resultado y último seguimiento desconocidas.

Codex asistió en la implementación, la comprobación de las funciones nuevas y la documentación.

# Fase 5 · Diseño y experiencia de uso

**28 de noviembre de 2026**

- Se renovaron el encabezado, el tema y las tarjetas con una paleta de azul petróleo, blanco y gris claro. La fecha aparece identificada como simulación histórica y el color de alerta se concentra en las solicitudes críticas.
- La pantalla inicial reúne los indicadores, el resumen de capacidad y la cola principal. Posición, ID, prioridad, espera, acción y motivo aparecen primero en la tabla. La carga de archivos y la configuración avanzada quedan plegadas en la barra lateral. Se conservaron las pestañas y el formato de los CSV.
- La preparación de datos, el algoritmo y las dependencias se conservaron. Los ajustes se limitaron a `app.py` y al tema de Streamlit.

En una comprobación en Chrome con los CSV originales se revisó la pantalla y se descargó el plan diario. Los indicadores mostraron **651 pendientes, 116 críticas, 117 sin asignar y 109 posibles duplicados**. El plan conservó los **25 cupos**, las **626 pendientes** y las **91 críticas fuera del plan**. Los diez primeros IDs coincidieron con el orden de la Fase 2. La captura se guardó en `captura-fase-5.png`.

# Fase 6 · Experimento de ventas observadas

**28 de noviembre de 2026**

## Metodología

- Se probó una regresión logística en `modelo.py` con regularización y configuración de Scikit-learn, sin búsqueda de hiperparámetros. Las cinco entradas están disponibles al registro: canal, anuncio, plan de interés, día de la semana y hora agrupada por hora del día. One-hot representa los faltantes como categoría y las categorías desconocidas sin activar una columna. [Referencia de OneHotEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html)
- La etiqueta vale 1 cuando el CSV registra `venta` y 0 para los demás resultados observados. Antes del corte se descartan filas sin fecha de registro o resultado. El corte se fija cerca del percentil 80 de fechas de alta, con todos los registros de la misma marca de tiempo en un solo lado. Se purgan del entrenamiento los teléfonos normalizados presentes en evaluación y se conserva completa la muestra posterior. El teléfono se usa solo para esta separación.
- Las tres referencias se evalúan sobre el mismo conjunto posterior. La constante usa la tasa global del entrenamiento, y la referencia por canal usa exclusivamente tasas del entrenamiento, con la global para canales nuevos. La capacidad fija de referencia es 25. Los empates se resuelven por antigüedad y, cuando coincide la fecha, por orden de origen. Lift@25 compara la precisión del top con la proporción observada en toda la evaluación.
- Antes de ver los resultados se fijó el criterio para considerar la señal comercial. La regresión debe mejorar Average Precision al menos 0.01, encontrar al menos una venta adicional en el top 25 y mantener o reducir Brier frente al canal. La Average Precision resume toda la curva precisión–recobrado. [Referencia de Average Precision](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html)

## Resultados

El CSV aportó **1,811 registros**. El corte fue el **30 de octubre de 2026 a las 17:07**. Se retiraron seis filas anteriores por coincidencias de teléfono y se usaron **1,805** filas en total.

| Conjunto | Primer registro | Último registro | Solicitudes | Ventas observadas |
| --- | --- | --- | ---: | ---: |
| Entrenamiento | 28/09/2026 03:59 | 30/10/2026 16:50 | 1,442 | 81 |
| Evaluación | 30/10/2026 17:07 | 08/11/2026 22:16 | 363 | 21 |

| Referencia | ROC-AUC | Average Precision | Brier Score | Precision@25 | Lift@25 | Ventas en top 25 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Constante | 0.5000 | 0.0579 | 0.05451 | 4 % | 0.69× | 1 |
| Canal | 0.7306 | 0.1205 | 0.05204 | 24 % | 4.15× | 6 |
| Regresión logística | 0.7533 | 0.1692 | 0.05250 | 16 % | 2.77× | 4 |

La tasa observada en evaluación fue 5.79 %. La regresión ordenó mejor el conjunto en general según ROC-AUC y Average Precision. Para la capacidad de referencia recuperó dos ventas menos que el canal y tuvo un Brier ligeramente mayor. **La decisión fue mantener las reglas como único modo operativo.** La pestaña «Evaluación del modelo» informa ambas señales y muestra los mayores coeficientes absolutos. Canal TikTok y las horas de registro 00:00 y 19:00 estuvieron entre los factores con mayor peso en este ajuste. Los coeficientes describen asociaciones en el CSV.

## Limitaciones y comprobación

- Las etiquetas reflejan ventas observadas en una sola fotografía. Los casos abiertos pueden convertirse después y las altas recientes pudieron disponer de menos tiempo para madurar. Se desconocen la fecha de venta y la de cambio de resultado, por lo que el corte por fecha de alta no reconstruye qué etiquetas estaban disponibles entonces. Con 21 ventas en evaluación, el resultado para 25 cupos es sensible a unas pocas observaciones.
- Las métricas comparan señales de venta dentro del histórico. No permiten estimar el efecto de cambiar el orden de contacto sobre ventas o tiempos de espera. La aplicación muestra métricas y factores agregados, sin estimaciones individuales. La cola conserva su puntuación de prioridad y su propia fecha de simulación.
- Se ejecutó el experimento con Scikit-learn 1.9.1. Se comprobó la separación cronológica y la ausencia de teléfonos compartidos entre conjuntos. Con AppTest se verificaron la nueva pestaña, las métricas, los factores y las primeras posiciones de la cola original. Cambiar la fecha de la cola reutilizó el mismo informe en memoria, con una sola llamada de entrenamiento en la sesión de prueba.

Desde la carpeta del proyecto en PowerShell, actualiza las dependencias del entorno virtual y ejecuta el experimento:

```powershell
& .\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
& .\.venv\Scripts\python.exe -B .\modelo.py .\data\leads_ficticios.csv
& .\.venv\Scripts\python.exe -m streamlit run .\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Codex asistió en la implementación, la comprobación local y la documentación del experimento.

## Preparación del repositorio público

- Se añadieron `README.md` y `.gitignore`, y se conservaron la bitácora, la captura de demostración y el protocolo de usabilidad. Los dos CSV ficticios se copiaron a `data/` y pasan a ser la fuente predeterminada. La carga manual sigue disponible.
- La ruta de los CSV se resuelve a partir de `app.py`. Para el uso local el README indica cómo escuchar en loopback. La configuración compartida permite que un futuro alojamiento elija la dirección del servidor.
- Se revisaron las dependencias directas y se limitó la inclusión de CSV a los dos archivos ficticios. El punto de entrada previsto para Streamlit Community Cloud es `app.py`.
- Se verificó que las copias en `data/` son idénticas a los originales y que la app carga los datos al ejecutarse desde otro directorio. Los indicadores iniciales fueron 651, 116, 117 y 109.
- Se publicó el commit inicial `a0d0ede` en la rama `main` del repositorio público que ya existía vacío. Se verificaron los 14 archivos y el README renderizado en GitHub. La revisión de los archivos incluidos excluyó entornos locales, credenciales y CSV ajenos a la demostración. El despliegue queda pendiente. [Repositorio público](https://github.com/guillermocourtade/clivi-smart-queue)

## Versión definitiva local · 30 de noviembre de 2026

- Se incorporó el **50/50/0** con espera lineal, tope de 50 puntos de espera y umbral inicial de 24 h. El orden separa críticas, primeras atenciones y seguimientos, con alta exacta e ID como desempate. La conversión del canal deja de intervenir. Los scripts conservan explícitamente el baseline histórico de 50/40/10 para que sean reproducibles. El experimento de ML sigue leyendo la fotografía original. [Calibración de prioridad](CALIBRACION_PRIORIDAD.md) · [Calibración de pesos](CALIBRACION_PESOS.md)
- La evaluación heurística de la interfaz identificó que los controles generales competían con la tarea de atención. La pantalla inicial pide seleccionar asesor y muestra la siguiente acción, sus razones, los indicadores personales y las solicitudes posteriores. Supervisor concentra capacidad, carga, configuración, simulación manual, filtros, reparto y exportaciones. Análisis reúne gráficas, evidencia de calibración, calidad de datos y ML. Esta reorganización nace de una revisión de diseño, sin resultados de pruebas con participantes.
- Se eligió la siguiente fecha calendario a las 09:00 tras el último evento válido del CSV. Con el conjunto de ejemplo, el último primer contacto es del 9 de noviembre y la jornada automática abre el **10 de noviembre de 2026 a las 09:00**. El umbral de servicio y el horario operativo requieren validación de CLIVI.
- Las cinco gestiones se guardan por archivo de solicitudes en la sesión de Streamlit, con fecha operativa simulada y hora real UTC. La cola ignora las gestiones ya realizadas en esa jornada. Los seguimientos y las revisiones pueden aparecer en fechas posteriores. Las ventas y los casos sin interés se cierran en la simulación. Si el ID es ambiguo, el asesor no registra una gestión para ese caso. Los posibles duplicados requieren confirmación de revisión. La persistencia es temporal y cada navegador mantiene su propia sesión. El reparto sigue siendo una propuesta y la selección de asesor o vista no aplica permisos. [Estado de sesión de Streamlit](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state)
- Se comprobó la equivalencia lexicográfica en **45 combinaciones de escenario y umbral** y **180 planes**. Las críticas saturadas a 100 conservaron la antigüedad. Las altas iguales desempataron por ID y las 24 h exactas alcanzaron el tope sin declararse críticas.
- Se comprobaron los cinco resultados en la lógica y la ruta de «No contestó» en la interfaz. En la jornada automática, L00036 salió de la cola, L00016 quedó como siguiente y el total crítico disponible bajó de 117 a 116. Al día siguiente L00036 apareció en revisión. Se verificaron el filtro Meta, la propuesta 3/2 con cinco cupos, ambos CSV de salida, el cambio de archivo sin salir de la sesión y las cuatro pestañas de Análisis. El CSV original conservó sus bytes.
- `pip check` confirmó las dependencias y Chrome abrió la pantalla inicial de Asesor desde el servidor local de Streamlit. Se comprobó la preparación para Community Cloud con rutas relativas y estado en memoria. Ambos scripts de calibración reprodujeron sus resultados. La revisión queda pendiente de aprobación y de despliegue.
## Integración del experimento ampliado

La pestaña **Evaluación del modelo** consulta `data/evaluacion_ml.json`, una copia agregada de la ejecución aprobada. Compara ocho modelos y dos referencias a 10, 25, 50 y 100 cupos. La muestra incluye 363 solicitudes y 21 ventas registradas. A 25 cupos, el canal obtuvo 6 ventas y los mejores modelos 5. La incertidumbre y la falta de fechas de cierre limitan la interpretación y la cola conserva la regla operativa. La pestaña no entrena modelos y no requiere las bibliotecas del experimento. [Informe](EXPERIMENTO_ML.md) · [Script](experimento_modelos.py)

## Claridad de los indicadores de Asesor

La cartera personal y las críticas compartidas se muestran por separado. El contador de críticas exige que la solicitud siga sin asignar. Cada indicador describe su universo y la solicitud compartida aclara que la asignación solo dura en la sesión y no se sincroniza entre usuarios.

Con Asesor A se verificaron 95 pendientes, 117 críticas sin asignar y cero gestiones. Tras registrar un contacto compartido, la solicitud quedó a nombre de Asesor A y los indicadores mostraron 95, 116 y 1. La solicitud gestionada sale de los pendientes de la jornada.

## Tarjetas e historial editable de Asesor

- Cada tarjeta agrupa título, valor y descripción. Las críticas conservan el número rojo. «Contactos sin respuesta» explica que ya hubo un intento y que los casos se revisan aparte antes de volver a contactar.
- «Mis gestiones de hoy» muestra solicitud, resultado y hora de registro UTC. Editar sustituye el resultado y conserva la hora original. Deshacer elimina la gestión del historial y reconstruye la cola, los estados, las asignaciones y los indicadores a partir del CSV y los eventos restantes. Si existe una gestión posterior para esa solicitud, se corrige primero la posterior.
- Se evaluó el almacenamiento local del navegador. Para recuperar el historial tras recargar sería necesario sincronizar y validar los datos del navegador con Python mediante un componente. Se conserva Session State para esta versión. Las gestiones duran durante la sesión y se pierden al recargar o reiniciar. [Componentes de Streamlit](https://docs.streamlit.io/develop/concepts/custom-components/components-v2) · [Límite de Session State](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state)
- La prueba automatizada registró un contacto de Asesor A, lo corrigió a «No contestó» y lo deshizo. Los contadores pasaron de 95/117/0 a 95/116/1, se mantuvieron al editar y volvieron a 95/117/0 al deshacer. La corrección conservó un único evento y su hora. El CSV conservó sus bytes.

## Reparto automático y claridad de las vistas

- Al abrir la jornada se distribuyen las solicitudes sin asesor con ID único. Se respeta el orden operativo (críticas por antigüedad primero), se conservan los responsables existentes y se consideran la carga y los cupos individuales. Las asignaciones no se recalculan al gestionar. Una asignación puede quedar fuera del plan, que respeta tanto los cupos individuales restantes como el tope del equipo. Los filtros muestran un subconjunto del plan del equipo.
- Asesor muestra la cartera personal, las críticas dentro de esa cartera, el historial editable, el avance y los contactos sin respuesta por separado. Gestión del equipo es opcional y concentra capacidades, cobertura y cambios de responsable para los casos repartidos en la sesión. Análisis incorpora descripciones de las gráficas, las métricas de ML y sus limitaciones. Se conservó la puntuación 50/50/0 y se usaron los resultados precalculados del experimento.
- Con los CSV ficticios, la prueba de Streamlit verificó 117 asignaciones únicas y 663 pendientes entre cinco carteras. El plan incluyó 25 casos de los 117 críticos, con 92 fuera. Se probó cambiar un responsable, registrar un contacto, corregirlo a «No contestó» y deshacerlo. La cartera y los indicadores se restauraron al deshacer y el CSV original conservó sus bytes.
- Las asignaciones y las gestiones se guardan en Session State y se pierden al recargar o reiniciar la sesión. Cada navegador mantiene su propio reparto y sus gestiones. Esta revisión de interfaz y flujo no incluye resultados de pruebas con usuarios.
