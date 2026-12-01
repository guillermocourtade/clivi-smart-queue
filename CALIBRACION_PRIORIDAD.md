# CLIVI Smart Queue · Calibración de la prioridad

**Nota de versión.** A conserva el baseline histórico 50/40/10 del experimento. La aplicación definitiva usa 50/50/0 con espera lineal y orden lexicográfico.

**Recomendación para revisión.** Adoptar una cola lexicográfica por primera atención y antigüedad, con un objetivo de servicio medible. Conservar el orden por antigüedad para todo el bloque sin primer contacto. Usar la señal comercial, si se valida, únicamente para desempatar solicitudes de la misma clase y con la misma antigüedad registrada.

En la fotografía estudiada, las cinco alternativas seleccionan exactamente las mismas solicitudes a 10, 25, 50 y 100 cupos con el umbral de 24 horas. A 25 cupos quedan **92 de 117 críticas** fuera del plan. El margen de mejora inmediato está en la capacidad y el tratamiento del atraso. La ventaja de la propuesta es que protege la antigüedad incluso fuera del bloque crítico, donde una suma de puntos puede permitir que un canal desplace a otro.

## 1. Investigación

| Metodología | Aplicación a CLIVI | Fuente primaria o técnica |
| --- | --- | --- |
| Lead scoring predictivo | Separar la propensión observada de la obligación de dar atención. Un modelo de ventas puede aportar una señal comercial secundaria. El caso publicado estudia un contexto B2B y su utilidad depende del objetivo y los datos de cada operación. | [Caso de lead scoring predictivo en una empresa B2B, 2025](https://pubmed.ncbi.nlm.nih.gov/40124096/) |
| Speed-to-lead | Medir el retraso desde el alta y explorar tramos tempranos. El estudio original mide calificación del lead, un resultado distinto de venta o acceso a atención. Su contexto y diseño no justifican importar un plazo ni atribuir causalidad en CLIVI. | [Oldroyd, McElheran y Elkington, 2011](https://hbr.org/2011/03/the-short-life-of-online-sales-leads) |
| Colas y aging | Incrementar la prioridad conforme transcurre la espera. Vigilar la cola superior de la distribución y la demanda frente a la capacidad. Las propiedades de los modelos estacionarios requieren hipótesis de llegadas y servicio que este CSV no permite verificar. | [Finkelstein, prioridades dependientes del tiempo, 1967](https://pubsonline.informs.org/doi/10.1287/opre.15.1.104) · [Distribuciones de espera con prioridad acumulativa](https://link.springer.com/article/10.1007/s11134-013-9382-6) |
| SLI, SLO y SLA | Separar la métrica de cumplimiento, el objetivo interno y un eventual compromiso con consecuencias. Definir qué evento cierra el reloj y qué porcentaje debe cumplirlo antes de usar la palabra SLA como compromiso. | [Google SRE, Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) |
| MCDA, calibración y sensibilidad | Comparar cuánto vale recorrer el rango de cada criterio mediante *swing weighting* con los responsables de operación. Estimar escalas con datos, imponer restricciones de servicio y explorar pesos plausibles. La frecuencia de venta no establece preferencias de atención. | [Manual de análisis multicriterio del Gobierno del Reino Unido](https://www.gov.uk/government/publications/multi-criteria-analysis-manual-for-making-government-policy) · [Lahdelma et al., análisis del espacio de pesos, 1998](https://doi.org/10.1016/S0377-2217(97)00163-X) |
| Priorización multiobjetivo | Proteger la atención temprana mediante restricciones explícitas y evaluar el valor comercial dentro del conjunto factible. El método evita expresar obligaciones de servicio como un peso que se pueda compensar. | [Mavrotas, método de restricción ε, 2009](https://doi.org/10.1016/j.amc.2009.03.037) |
| Evaluación causal | Fijar elegibilidad, instante inicial, política, resultado y ventana antes de comparar estrategias. Una evaluación experimental por equipos o turnos reduciría el sesgo por confusión y permitiría tratar la interferencia cuando varias solicitudes compiten por la misma capacidad. | [Hernán y Robins, emulación de un ensayo objetivo, 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4832051/) |

## 2. Datos y método

El análisis reutiliza la preparación de los dos CSV originales. Hay **1,811 solicitudes y 102 ventas observadas**. Se observaron **43.1 altas por día calendario** en 42 días. El gasto tiene 126 filas para 42 días y tres canales (Google, Meta y TikTok). Se revisó su cobertura y se excluyó del cálculo de prioridades. Falta gasto comparable para Orgánico y Referido y falta un diseño que permita atribuir a una intervención el resultado comercial.

Se separaron dos ejercicios:

- **Fotografía ya recibida.** Se fija el reloj en el **28 de noviembre de 2026 a las 09:00**, después de disponer del CSV y de todos los eventos fechados que contiene. Se usan los estados y ventas conocidos en esa fotografía y se aplica el algoritmo actual como referencia exacta. Las horas acumuladas hasta esta fecha se leen como antigüedad en una demostración estática. Esta fecha no afirma que los estados hayan sido actualizados después de la extracción.
- **Seis cortes fechados a las 09:00**, cada lunes del 5 de octubre al 9 de noviembre. Se cuentan las altas registradas hasta el corte y se restan las que ya tenían un primer contacto válido y fechado. El ranking solo usa antigüedad y datos de registro. La señal comercial es cero y no se consultan los estados finales ni las ventas para construir la cola. Pueden aparecer casos contactados después del corte. Los cortes son observaciones repetidas del atraso, sin simular qué habría ocurrido al ejecutar el plan del lunes anterior.

El **primer contacto registrado** sirve como aproximación al primer intento de atención. El CSV no distingue intento de respuesta efectiva. Para analizar venta por demora se usan las **1,694 filas con demora válida y conocida**. Las 117 restantes quedan fuera de ese análisis, aunque cuentan en la conversión por canal y en los indicadores de servicio cuando tuvieron tiempo suficiente para cumplir el umbral. Se mide por solicitud. El teléfono se utiliza solo para estimar incertidumbre agrupada y conservar marcas de revisión, y no valida la identidad de una persona.

## 3. Resultados estadísticos

### Espera hasta el primer contacto y venta observada

| Demora | Solicitudes | Ventas observadas | Tasa | IC 95 % de Wilson |
| --- | ---: | ---: | ---: | ---: |
| Menos de 15 min | 286 | 39 | 13.64 % | 10.14–18.10 % |
| 15 a menos de 60 min | 264 | 21 | 7.95 % | 5.26–11.85 % |
| 1 a menos de 4 h | 248 | 11 | 4.44 % | 2.49–7.77 % |
| 4 a 24 h, inclusive | 795 | 26 | 3.27 % | 2.24–4.75 % |
| Más de 24 h | 101 | 5 | 4.95 % | 2.13–11.07 % |

Antes de 60 minutos se observaron **60 ventas de 550 (10.91 %)**. Desde 60 minutos fueron **42 de 1,144 (3.67 %)**. La diferencia de **7.24 puntos porcentuales** tuvo un intervalo de **4.58 a 10.20 pp**, con 2,000 remuestreos de 1,631 grupos de teléfono y semilla fija. Los Wilson por fila son descriptivos y tratan las observaciones como independientes. El remuestreo agrupa solicitudes con el mismo teléfono para el contraste y no elimina confusión ni dependencia por campaña o jornada. [Brown, Cai y DasGupta, evaluación de intervalos binomiales](https://projecteuclid.org/journals/annals-of-statistics/volume-30/issue-1/Confidence-Intervals-for-a-binomial-proportion-and-asymptotic-expansions/10.1214/aos/1015362189.pdf)

| Canal | Todas las solicitudes | Ventas | Tasa (IC 95 %) | Antes de 60 min | Desde 60 min |
| --- | ---: | ---: | --- | --- | --- |
| Google | 173 | 27 | 15.61 % (10.95–21.75 %) | 17/55 (30.91 %) | 10/106 (9.43 %) |
| Referido | 109 | 15 | 13.76 % (8.52–21.47 %) | 9/36 (25.00 %) | 6/65 (9.23 %) |
| Orgánico | 61 | 5 | 8.20 % (3.55–17.79 %) | 3/21 (14.29 %) | 2/37 (5.41 %) |
| Meta | 979 | 52 | 5.31 % (4.07–6.90 %) | 28/293 (9.56 %) | 24/629 (3.82 %) |
| TikTok | 489 | 3 | 0.61 % (0.21–1.79 %) | 3/145 (2.07 %) | 0/307 (0.00 %) |

La asociación mantiene el signo dentro de los cinco canales, con tamaños y precisión muy distintos. Por ejemplo, 0/307 en TikTok es compatible con hasta 1.24 % según Wilson al 95 %. El personal pudo responder antes a solicitudes con mayor intención aparente. También pueden influir el anuncio, el turno, la carga del equipo, el día de registro, la disponibilidad del solicitante y el tiempo disponible para observar una venta. El análisis condiciona en haber recibido un contacto y la venta carece de fecha. Los estados reflejan etapas del proceso y no se usa su conversión para inferir urgencia.

### ¿Qué respalda los umbrales?

La espera observada entre casos contactados tuvo una mediana de **6.86 h**, P75 de **14.10 h**, P90 de **17.47 h** y P95 de **25.05 h**. Un análisis alternativo con cortes de 35, 411.5 y 845.75 min dio tasas de **11.14 % (51/458)**, **5.91 % (23/389)**, **3.31 % (14/423)** y **3.30 % (14/424)**. Los empates en los cortes explican los tamaños desiguales. Los percentiles dan contexto de carga. Como metas de servicio podrían normalizar demoras largas o cambiar cuando cambia la operación.

La asociación es más marcada en demoras tempranas. Los datos no identifican saltos en 15, 60, 240 o 1,440 minutos ni justifican los saltos de puntos. Después de 24 h hay solo cinco ventas en el grupo y mucha incertidumbre. Para ordenar, la **antigüedad continua** evita empates artificiales. Para monitorear, un **objetivo de tiempo fijo** resulta más claro que un percentil móvil.

| Umbral candidato | Primer contacto a tiempo | Cumplimiento histórico (IC 95 %) | Sin contacto dentro del umbral |
| --- | ---: | --- | ---: |
| 4 h | 798/1,811 | 44.06 % (41.79–46.36 %) | 1,013 |
| 12 h | 1,017/1,811 | 56.16 % (53.86–58.43 %) | 794 |
| 24 h | 1,593/1,811 | 87.96 % (86.38–89.38 %) | 218 |
| 48 h | 1,694/1,811 | 93.54 % (92.31–94.58 %) | 117 |
| 72 h | 1,694/1,811 | 93.54 % (92.31–94.58 %) | 117 |

Al cumplirse exactamente el plazo se considera contacto a tiempo. Los 218 a 24 h incluyen 101 contactos tardíos y 117 solicitudes sin contacto registrado. Extender el umbral aumenta el cumplimiento medido porque cambia la definición. Un plan más rápido requiere capacidad y validación prospectiva.

## 4. Políticas comparadas

Sea $w$ la espera en minutos de una solicitud sin primer contacto y $H$ el umbral crítico en horas. En la fotografía, $c$ es la tasa de venta observada del canal dividida por la tasa máxima, tal como en el algoritmo actual. En los cortes históricos $c=0$. El indicador crítico se activa si $w>60H$. Todas las alternativas comparan el mismo universo, mantienen los críticos primero por mayor espera y preservan la exclusión de cerrados y la cola secundaria en la fotografía. Las marcas de posibles duplicados conservan la acción de revisión y cada fila ocupa un cupo.

| Política | Regla | Evaluación metodológica |
| --- | --- | --- |
| **A · 50/40/10** | Dentro de los no críticos, suma estado, espera escalonada y canal. La espera tiene máximos de 5, 10, 20, 30 o 40 puntos en los cinco tramos. Después desempata por alta e ID. | Es la referencia exacta de la app en la fotografía. Fácil de ajustar. Dentro de un tramo el canal puede reordenar solicitudes con edades muy distintas. |
| **B · Pesos calibrados con restricción** | Entre primeras atenciones no críticas usa $s+(50-b)u+bc$, con $u=\min(w/(60H),1)$, $s$ igual a los puntos de estado vigentes y $b$ en enteros. Los seguimientos quedan detrás de la primera atención. | La escala se puede reproducir con datos de espera. La asignación de valor y el tope comercial requieren acuerdo operativo. |
| **C · Orden lexicográfico** | Críticas, primeras atenciones no críticas y seguimientos. En cada bloque, alta de más antigua a más reciente. Luego, señal comercial para igualdad de fecha y finalmente ID. | Es auditable sin consultar pesos. Garantiza que una alta más joven del mismo bloque no desplace a otra por su canal. En seguimiento el alta se usa como referencia administrativa hasta disponer de un plazo propio. |
| **D · SLO y prioridad continua** | Mismos bloques que C. En primeras atenciones no críticas, prioridad $w/(60H)+(0.5/H)c$. En seguimientos sin reloj conocido, canal y después alta. | Un canal solo puede compensar hasta 30 min de diferencia dentro del bloque no crítico. Cerca de un plazo de servicio esta tolerancia aún exige validación. |
| **E · Multiobjetivo con restricciones** | Para cada capacidad $K$, fija los críticos del plan y al menos el primer 80 % del bloque de primeras atenciones que habría seleccionado C. Completa las posiciones flexibles maximizando la suma de $c$ entre primeras atenciones con espera no más de 60 min inferior a la de la última primera atención elegida por C. Prioriza antigüedad si hay empate. | Hace explícita la concesión comercial. Depende de la capacidad y de tolerancias adicionales que requieren validación. Es más difícil de explicar y probar que C. |

**Calibración B.** Se exige que una diferencia de espera de al menos $\Delta$ entre dos primeras atenciones por debajo del umbral gane frente a cualquier diferencia de canal. Como $0\le c\le1$, basta imponer $(50-b)\Delta/(60H)>b$. Se elige el mayor entero $b\le10$ que sea estrictamente menor que $50\Delta/(60H+\Delta)$. Para medir $\Delta$ se toma el P75 de las esperas observadas hasta el primer corte, entre altas que ya tenían al menos dos días al corte. Son **211 contactos** y **793 min**. Con $H=24$ se obtiene **50/40/10**, pero aplicado a una espera continua. El P75 describe una escala y está condicionado a observar el contacto. Los dos días, el P75, el presupuesto inicial de estado y el tope comercial son elecciones explícitas del experimento. La coincidencia con los pesos actuales no demuestra que sean óptimos.

**Modelo existente.** En la evaluación previa, el ranking por canal recuperó **6/25 ventas observadas** y la regresión **4/25**, aunque la regresión tuvo mayor Average Precision (**0.1692 frente a 0.1205**). El resultado respalda mantener aquella señal como experimento y no puntuar con ella la atención. Las comparaciones de este informe no entrenan modelos ni miden ventas potenciales. Véase el [experimento de la Fase 6](BITACORA.md).

## 5. Sensibilidad y capacidad

### Fotografía con umbral de 24 h

La cola principal contiene **663** solicitudes, de las que **117** están sin contactar y **546** en seguimiento. Hay **682** en la secundaria y **41** posibles duplicados en la principal. Las 117 primeras atenciones también están sin asesor y superan las 24 h. Su espera mediana es **972.53 h** y su P90 **1,395.77 h**, medidas al reloj fijo de análisis. La distribución por canal es Meta 57, TikTok 37, Google 12, Referido 8 y Orgánico 3.

| Cupos | Críticas en plan / 117 | Cobertura crítica y de primeras atenciones | Críticas fuera | Mediana seleccionada (h) | Suma de esperas seleccionadas (h) | Posibles duplicados del plan |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 10 | 8.55 % | 107 | 1,438.59 | 14,384.37 | 0 |
| 25 | 25 | 21.37 % | 92 | 1,389.82 | 34,623.08 | 1 |
| 50 | 50 | 42.74 % | 67 | 1,279.12 | 63,146.82 | 4 |
| 100 | 100 | 85.47 % | 17 | 1,027.22 | 105,329.78 | 7 |

Las cinco políticas y todos los pesos probados en A eligieron los mismos top K a umbrales de **4, 12, 24, 48 y 72 h**. En el ranking completo, respecto de A 50/40/10, a 24 h el Spearman fue **1.0000** para B y D y **0.6666** para C y E. La diferencia está en el orden de los seguimientos después del top protegido. La coincidencia top K es la intersección de conjuntos al corte y Jaccard divide esa intersección entre la unión. Spearman compara la posición de todas las filas, incluidas las que hoy no entran en el plan. La suma de esperas mide cuánto atraso representa la selección y no son horas ahorradas.

### Cortes históricos por eventos, con señal comercial neutral

Los seis cortes tuvieron **80, 90, 102, 129, 145 y 155** solicitudes sin primer contacto registrado. Las críticas a 24 h fueron **38, 49, 75, 87, 111 y 131**. Con 25 cupos quedaron respectivamente **13, 24, 50, 62, 86 y 106** críticas fuera. Las cinco políticas y las combinaciones de pesos ensayadas coincidieron en todo el ranking en esos cortes porque solo hay primeras atenciones y el canal es neutral. El **9 de noviembre a las 09:00** hay 155 en este universo fechado, diferente del universo de la app que filtra usando la fotografía de estados. Al variar el umbral a **4, 12, 24, 48 y 72 h**, los casos marcados como críticos fueron **155, 151, 131, 113 y 110**, y quedaron **130, 126, 106, 88 y 85** por fuera de 25 cupos, respectivamente. Se eligieron las mismas 25 solicitudes. El script mantiene la referencia fija de 24 h al comparar coberturas.

### Prueba de estrés sin bloque crítico

Se fijó un umbral artificial por encima de la máxima espera de la foto para observar el efecto del canal fuera de la protección. Se mantuvo 24 h como referencia de servicio. Es una prueba de reglas sobre el mismo stock, no un umbral candidato ni una predicción de resultados.

| Variante de A, cupo 25 | Spearman frente a A vigente | Coincidencia top 25 | Horas acumuladas de espera seleccionada |
| --- | ---: | ---: | ---: |
| 50/40/10, umbral normal | 1.0000 | 25/25 | 34,623.08 |
| 50/40/10, estrés | 0.9961 | 5/25 | 23,886.92 |
| 50/50/0, estrés | 0.6666 | 25/25 | 34,623.08 |
| 60/35/5, estrés | 0.9961 | 5/25 | 23,886.92 |
| 40/40/20, estrés | 0.9961 | 5/25 | 23,886.92 |
| 30/20/50, estrés | 0.9822 | 5/25 | 23,886.92 |

La disminución a **5/25** equivale a un **Jaccard de 0.1111**, aun con un Spearman de 0.9961. A excluyó el caso más antiguo, con **1,466.90 h**. C conservó el top completo y dejó una espera máxima fuera de **1,274.93 h**. En TikTok, A seleccionó **0/37** a 25 cupos y **20/37** a 100 cupos en estrés, frente a **8/37** y **34/37** con C. Con 100 cupos, las 17 primeras atenciones omitidas por A fueron de TikTok. Los conteos muestran un mecanismo de postergación por canal bajo el escenario probado. El CSV carece de una serie de decisiones de servicio que permita demostrar postergación indefinida.

## 6. Recomendación y propuesta de implementación

**Adoptar C como regla de orden y medir el SLO por separado.** La espera crece continuamente, la obligación de atender primero puede explicarse en una línea y el peso comercial deja de desplazar a personas que llevan más tiempo esperando. En los escenarios disponibles mantiene los top K del algoritmo actual cuando hay atrasos críticos. Frente a B y D elimina la tolerancia implícita a postergar por canal. Frente a E separa el orden de la capacidad disponible.

Para cada solicitud elegible, con alta $a_i$ y reloj de decisión $t$, usar $w_i=t-a_i$ cuando aún no existe primer intento. Ordenar en sentido ascendente por la clave:

```text
(bloque, fecha_relevante, −señal_comercial_validada, ID)

bloque 0  primera atención con w > 60 H
bloque 1  primera atención con w ≤ 60 H
bloque 2  seguimiento en la cola principal
```

En los bloques 0 y 1 la fecha relevante es el alta. Al iniciar, la señal comercial es cero en producción. Una señal fechada y validada podría activarse exclusivamente para empates exactos dentro de un bloque. Para seguimiento se usa el alta como referencia administrativa hasta disponer de una fecha de vencimiento de seguimiento. Se mantienen los filtros de elegibilidad, la cola secundaria y los posibles duplicados con acción de revisión. La prioridad es de **atención administrativa**, sin criterios de edad, objetivo médico, condición de salud o monto de venta.

Para medir servicio en un corte $t$, sea $M_H(t)$ el conjunto de altas que ya cumplieron $H$ horas. Si $f_i$ es el primer intento válido registrado, el indicador es $\mathrm{SLI}_H(t)=\sum_{i\in M_H(t)}\mathbf{1}\{f_i\text{ registrado y }f_i-a_i\le H\}/|M_H(t)|$, con todas las fechas en la misma unidad. Una alta en el conjunto maduro sin intento registrado cuenta en el denominador. El indicador queda sin calcular cuando el conjunto está vacío.

| Parámetro o principio | Procedencia | Decisión propuesta |
| --- | --- | --- |
| Alta, primer intento y distribución de demoras | Datos | Construir el reloj desde fechas registradas y reportar cumplimiento, P90 y casos con espera máxima. |
| Aging, objetivos medibles y restricciones por delante de preferencias | Literatura | Orden continuo por antigüedad, medición por umbral y protección del bloque de primera atención. La literatura no fija 24 h para CLIVI. |
| 24 h y proporción objetivo | Operación | Mantener 24 h inicialmente como umbral de alerta heredado. CLIVI debe elegir la proporción objetivo, horario calendario o hábil, pausas, evento de cierre y respuesta ante incumplimiento. El 87.96 % histórico informa la conversación. |
| Capacidad y escalamiento | Operación | La capacidad nominal y los cupos consumidos por revisión deben validarse por turno. En una foto fija hay 92 críticas fuera de 25 cupos. Una media de 43.1 altas por día calendario frente a 25 cupos merece comprobar la capacidad efectiva con datos de turnos y descartes legítimos. |
| Señal comercial | Datos y operación | Mantenerla neutral inicialmente. Con timestamps de cierre y una ventana de maduración común, validar temporalmente señales simples antes de permitir su uso en empates. |

La primera atención con FIFO y un umbral común tiene una propiedad clara: las nuevas altas no adelantan a una solicitud existente dentro de esa cola. Esto no garantiza que se cumpla el plazo si falta capacidad. Tampoco garantiza atención de seguimientos bajo sobrecarga permanente. Para evitar ese segundo problema, definir vencimientos de seguimiento y una capacidad de revisión explícita o escalamiento, sin quitar cupos al bloque crítico obligatorio. Medir espera máxima, P90, incumplimiento y cobertura por canal para detectar rezagos aunque el promedio mejore.

**Secuencia tras aprobación.**

1. Acordar con Operaciones la definición de primer intento, contacto efectivo, reloj y objetivo. Registrar eventos fechados de alta, intentos, resultado, cierre, cambios de estado, revisión de duplicados y capacidad disponible. Proteger los identificadores usados para comparación interna.
2. Ejecutar C en paralelo sin cambiar las recomendaciones a los asesores. Comparar cobertura crítica, edad del caso más antiguo fuera del plan, divergencias top K, revisiones y demora por canal. Separar turnos comparables y congelar los datos disponibles al corte. Revisar cómo se atienden seguimientos en momentos de saturación.
3. Si la operación aprueba el cambio, probarlo por equipos o turnos con límites de servicio preservados. Usar cumplimiento de primera atención como resultado primario y ventas a una ventana fija como resultado secundario. Medir intentos y contactos efectivos por separado. Interpretar tamaño de efecto e incertidumbre antes de declarar impacto. [Hernán y Robins, diseño de comparaciones causales](https://pmc.ncbi.nlm.nih.gov/articles/PMC4832051/)

## 7. Reproducción

Desde la raíz del proyecto en PowerShell:

```powershell
& .\.venv\Scripts\python.exe -B .\calibracion_prioridad.py
```

El [script](calibracion_prioridad.py) lee los CSV de `data/` por defecto y emite JSON agregado con denominadores, intervalos, políticas, capacidades y auditoría de canales. No emite identificadores ni teléfonos. Comprueba que A reproduce el ranking exacto de la aplicación en la fotografía. Los resultados se revisan como evidencia de diseño sobre un dataset ficticio y no como parámetros validados en la operación de CLIVI.
