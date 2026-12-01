# CLIVI Smart Queue · Calibración de la puntuación de 0 a 100

**30 de noviembre de 2026 · Propuesta para revisión**

**Nota de versión.** A conserva el baseline histórico 50/40/10 del experimento. La aplicación definitiva usa 50/50/0 con espera lineal y orden lexicográfico.

Este análisis continúa la [calibración de prioridad](CALIBRACION_PRIORIDAD.md). Examina qué puntuaciones y pesos pueden conservar una escala de 0 a 100 sin poner en riesgo la primera atención. Compara el algoritmo vigente **A** y el orden lexicográfico por primera atención y antigüedad **C**.

## 1. Aplicabilidad de los métodos

| Método | Qué aporta | Aplicación a CLIVI |
| --- | --- | --- |
| **AHP** | Las comparaciones recíprocas por pares producen un vector de preferencias. Su consistencia puede revisarse con el autovalor dominante y la razón de consistencia. | Útil para recoger juicios reales de Operaciones y Growth sobre cambios concretos, como evitar una hora adicional frente a favorecer un canal. Primero se fijan las obligaciones de servicio. Después se comparan cambios sobre las escalas internas acordadas. Construir la matriz a partir de 50/40/10 sería circular y una consistencia perfecta solo confirmaría esa construcción. No se recogieron juicios en este estudio. [Saaty, 1990](https://doi.org/10.1016/0377-2217(90)90057-I) |
| **Entropy Weight Method (EWM)** | Asigna más peso a criterios cuya distribución diferencia más a las alternativas. Tras min–max, con $p_{ij}=z_{ij}/\sum_i z_{ij}$, se calcula $e_j=-\sum_i p_{ij}\log p_{ij}/\log n$ y se normaliza $1-e_j$. | Sirve como diagnóstico de cuánto separa cada columna y de cómo cambia esto con la normalización o el stock. Una distribución informativa no mide la importancia de atender a tiempo. [Shannon, 1948](https://doi.org/10.1002/j.1538-7305.1948.tb01338.x) · [Estudio de normalización y EWM](https://pmc.ncbi.nlm.nih.gov/articles/PMC11120506/) |
| **CRITIC** | Combina contraste y redundancia mediante $I_j=\sigma_j\sum_k(1-r_{jk})$. Los pesos son proporcionales a $I_j$ tras normalizar los criterios. | Ayuda a detectar que estado y espera se solapan cuando toda primera atención tiene demora y los seguimientos carecen de ella. Un canal poco correlacionado con ambos puede recibir muchos puntos aun si se quiere limitar su influencia. Se calcula como diagnóstico. [Diakoulaki, Mavrotas y Papayannakis, 1995](https://dspace.lib.ntua.gr/xmlui/handle/123456789/11492?locale-attribute=en) |
| **Optimización multiobjetivo restringida** | Descarta combinaciones que incumplen condiciones de servicio y separa soluciones dominadas de soluciones eficientes. | Método recomendado para calibrar. Las restricciones fijan lo que el negocio no quiere intercambiar por oportunidad comercial. El frente permite deliberar sobre los intercambios restantes sin introducir una suma adicional de métricas. [Mavrotas, 2009](https://doi.org/10.1016/j.amc.2009.03.037) · [Keeney y Raiffa, escalas y preferencias](https://www.cambridge.org/core/books/decisions-with-multiple-objectives/DEF338459C327778C3F8C4C4A682032F) |

## 2. Diseño y protección temporal

- Se reutilizó el CSV original de **1,811 solicitudes** y la fotografía analítica del **28 de noviembre de 2026 a las 09:00**. En ese momento ya se disponía del CSV. El universo principal contiene 117 primeras atenciones y 546 seguimientos. Se mantienen las exclusiones de cerrados y la cola secundaria. Los posibles duplicados conservan la acción de revisión.
- Se mantuvieron seis cortes históricos semanales del 5 de octubre al 9 de noviembre a las 09:00. Sus tamaños fueron **80, 90, 102, 129, 145 y 155**. Cada conjunto se construyó a partir de altas registradas y primeros contactos fechados al corte. No se reconstruyen estados comerciales. La señal comercial es cero en estos seis cortes.
- Para estudiar baja presencia de críticas con canal activo, se formaron dos escenarios de estrés sobre el stock ya conocido. Se conservan las solicitudes y el orden de antigüedad y se multiplican sus esperas por una constante. Un escenario lleva el P95 a 24 h y el otro lleva la espera máxima a 12 h. Son cambios en la escala del atraso, sin simular decisiones pasadas ni ventas nuevas. Los seis cortes fechados agregan variación real de volumen.
- Se evaluaron $\binom{102}{2}=5{,}151$ ternas enteras no negativas que suman 100. Se cruzaron con cinco curvas de espera y dos escalas de estado, para **51,510 configuraciones**. Cada configuración se comparó a 10, 25, 50 y 100 cupos y con umbrales críticos de 4, 12, 24, 48 y 72 h. No se entrenaron modelos de venta. La app actual se reproduce exactamente como referencia A en la fotografía a 24 h.

## 3. Puntuaciones internas

La puntuación se expresa como $P_i=W_s s_i+W_w u_i+W_c c_i$, con tres criterios en $[0,1]$ y $W_s+W_w+W_c=100$. Se estudia su uso para ordenar **después** de aplicar el bloque obligatorio de críticas. En empates se usa alta e ID.

**Estado.** La escala vigente asigna $s=1$ a primera atención y $0.5$ a seguimiento. La escala binaria asigna $1$ y $0$. Las dos codifican preferencias distintas sobre un cambio de etapa. El CSV carece de un historial de seguimiento y no identifica el valor estadístico de esa transición. Se asignan cero puntos de espera a seguimientos porque no se conoce la espera desde su último intento. C separa primera atención y seguimiento directamente.

**Espera.** Sea $w$ el tiempo en minutos desde el alta y $H$ el umbral crítico también en minutos. El prefijo para estimar las escalas incluye altas que tenían al menos dos días el 5 de octubre a las 09:00, con primer contacto registrado antes o al corte. La muestra contiene **211** contactos. El prefijo se congela para todos los escenarios.

| Curva | Puntuación interna $u(w)$ | Propiedad operativa |
| --- | --- | --- |
| Tramos actuales | $5,10,20,30,40$ puntos divididos entre 40, en los límites vigentes de 15, 60, 240 y 1,440 min. | Las mesetas dan la misma puntuación a esperas distintas. Los cambios al cruzar un límite son bruscos. |
| Lineal con SLO | $\min(w/H,1)$. | Cada minuto vale lo mismo dentro del objetivo. Es la más fácil de interpretar y de limitar matemáticamente. |
| Percentil empírico | $\#\{d_j\le w\}/n$ en el prefijo congelado. | Comunica cuántas esperas observadas ya se han superado. Se escalona con el tamaño y composición de la muestra. |
| Lineal anclada al P90 | $\min(w/P90,1)$, con el P90 obtenido del prefijo. | Tiene una referencia empírica, pero puede saturarse antes del umbral de servicio. |
| Logarítmica con P50 | $\log(1+\min(w,H)/P50)/\log(1+H/P50)$. | Es continua y da más valor marginal a los primeros minutos. Al acercarse al plazo disminuye la protección contra el canal para un peso fijo. |

Las distribuciones muestran cuánto se esperó, condicionadas a observar un contacto. La asociación entre menor demora y venta observada descrita en el informe anterior no identifica los puntos de cada tramo ni un efecto causal. Para elegir una curva, la ventaja de la lineal con SLO es su propiedad de servicio, aunque los percentiles sigan siendo útiles como indicadores. [Análisis de primera respuesta](CALIBRACION_PRIORIDAD.md#3-resultados-estadísticos)

**Canal.** La cuadrícula usa la tasa de venta registrada en la fotografía dividida por la mayor tasa observada. El script publica el denominador, Wilson y una sensibilidad de la puntuación interna con $(v+0.5)/(n+1)$ reescalada sobre el máximo de esa alternativa. El suavizado atenúa los valores extremos con pocas observaciones. Las dos escalas describen ventas registradas y se calculan para la fotografía recibida. En los cortes históricos se usa cero por falta de fechas de venta. Antes de activar una señal comercial operativa, se necesitan etiquetas fechadas y una ventana de maduración común. [Brown, Cai y DasGupta](https://doi.org/10.1214/ss/1009213286)

## 4. Restricciones y métricas

1. **Críticas por antigüedad.** Si la solicitud nunca ha sido contactada y $w>H$, entra en el bloque crítico. Dentro de él se ordena por alta e ID. Ninguna puntuación puede cambiar ese orden. Los casos de revisión consumen un cupo y preservan la indicación de revisar antes de contactar.
2. **Primera atención antes que seguimiento.** Como el peor diferencial entre señales comerciales es de uno, basta exigir $(1-s_{seg})W_s + W_w u(0)>W_c$. Es una garantía para todas las puntuaciones plausibles. Se usa desigualdad estricta para evitar que un seguimiento antiguo gane el desempate.
3. **Límite de adelantamiento por canal.** Para una tolerancia operativa $\delta$, se calcula $m_\delta=\min_{0\le w\le H-\delta}[u(w+\delta)-u(w)]$. Se exige $W_c\le W_w m_\delta$ para impedir que la venta observada desplace a una primera atención con más de $\delta$ minutos adicionales. En igualdad gana la más antigua. La curva lineal da $m_\delta=\delta/H$. Una meseta que cubre toda la diferencia da cero. Se analizan 0, 30 y 60 min como escenarios de política. Para $\delta=0$ se exige $W_c=0$ dentro de la suma y se puede usar un criterio comercial separado solo en empates exactos si la evidencia lo permite.

La restricción de adelantamiento mantiene orden por antigüedad una vez superado el umbral. Limitar adelantamientos tampoco hace suficiente la capacidad del equipo. Con seguimiento postergado de forma sostenida se requiere un plazo de seguimiento, medición de carga y escalamiento o capacidad explícita sin reducir el bloque crítico.

Se calcula cobertura crítica, críticas fuera, cobertura de primeras atenciones, espera mediana y acumulada, coincidencia top K, Jaccard y Spearman respecto de C y A. La unidad de cobertura es la **solicitud**. El teléfono no valida la identidad de todas las personas. Las horas acumuladas describen la antigüedad seleccionada.

El frente Pareto se calcula sobre combinaciones que satisfacen las restricciones para **todos** los umbrales estudiados. Maximiza el peor porcentaje de espera seleccionada respecto de FIFO y el peor porcentaje de señal comercial respecto del máximo del plan factible. Ese máximo fija el prefijo crítico y llena primero los cupos de primera atención. El tercer objetivo minimiza la mayor caída de cobertura por canal frente a FIFO. El peor caso se toma sobre escenarios y capacidades, sin promediar con pesos añadidos. Los cortes con señal comercial cero quedan fuera del cociente comercial. La cobertura crítica es invariante a los pesos por construcción. La estabilidad se informa como diagnóstico y no como condición de optimización.

## 5. Resultados

### Las escalas cambian lo que significan los pesos

El prefijo dio **P50 = 339 min** y **P90 = 918 min**. A 24 h, la mínima diferencia del criterio de espera frente a una hora adicional fue **0.041667** para la lineal con SLO y **0.020695** para la logarítmica. Fue **0** para tramos, percentil y lineal con P90. A 72 h, la mínima diferencia fue **0.013889** para la lineal con SLO y **0.004946** para la logarítmica. La forma de la curva cambia cuánta oportunidad comercial admite la misma garantía de atención.

El canal tiene además incertidumbre. El suavizado ilustrativo cambió el valor normalizado de TikTok de **0.0393 a 0.0452**, y el de Orgánico de **0.5252 a 0.5613**. Sus tasas originales fueron 3/489 y 5/61, respectivamente. No se observa un cambio de orden entre canales con esta escala alternativa. Los valores son diagnósticos, y el frente usa la escala vigente para que la comparación con A sea directa.

| Diagnóstico de pesos, estado / espera / canal | Fotografía | Escenario con seis críticas a 24 h |
| --- | --- | --- |
| EWM | 44.69 / 44.69 / 10.63 | 44.18 / 45.31 / 10.51 |
| CRITIC | 27.99 / 27.99 / 44.02 | 30.88 / 22.45 / 46.67 |

Se calcularon EWM y CRITIC sobre las columnas de estado vigente, espera lineal a 24 h y canal, con min–max por columna como diagnóstico transversal. En la fotografía original, estado y espera normalizada tienen correlación perfecta porque las primeras atenciones saturan la espera y los seguimientos puntúan cero por espera. CRITIC recompensa la diferenciación del canal respecto de ambas columnas. Las cifras muestran por qué la estructura estadística de estas columnas no basta para identificar el valor de servicio.

### Capacidad, pocas críticas y desplazamiento

| Escenario | Críticas a 4 / 12 / 24 / 48 / 72 h | Críticas fuera con umbral 24 h y cupos 10 / 25 / 50 / 100 |
| --- | --- | --- |
| Fotografía | 117 / 117 / 117 / 117 / 117 | 107 / 92 / 67 / 17 |
| Pocas críticas, P95 a 24 h | 117 / 91 / 6 / 0 / 0 | 0 / 0 / 0 / 0 |
| Atraso bajo, máximo a 12 h | 116 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |

En la fotografía a 24 h, la cobertura crítica fue **8.55 %, 21.37 %, 42.74 % y 85.47 %** en esas cuatro capacidades. Con seis críticas, los cuatro planes cubren las seis. Con cero críticas, la cobertura crítica queda sin denominador. En los tres escenarios, A y C cubrieron 10, 25, 50 y 100 primeras atenciones de 117. El número atendido es igual, pero cambia quién queda fuera.

| Escenario a 24 h | Cupos | Coincidencias A con C | Horas seleccionadas A | Horas seleccionadas C |
| --- | ---: | ---: | ---: | ---: |
| Fotografía | 25 | 25 | 34,623.08 | 34,623.08 |
| Pocas críticas | 10 | 6 | 219.80 | 241.26 |
| Pocas críticas | 25 | 7 | 422.82 | 580.70 |
| Pocas críticas | 50 | 34 | 938.21 | 1,059.10 |
| Pocas críticas | 100 | 86 | 1,703.58 | 1,766.60 |
| Atraso bajo | 10 | 1 | 78.32 | 117.67 |
| Atraso bajo | 25 | 6 | 203.45 | 283.23 |
| Atraso bajo | 50 | 35 | 459.17 | 516.57 |
| Atraso bajo | 100 | 87 | 834.51 | 861.65 |

Con pocas críticas y 25 cupos, la mediana de la espera seleccionada fue **16.96 h con A** y **23.31 h con C**. A incluyó **1 de 37** primeras atenciones de TikTok frente a **8 de 37** de C y **12 de 12** de Google frente a **1 de 12**. La coincidencia 7/25 equivale a un Jaccard de **0.1628** y el Spearman del ranking completo fue **0.6631**. Con atraso bajo y 10 cupos, A eligió diez de Google y dejó fuera a TikTok. Estos cortes de estrés muestran cómo el canal puede cambiar la composición incluso cuando todas las críticas se cubren. No se observaron ventas adicionales por seleccionar una lista distinta.

En los seis cortes históricos, los 5,151 pesos de cada familia reprodujeron FIFO para las cuatro capacidades y todos los umbrales. Todas las filas eran primeras atenciones y la señal comercial era neutral. Una puntuación de espera monótona y el desempate por alta garantizan ese resultado, incluso si el peso de espera es cero. Esta equivalencia no valida un peso comercial en un entorno real.

### Región de pesos admisibles

| Familia | Factibles en todos los umbrales, tolerancia 0 min | 30 min | 60 min | Con canal positivo a 60 min |
| --- | ---: | ---: | ---: | ---: |
| Tramos, por cada escala de estado | 101 | 101 | 101 | 0 |
| Percentil, por cada escala | 100 | 100 | 100 | 0 |
| Lineal P90, por cada escala | 100 | 100 | 100 | 0 |
| Log P50, por cada escala | 100 | 100 | 100 | 0 |
| Lineal SLO, estado vigente | 100 | 100 | 125 | 25 |
| Lineal SLO, estado binario | 100 | 100 | 126 | 26 |
| **Total entre las diez familias** | **1,002** | **1,002** | **1,053** | **51** |

Para la lineal con SLO, estado vigente y tolerancia de 60 min, la región probada exige $W_s/2>W_c$ y $W_w\ge H_h W_c$, con $H_h$ en horas. Por tanto:

- **Si solo se valida 24 h**, son factibles **238** ternas con estado vigente y **244** con estado binario. El máximo comercial es **3 puntos** en ambas escalas.
- **Si se exige la garantía de 4 a 72 h**, el peor caso es 72 h. Con estado vigente, el canal puede valer **1 punto** si $W_s$ está entre **3 y 27** y $W_w=99-W_s$. Con estado binario se amplía el límite inferior de estado a **2**. Los límites se aplican conjuntamente, no como rangos independientes.
- **Si no se admite adelantamiento**, con la lineal con SLO cualquier entero $W_s$ entre **1 y 100**, junto con $W_w=100-W_s$ y $W_c=0$, reproduce el orden de C. Para que la pantalla muestre aportes de estado y espera, se puede acordar un valor de estado entre **1 y 99**. La cuadrícula no identifica un valor preferido dentro de ese intervalo.

El 50/40/10 vigente queda fuera de la región. Con los tramos, el canal puede decidir dentro de toda una meseta. Con la lineal a 24 h y el mismo 50/40/10, el máximo diferencial de canal equivale a **6 horas** de espera, por encima de los límites de 30 o 60 minutos aquí analizados.

### Frente de Pareto y equivalencias

El frente robusto de las tres tolerancias se redujo a **un punto**, alcanzado por **1,002 configuraciones** entre las diez familias. Son **101 ternas distintas** con canal en cero. Todas reprodujeron el **ranking completo de C** en todos los escenarios y capacidades probados. Sus tres objetivos fueron **100 %** de espera seleccionada de FIFO en el peor caso, **31.60 %** de la máxima señal comercial factible en el peor caso y **0 pp** de caída de cobertura por canal. Las 51 configuraciones con un punto comercial admisibles bajo la tolerancia de 60 min mantuvieron el mismo mínimo comercial de 31.60 %. Algunas perdieron hasta **0.42 %** de espera relativa o hasta **8.11 pp** de cobertura de un canal en el peor caso. Ninguna quedó en el frente robusto.

El mínimo comercial de 31.60 % es un cociente de índices entre dos planes. No representa una probabilidad ni una fracción de ventas. Para distinguir intercambios locales de la decisión robusta, se recalculó Pareto para **24 h, 25 cupos y tolerancia de 60 min** en los dos escenarios de menor atraso, aplicando las restricciones para 24 h. Son **1,381** configuraciones admisibles entre las diez familias. Los objetivos son los mismos, medidos en esa única combinación de escenario, capacidad y umbral.

| Escenario | Espera seleccionada respecto de FIFO | Señal comercial respecto del máximo factible | Caída máxima de cobertura por canal | Configuraciones equivalentes |
| --- | ---: | ---: | ---: | ---: |
| Seis críticas | 100.00 % | 36.60 % | 0.00 pp | 1,381 |
| Atraso bajo, mismo plan que FIFO | 100.00 % | 35.13 % | 0.00 pp | 1,186 |
| Atraso bajo, intercambio 1 | 99.83 % | 39.64 % | 2.70 pp | 52 |
| Atraso bajo, intercambio 2 | 99.72 % | 42.18 % | 2.70 pp | 143 |

Con seis críticas, las 1,381 configuraciones elegían el mismo top 25 y 1,002 reproducían todo el orden. En atraso bajo sí aparecen tres puntos eficientes. Una señal comercial mayor desplaza alguna cobertura por canal y reduce la antigüedad agregada elegida. El estudio conserva los tres puntos y no fija cuánto vale ese intercambio. El frente robusto responde a otra pregunta, si el cambio mejora el peor desempeño en toda la prueba. La equivalencia de métricas en un frente local no implica que coincida todo el ranking.

## 6. Propuesta para conservar los 100 puntos

**Conservar la escala con espera lineal respecto del objetivo de servicio, canal en cero y un bloque crítico externo a la suma.** Con pesos enteros positivos de estado y espera, la diferencia de estado asegura primera atención antes de seguimiento, y el valor lineal y el desempate conservan la antigüedad. El resultado es equivalente a C bajo las condiciones probadas y por construcción en el bloque de primera atención. La interfaz podría mostrar el estado y el avance hacia el umbral como aportes separados a los puntos. La etiqueta de crítica y la antigüedad seguirían explicando el orden obligatorio, incluso si varios casos llegan a la misma puntuación.

La escala binaria es defendible si el único propósito del estado es separar primera atención y seguimiento. La escala vigente preserva los puntos de seguimiento si los asesores los encuentran útiles. En ambos casos, fijar una distribución concreta de puntos entre estado y espera requiere una preferencia de presentación o un caso operativo que las diferencie. Un taller de *swing weighting* o AHP con ejemplos reales puede acordar esa preferencia después de fijar las restricciones. El frente no identifica un ganador entre las configuraciones equivalentes.

| Procedencia | Parámetros y alcance |
| --- | --- |
| **Medidos o estimados** | P50 y P90 del prefijo, CDF empírica, tasas e incertidumbre por canal, cobertura, antigüedad y sensibilidad observadas en la prueba. Los datos ficticios permiten comparar reglas, no estimar efectos operativos. |
| **Restricciones de servicio** | Críticas por antigüedad, primera atención antes que seguimiento, revisión de duplicados, prioridad ajena al objetivo de salud, la edad y el monto de venta. Las garantías de las desigualdades dependen de esta definición de elegibilidad y del desempate. |
| **Preferencias por validar** | El SLO de 24 h y su meta de cumplimiento, el reloj hábil o calendario, el valor interno del seguimiento, la tolerancia de adelantamiento y si vale la pena diferenciar el canal en empates. Los 30 y 60 min son escenarios evaluados. |

La recomendación deja la señal comercial fuera de la suma inicial. Si CLIVI acepta un intercambio, el intervalo de hasta tres puntos a 24 h o de un punto para todos los umbrales define un límite de seguridad, no evidencia de beneficio. Una validación futura requeriría fechas de venta, horizonte común, observación de intentos de atención y capacidad, y seguimiento de rezagos por canal. El plazo y la capacidad siguen siendo las decisiones principales para reducir atrasos. La fotografía y sus versiones reescaladas no establecen frecuencias de operación ni impacto sobre las ventas.

## 7. Reproducción

Desde la raíz del proyecto:

```powershell
& .\.venv\Scripts\python.exe -B .\optimizacion_pesos.py
# Opcional: una fila por combinación, curva y escala de estado.
& .\.venv\Scripts\python.exe -B .\optimizacion_pesos.py --detalle (Join-Path $env:TEMP 'clivi-pesos.csv')
```

El [script](optimizacion_pesos.py) emite JSON agregado. El CSV opcional registra las **51,510 configuraciones**, su factibilidad y sus métricas mínimas o máximas sobre los tres escenarios con stock de la fotografía. Los seis cortes históricos se reportan por separado. Se verificaron la cardinalidad, las sumas de pesos, el ranking exacto de A a 24 h, el intervalo comercial y las equivalencias del frente. Ninguna salida contiene teléfonos o identificadores de solicitudes.
