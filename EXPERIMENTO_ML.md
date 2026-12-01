# CLIVI Smart Queue · Comparación de modelos de conversión observada

**30 de noviembre de 2026**

**Conclusión.** La referencia por canal conservó el mejor resultado a 25 y 50 cupos, con 6 y 9 ventas registradas, respectivamente. Random Forest destacó en Average Precision y a 10 cupos. Extra Trees recuperó más ventas a 100 cupos. Ningún modelo superó de forma consistente la referencia por canal para la selección comercial.

## Diseño del experimento

- **Misma muestra externa que en la Fase 6.** Se reutilizó la partición de `modelo.py`, con corte de altas el **30 de octubre de 2026 a las 17:07**. Quedaron **1,442 solicitudes y 81 ventas observadas en entrenamiento**, y **363 solicitudes y 21 ventas en evaluación**. Se retiraron seis solicitudes del entrenamiento por compartir teléfono con evaluación.
- **Mismo objetivo y cinco entradas de alta.** El resultado es venta registrada en el CSV. Las entradas son canal, anuncio, plan de interés, día de la semana y hora de registro. Teléfono se usa exclusivamente para separar y remuestrear grupos. Fecha de registro se usa para separar los conjuntos, derivar día y hora y desempatar. Edad, salud, monto, asesor, resultado y eventos de contacto quedan fuera de los predictores.
- **Validación interna temporal.** Tres ventanas posteriores contiguas de aproximadamente 20 % del entrenamiento, con ventanas de ajuste crecientes. Las altas de la misma marca de tiempo quedan del mismo lado de cada corte. Se retiraron del ajuste de cada pliegue las filas cuyo teléfono aparecía en su validación. Si un teléfono aparece en varias ventanas de validación, sus filas de validación se conservan solo en la última de esas ventanas. El historial anterior puede entrenar un pliegue posterior si supera su purga. El conjunto final quedó reservado para medir rendimiento e interpretar los modelos ya elegidos. [Separación temporal de Scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)
- **Preprocesamiento y búsqueda.** El codificador one-hot se ajustó dentro de cada pliegue. Se conservó una categoría para faltantes y se ignoraron niveles desconocidos. Se probaron cuatro perfiles por modelo, cada uno con y sin ponderación inversa a la frecuencia de clase. Esto da ocho configuraciones por modelo y 192 ajustes en validación, más ocho reajustes finales. Se eligió la mayor Average Precision media de los tres pliegues y, en empate, el menor Brier medio. Las semillas se fijaron cuando aplica y los ajustes se ejecutaron con un hilo por modelo. [OneHotEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html)
- **Probabilidades con ponderación.** Para la rama balanceada se corrigió el cambio de odds con el cociente de pesos de clase calculado en cada ajuste. Si $q$ es la salida ponderada y $r=n_{neg}/n_{pos}$, se usa $p=q/[q+r(1-q)]$. Es una corrección aproximada. La calidad de las probabilidades se evalúa con Brier.
- **Referencias.** La constante es la tasa del conjunto de entrenamiento correspondiente. El canal usa la tasa por canal del mismo conjunto y la tasa global cuando falta un canal conocido. Se usan los mismos datos de evaluación ordinaria y el mismo desempate por antigüedad que en la Fase 6.

| Inicio de validación | Ajuste, solicitudes / ventas | Validación, solicitudes / ventas | Excluidas de ajuste / validación |
| --- | ---: | ---: | ---: |
| 11/10/2026 16:38 | 566 / 34 | 274 / 16 | 10 / 15 |
| 17/10/2026 18:50 | 850 / 51 | 282 / 22 | 15 / 6 |
| 23/10/2026 19:30 | 1,146 / 74 | 289 / 7 | 7 / 0 |

## Medición e incertidumbre

ROC-AUC mide ordenamiento global, Average Precision resume la curva precisión–recobrado y Brier mide el error cuadrático de las estimaciones. Para cada capacidad, precisión es ventas del top entre cupos, recall es ventas del top entre ventas de evaluación y lift es precisión dividida por la prevalencia observada (**21/363 = 5.79 %**). Dentro de empates se prioriza la antigüedad y, para altas idénticas, el orden original.

Se calcularon intervalos de percentiles al 95 % con **1,000 réplicas válidas de 356 grupos de teléfono**, usando las mismas réplicas para todos los modelos. Cada réplica vuelve a construir el top con la multiplicidad de las filas. Las diferencias frente al canal son pareadas. Estos intervalos son exploratorios y condicionados al CSV, a los ocho ajustes finales y a la selección ya realizada. No incluyen la variabilidad del entrenamiento ni corrigen comparaciones múltiples. Con 21 ventas, una sola observación mueve Precision@25 en cuatro puntos porcentuales.

## Evaluación final

El orden es por Precision@25 descendente y luego por Average Precision. Entre corchetes se muestra el IC 95 %. Brier más bajo es mejor.

| Modelo | ROC-AUC | Average Precision | Brier | Precision@25 |
| --- | --- | --- | --- | --- |
| Por canal | 0.7306 [0.6433, 0.8209] | 0.1205 [0.0634, 0.2075] | 0.05204 [0.0322, 0.0717] | 24 % [4–36 %] |
| Random Forest | 0.7590 [0.6707, 0.8429] | 0.2312 [0.0928, 0.4123] | 0.05283 [0.0318, 0.0742] | 20 % [4–36 %] |
| XGBoost | 0.7285 [0.6251, 0.8265] | 0.1703 [0.0759, 0.3173] | 0.05281 [0.0335, 0.0724] | 20 % [4–32 %] |
| Regresión logística | 0.7733 [0.6920, 0.8492] | 0.1643 [0.0880, 0.3259] | 0.05200 [0.0319, 0.0724] | 16 % [4–32 %] |
| CatBoost | 0.7505 [0.6506, 0.8421] | 0.1609 [0.0849, 0.3188] | 0.05229 [0.0321, 0.0729] | 16 % [4–28.1 %] |
| LightGBM | 0.7414 [0.6490, 0.8297] | 0.1547 [0.0765, 0.2952] | 0.05238 [0.0328, 0.0729] | 16 % [4–32 %] |
| Gradient Boosting | 0.6905 [0.5884, 0.7891] | 0.1504 [0.0629, 0.2961] | 0.05367 [0.0329, 0.0751] | 16 % [4–28 %] |
| Decision Tree | 0.6516 [0.5390, 0.7679] | 0.0935 [0.0535, 0.1737] | 0.05449 [0.0344, 0.0740] | 16 % [4–32 %] |
| Extra Trees | 0.7290 [0.6282, 0.8213] | 0.1626 [0.0718, 0.3014] | 0.05310 [0.0323, 0.0742] | 12 % [0–24 %] |
| Constante | 0.5000 [0.5000, 0.5000] | 0.0579 [0.0331, 0.0826] | 0.05451 [0.0326, 0.0765] | 4 % [0–12 %] |

Cada celda del cuadro siguiente muestra **ventas observadas / precisión / recall / lift**.

| Modelo | 10 cupos | 25 cupos | 50 cupos | 100 cupos |
| --- | --- | --- | --- | --- |
| Por canal | 0 / 0 % / 0.0 % / 0.00× | 6 / 24 % / 28.6 % / 4.15× | 9 / 18 % / 42.9 % / 3.11× | 10 / 10 % / 47.6 % / 1.73× |
| Random Forest | 4 / 40 % / 19.0 % / 6.91× | 5 / 20 % / 23.8 % / 3.46× | 7 / 14 % / 33.3 % / 2.42× | 11 / 11 % / 52.4 % / 1.90× |
| XGBoost | 1 / 10 % / 4.8 % / 1.73× | 5 / 20 % / 23.8 % / 3.46× | 7 / 14 % / 33.3 % / 2.42× | 12 / 12 % / 57.1 % / 2.07× |
| Regresión logística | 2 / 20 % / 9.5 % / 3.46× | 4 / 16 % / 19.0 % / 2.77× | 7 / 14 % / 33.3 % / 2.42× | 11 / 11 % / 52.4 % / 1.90× |
| CatBoost | 2 / 20 % / 9.5 % / 3.46× | 4 / 16 % / 19.0 % / 2.77× | 8 / 16 % / 38.1 % / 2.77× | 13 / 13 % / 61.9 % / 2.25× |
| LightGBM | 1 / 10 % / 4.8 % / 1.73× | 4 / 16 % / 19.0 % / 2.77× | 7 / 14 % / 33.3 % / 2.42× | 10 / 10 % / 47.6 % / 1.73× |
| Gradient Boosting | 1 / 10 % / 4.8 % / 1.73× | 4 / 16 % / 19.0 % / 2.77× | 4 / 8 % / 19.0 % / 1.38× | 9 / 9 % / 42.9 % / 1.56× |
| Decision Tree | 2 / 20 % / 9.5 % / 3.46× | 4 / 16 % / 19.0 % / 2.77× | 6 / 12 % / 28.6 % / 2.07× | 9 / 9 % / 42.9 % / 1.56× |
| Extra Trees | 1 / 10 % / 4.8 % / 1.73× | 3 / 12 % / 14.3 % / 2.07× | 6 / 12 % / 28.6 % / 2.07× | 14 / 14 % / 66.7 % / 2.42× |
| Constante | 1 / 10 % / 4.8 % / 1.73× | 1 / 4 % / 4.8 % / 0.69× | 2 / 4 % / 9.5 % / 0.69× | 5 / 5 % / 23.8 % / 0.86× |

La referencia por canal asigna el mismo valor dentro de cada canal. Por ello, su 0/10 y 6/25 dependen del desempate por antigüedad. Reprodujo las cifras de la Fase 6 (AP 0.1205, Brier 0.05204 y Precision@25 de 24 %). La logística histórica usaba `C=1` sin ponderar. La calibrada eligió `C=0.03` y ponderación, y recuperó las mismas cuatro ventas a 25 cupos.

### Relevancia de las diferencias

- **Random Forest** mejoró AP frente al canal en **0.1107** (IC pareado **0.0122 a 0.2524**). Esta señal exploratoria justifica seguir evaluándolo como clasificador. Su Precision@25 fue **4 pp menor** (IC **−12 a +12 pp**). A 10 cupos la diferencia fue **+40 pp** (IC **0 a +70 pp**), con cuatro ventas en el top. La magnitud y los intervalos dependen de pocas observaciones.
- **Regresión logística** obtuvo el mayor ROC-AUC. La diferencia frente al canal fue **+0.0427** (IC **−0.0424 a +0.1281**). La reducción de Brier fue de solo **0.000044** (IC de la diferencia **−0.00195 a +0.00204**). Las probabilidades de ambos tuvieron un error muy parecido.
- **Extra Trees** recuperó **14/100 frente a 10/100** del canal. La diferencia de precisión de **+4 pp** tuvo IC **−4 a +9 pp**. CatBoost también recuperó más ventas a esa capacidad (13/100, diferencia **+3 pp**, IC **−4 a +9 pp**). A 25 cupos ambos quedaron por debajo del canal.
- Los resultados favorecen modelos distintos según capacidad y objetivo. Cada método aprendió asociaciones con ventas registradas. Una mayor AP o precisión en esta muestra deja sin medir el impacto de una intervención comercial.

## Hiperparámetros, generalización e importancia

| Modelo | Perfil elegido | Balanced | AP ajuste CV | AP validación CV | AP evaluación |
| --- | --- | --- | ---: | ---: | ---: |
| Random Forest | 120 árboles, profundidad 3, hoja mínima 15 | Sí | 0.3397 | 0.1758 | 0.2312 |
| XGBoost | 130 árboles, profundidad 3, peso mínimo hijo 2, tasa 0.07, L2 2 | No | 0.3691 | 0.1755 | 0.1703 |
| Regresión logística | `C=0.03`, LBFGS | Sí | 0.3346 | 0.1768 | 0.1643 |
| CatBoost | 110 iteraciones, profundidad 3, L2 6, tasa 0.06 | Sí | 0.5074 | 0.1629 | 0.1609 |
| LightGBM | 90 árboles, profundidad 2, 4 hojas, mínimo 25 por hoja, tasa 0.05, L2 2 | No | 0.3060 | 0.1731 | 0.1547 |
| Gradient Boosting | 120 árboles, profundidad 3, hoja mínima 10, tasa 0.05 | Sí | 0.4473 | 0.1727 | 0.1504 |
| Decision Tree | Profundidad 5, hoja mínima 8 | No | 0.2287 | 0.0979 | 0.0935 |
| Extra Trees | 120 árboles, profundidad 8, hoja mínima 5 | Sí | 0.5154 | 0.1357 | 0.1626 |

Las referencias obtuvieron AP media de **0.0535** (constante) y **0.0876** (canal) en validación. Las mayores brechas ajuste–validación aparecieron en **Extra Trees (0.380)**, **CatBoost (0.345)** y **Gradient Boosting (0.275)**. Son señales de sobreajuste, con la salvedad de que la prevalencia cambia entre ventanas. La logística, Random Forest, XGBoost y LightGBM quedaron cerca en AP de validación (**0.1731 a 0.1768**). XGBoost y la logística conservaron aproximadamente ese nivel al pasar a evaluación. Random Forest obtuvo una AP externa mayor, con un intervalo amplio. Decision Tree tuvo baja AP en ambos conjuntos y un Brier externo parecido al de la constante.

La tabla muestra la caída media de AP al mezclar cada variable. Cuanto mayor la caída, mayor la dependencia del modelo de esa variable en este conjunto.

| Modelo | Canal | Anuncio | Plan | Día | Hora |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random Forest | 0.1153 | 0.0483 | 0.0358 | 0.0461 | 0.0477 |
| XGBoost | 0.0899 | 0.0024 | 0.0199 | 0.0317 | 0.0119 |
| Regresión logística | 0.0437 | −0.0043 | −0.0115 | 0.0153 | −0.0011 |
| CatBoost | 0.0506 | 0.0035 | 0.0072 | 0.0143 | 0.0101 |
| LightGBM | 0.0798 | 0.0034 | 0.0063 | 0.0086 | 0.0006 |
| Gradient Boosting | 0.0571 | −0.0008 | −0.0029 | 0.0338 | 0.0043 |
| Decision Tree | 0.0225 | 0.0062 | −0.0006 | −0.0325 | 0.0045 |
| Extra Trees | 0.0536 | 0.0333 | 0.0047 | 0.0152 | 0.0198 |

**Canal fue la variable con mayor caída de AP al permutarse en los ocho modelos.** El día tuvo un aporte medible en varios modelos. Anuncio y hora fueron más relevantes para Random Forest y Extra Trees que para la logística. Esta lectura no intervino en la selección de hiperparámetros.

## Limitaciones

- El CSV ficticio captura una sola fotografía. Una solicitud sin venta registrada puede convertirse después y las altas recientes tuvieron potencialmente menos tiempo para madurar. El último pliegue contiene siete ventas. Cambios de prevalencia y de composición pueden alterar Average Precision y los resultados del top.
- El corte cronológico ordena altas. El archivo carece de fechas de venta y de cambio de resultado, así que se desconoce qué etiquetas habrían estado disponibles al entrenar en cada fecha histórica. El respeto de los cortes de alta y la purga por teléfono no solucionan esta limitación de información.
- La comparación estima qué modelos ordenan mejor las ventas ya registradas. Para medir ventas adicionales por cambiar la atención se necesitaría una prueba prospectiva que controle la capacidad y proteja las solicitudes urgentes. La aplicación conserva la prioridad operativa por reglas.
- La importancia por permutación mide la caída media de Average Precision al mezclar una entrada original, con 20 permutaciones por variable sobre los modelos ya elegidos. Con variables correlacionadas, como canal y anuncio, sus señales pueden solaparse o producir combinaciones poco habituales al permutar. Una caída negativa pequeña puede ser ruido. Los valores no identifican efectos causales. [Importancia por permutación en Scikit-learn](https://scikit-learn.org/stable/modules/permutation_importance.html)

## Reproducción

Ejecuta desde la raíz del proyecto con Python 3.13 disponible. En Windows, estos comandos usan un entorno de experimento separado:

```powershell
$entornoExperimento = Join-Path $env:TEMP 'clivi-ml-repro'
py -3.13 -m venv $entornoExperimento
$pythonExperimento = Join-Path $entornoExperimento 'Scripts\python.exe'
& $pythonExperimento -m pip install numpy==2.5.5 pandas==3.1.2 scipy==1.18.1 scikit-learn==1.9.1 threadpoolctl==3.8.0 xgboost==3.4.1 catboost==1.2.10 lightgbm==4.7.0
& $pythonExperimento -B .\experimento_modelos.py
```

El [script](experimento_modelos.py) lee `data/leads_ficticios.csv` por defecto. El JSON agregado contiene la rejilla completa, los pliegues, los hiperparámetros elegidos, la importancia y los intervalos para todas las capacidades. La ejecución de referencia usó Python 3.13.9 y tardó aproximadamente 3 min 18 s, incluido el arranque. Se comprobó que las fechas y los teléfonos estuvieran separados y que ROC-AUC, AP y Brier coincidieran con Scikit-learn para las diez referencias. Las dependencias de despliegue siguen en `requirements.txt`.
