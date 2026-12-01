"""Comparación retrospectiva con búsqueda temporal y evaluación final bloqueada."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesClassifier, GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight
from threadpoolctl import threadpool_limits

from modelo import VARIABLES, _caracteristicas, _particion, _resumen_muestra
from preparacion_datos import leer_csv, limpiar_solicitudes


SEMILLA = 20261130
CAPACIDADES = (10, 25, 50, 100)
REPETICIONES_PERMUTACION = 20
CANAL = "Por canal"


def modelos():
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier

    return {
        "Regresión logística": (
            LogisticRegression(solver="lbfgs", max_iter=1000),
            [{"C": c} for c in (0.03, 0.1, 1.0, 10.0)],
        ),
        "Decision Tree": (
            DecisionTreeClassifier(random_state=SEMILLA),
            [{"max_depth": d, "min_samples_leaf": l} for d, l in ((2, 20), (3, 12), (5, 8), (None, 3))],
        ),
        "Random Forest": (
            RandomForestClassifier(n_estimators=120, random_state=SEMILLA, n_jobs=1),
            [{"max_depth": d, "min_samples_leaf": l} for d, l in ((3, 15), (5, 8), (8, 5), (None, 2))],
        ),
        "Extra Trees": (
            ExtraTreesClassifier(n_estimators=120, random_state=SEMILLA, n_jobs=1),
            [{"max_depth": d, "min_samples_leaf": l} for d, l in ((3, 15), (5, 8), (8, 5), (None, 2))],
        ),
        "Gradient Boosting": (
            GradientBoostingClassifier(random_state=SEMILLA),
            [dict(zip(("max_depth", "min_samples_leaf", "n_estimators", "learning_rate"), p))
             for p in ((1, 15, 100, 0.05), (2, 15, 100, 0.05), (3, 10, 120, 0.05), (3, 6, 150, 0.08))],
        ),
        "XGBoost": (
            XGBClassifier(objective="binary:logistic", tree_method="hist", random_state=SEMILLA,
                          n_jobs=1, eval_metric="logloss", verbosity=0, reg_lambda=2),
            [dict(zip(("max_depth", "min_child_weight", "n_estimators", "learning_rate"), p))
             for p in ((2, 4, 90, 0.05), (3, 4, 110, 0.05), (3, 2, 130, 0.07), (5, 2, 140, 0.07))],
        ),
        "CatBoost": (
            CatBoostClassifier(loss_function="Logloss", verbose=False, allow_writing_files=False,
                               random_seed=SEMILLA, thread_count=1),
            [dict(zip(("depth", "l2_leaf_reg", "iterations", "learning_rate"), p))
             for p in ((2, 6, 100, 0.05), (3, 6, 110, 0.06), (4, 5, 130, 0.06), (5, 3, 150, 0.08))],
        ),
        "LightGBM": (
            LGBMClassifier(random_state=SEMILLA, n_jobs=1, verbosity=-1, deterministic=True,
                           force_col_wise=True, reg_lambda=2),
            [dict(zip(("max_depth", "num_leaves", "min_child_samples", "n_estimators", "learning_rate"), p))
             for p in ((2, 4, 25, 90, 0.05), (3, 8, 20, 110, 0.05),
                       (4, 12, 15, 120, 0.06), (5, 20, 10, 140, 0.07))],
        ),
    }


def etiqueta(datos):
    return datos["resultado"].eq("venta").to_numpy(dtype=int)


def bloques_temporales(datos):
    fechas = datos["fecha_registro"]
    cortes = [fechas.iloc[int(p * len(datos))] for p in (0.4, 0.6, 0.8)]
    limites = [*cortes, fechas.max() + pd.Timedelta(minutes=1)]
    futuros = set()
    pliegues = []
    for inicio, fin in reversed(list(zip(limites, limites[1:]))):
        ventana = datos.loc[fechas.ge(inicio) & fechas.lt(fin)]
        validacion = ventana.loc[~ventana["telefono_normalizado"].isin(futuros)]
        futuros.update(ventana["telefono_normalizado"].dropna())
        anteriores = datos.loc[fechas.lt(inicio)]
        telefonos_validacion = validacion["telefono_normalizado"].dropna()
        train = anteriores.loc[~anteriores["telefono_normalizado"].isin(telefonos_validacion)]
        validar_clases(train, validacion)
        datos_pliegue = {
            "corte": str(inicio),
            "entrenamiento": _resumen_muestra(train, etiqueta(train)),
            "validacion": _resumen_muestra(validacion, etiqueta(validacion)),
            "purga_train": len(anteriores) - len(train),
            "purga_validacion": len(ventana) - len(validacion),
        }
        pliegues.append((train, validacion, datos_pliegue))
    return list(reversed(pliegues))


def validar_clases(*muestras):
    if any(muestra["resultado"].eq("venta").nunique() != 2 for muestra in muestras):
        raise ValueError("Cada muestra debe contener ventas y solicitudes sin venta observada.")


def matriz(codificador, x):
    valores = codificador.transform(x)
    return pd.DataFrame(valores, columns=[f"x{i}" for i in range(valores.shape[1])])


def preparar(train, prueba):
    x_train, x_prueba = _caracteristicas(train), _caracteristicas(prueba)
    codificador = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit(x_train)
    return codificador, matriz(codificador, x_train), matriz(codificador, x_prueba), x_prueba


def predecir(estimador, x, factor):
    q = estimador.predict_proba(x)[:, 1]
    # Invierte el cambio de odds de la ponderación por clase. La corrección
    # solo usa la prevalencia del ajuste y no garantiza calibración.
    return q / (q + factor * (1 - q))


def ajustar(prototipo, parametros, balance, x, y):
    modelo = clone(prototipo).set_params(**parametros)
    pesos = compute_sample_weight("balanced", y) if balance else None
    factor = (len(y) - int(y.sum())) / int(y.sum()) if balance else 1.0
    modelo.fit(x, y, sample_weight=pesos)
    return modelo, factor


def referencias(train, prueba):
    ventas = train["resultado"].eq("venta").astype(int)
    c_train = _caracteristicas(train)["canal"]
    c_prueba = _caracteristicas(prueba)["canal"]
    tasa = ventas.mean()
    por_canal = ventas.groupby(c_train).mean()
    return {
        "Constante": np.full(len(prueba), tasa),
        CANAL: c_prueba.map(por_canal).fillna(tasa).to_numpy(dtype=float),
    }


def seleccionar(prototipo, rejilla, pliegues):
    candidatos = []
    for parametros in rejilla:
        for balance in (False, True):
            aps, briers, ap_train = [], [], []
            for x, xv, y, yv in pliegues:
                estimador, factor = ajustar(prototipo, parametros, balance, x, y)
                p = predecir(estimador, xv, factor)
                aps.append(average_precision_score(yv, p))
                briers.append(brier_score_loss(yv, p))
                ap_train.append(average_precision_score(y, predecir(estimador, x, factor)))
            candidatos.append({
                "parametros": parametros, "balance": balance, "ap_cv": float(np.mean(aps)),
                "brier_cv": float(np.mean(briers)), "ap_train_cv": float(np.mean(ap_train)),
                "ap_pliegues": aps, "brier_pliegues": briers, "ap_train_pliegues": ap_train,
            })
    mejor = min(candidatos, key=lambda f: (-f["ap_cv"], f["brier_cv"]))
    return mejor, candidatos


def importancia(estimador, factor, codificador, x, y, ap):
    rng = np.random.default_rng(SEMILLA)
    salida = {}
    for variable in VARIABLES:
        permutado = x.copy()
        caidas = []
        for _ in range(REPETICIONES_PERMUTACION):
            permutado[variable] = x[variable].iloc[rng.permutation(len(x))].to_numpy()
            p = predecir(estimador, matriz(codificador, permutado), factor)
            caidas.append(ap - average_precision_score(y, p))
        salida[VARIABLES[variable]] = {"caida_AP": float(np.mean(caidas)), "de_permutaciones": float(np.std(caidas, ddof=1))}
    return dict(sorted(salida.items(), key=lambda par: -par[1]["caida_AP"]))


def remuestreo(prueba, y, n):
    sin_telefono = pd.Series("sin-dato-" + prueba.index.astype(str), index=prueba.index)
    grupos = pd.factorize(prueba["telefono_normalizado"].fillna(sin_telefono))[0]
    m = int(grupos.max()) + 1
    rng = np.random.default_rng(SEMILLA)
    multiplicidad = rng.multinomial(m, np.full(m, 1 / m), size=n)[:, grupos]
    positivas = multiplicidad @ y
    total = multiplicidad.sum(axis=1)
    validas = (positivas > 0) & (positivas < total) & (total >= max(CAPACIDADES))
    return np.vstack([np.ones(len(y), dtype=int), multiplicidad[validas]]), m


def metricas_ponderadas(y, p, pesos):
    """Métricas por réplica y por fila original. Los empates en top K usan alta."""
    orden = np.argsort(-p, kind="stable")
    y_ordenada = y[orden]
    copias = pesos[:, orden]
    positivos = np.cumsum(copias * y_ordenada, axis=1)
    acumulado = np.cumsum(copias, axis=1)
    n_pos, n_total = positivos[:, -1], acumulado[:, -1]
    fin_grupo = np.flatnonzero(np.r_[p[orden][1:] != p[orden][:-1], True])
    vp, n_grupo = positivos[:, fin_grupo], acumulado[:, fin_grupo]
    tpr = vp / n_pos[:, None]
    fpr = (n_grupo - vp) / (n_total - n_pos)[:, None]
    precision = np.divide(vp, n_grupo, out=np.zeros_like(vp, dtype=float), where=n_grupo > 0)
    salida = {
        "roc_auc": (np.diff(fpr, axis=1, prepend=0) * (tpr + np.c_[np.zeros(len(tpr)), tpr[:, :-1]]) / 2).sum(axis=1),
        "ap": (np.diff(tpr, axis=1, prepend=0) * precision).sum(axis=1),
        "brier": pesos @ np.square(y - p) / n_total,
    }
    for k in CAPACIDADES:
        seleccion = np.clip(k - acumulado + copias, 0, copias)
        ventas = seleccion @ y_ordenada
        salida[f"ventas_{k}"] = ventas
        salida[f"precision_{k}"] = ventas / k
        salida[f"recall_{k}"] = ventas / n_pos
        salida[f"lift_{k}"] = (ventas / k) / (n_pos / n_total)
    return salida


def intervalo(valores):
    return {"valor": float(valores[0]), "ic95": np.quantile(valores[1:], [0.025, 0.975]).tolist()}


def evaluar(datos, replicaciones):
    train, prueba, corte, purga = _particion(datos)
    validar_clases(train, prueba)
    if len(prueba) < max(CAPACIDADES):
        raise ValueError("La muestra de evaluación requiere al menos 100 solicitudes.")

    pliegues, fichas = [], []
    validaciones_ref = {"Constante": [], CANAL: []}
    for a, b, ficha in bloques_temporales(train):
        _, x, xv, _ = preparar(a, b)
        y, yv = etiqueta(a), etiqueta(b)
        pliegues.append((x, xv, y, yv))
        fichas.append(ficha)
        for nombre, p in referencias(a, b).items():
            validaciones_ref[nombre].append((average_precision_score(yv, p), brier_score_loss(yv, p)))

    resultados = {
        nombre: {"ap_cv": float(np.mean([ap for ap, _ in metricas])),
                 "brier_cv": float(np.mean([brier for _, brier in metricas]))}
        for nombre, metricas in validaciones_ref.items()
    }
    # Todas las selecciones se completan con CV temporal antes de evaluar el holdout.
    especificaciones = modelos()
    for nombre, (prototipo, rejilla) in especificaciones.items():
        mejor, candidatos = seleccionar(prototipo, rejilla, pliegues)
        resultados[nombre] = {**mejor, "candidatos": candidatos}

    codificador, x, xt, explicables = preparar(train, prueba)
    y, yt = etiqueta(train), etiqueta(prueba)
    predicciones = referencias(train, prueba)
    for nombre, (prototipo, _) in especificaciones.items():
        mejor = resultados[nombre]
        modelo, factor = ajustar(prototipo, mejor["parametros"], mejor["balance"], x, y)
        p = predecir(modelo, xt, factor)
        predicciones[nombre] = p
        mejor["ap_train_final"] = float(average_precision_score(y, predecir(modelo, x, factor)))
        mejor["importancia"] = importancia(modelo, factor, codificador, explicables, yt, average_precision_score(yt, p))

    pesos, grupos = remuestreo(prueba, yt, replicaciones)
    if len(pesos) <= 1:
        raise ValueError("El remuestreo no produjo réplicas evaluables.")
    referencia = metricas_ponderadas(yt, predicciones[CANAL], pesos)
    for nombre, p in predicciones.items():
        valores = metricas_ponderadas(yt, p, pesos)
        assert np.isclose(valores["ap"][0], average_precision_score(yt, p))
        assert np.isclose(valores["roc_auc"][0], roc_auc_score(yt, p))
        assert np.isclose(valores["brier"][0], brier_score_loss(yt, p))
        resultados[nombre]["evaluacion"] = {m: intervalo(v) for m, v in valores.items()}
        resultados[nombre]["delta_vs_canal"] = {
            m: intervalo(valores[m] - referencia[m])
            for m in ("ap", "roc_auc", "brier", *(f"precision_{k}" for k in CAPACIDADES))
        }
    lista = sorted(resultados.items(), key=lambda par: (
        -par[1]["evaluacion"]["precision_25"]["valor"], -par[1]["evaluacion"]["ap"]["valor"],
    ))
    return {
        "fecha_corte": str(corte),
        "entrenamiento": _resumen_muestra(train, y),
        "evaluacion": _resumen_muestra(prueba, yt),
        "purga_externa": purga,
        "pliegues": fichas,
        "capacidades": CAPACIDADES,
        "bootstrap": {"grupos": grupos, "repeticiones_validas": len(pesos) - 1, "semilla": SEMILLA},
        "versiones": {"python": python_version(), **{
            n: version(n) for n in ("numpy", "pandas", "scipy", "scikit-learn", "xgboost", "catboost", "lightgbm")
        }},
        "resultados": dict(lista),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", nargs="?", type=Path,
                        default=Path(__file__).with_name("data") / "leads_ficticios.csv")
    parser.add_argument("--replicas", type=int, default=1000)
    args = parser.parse_args()
    if args.replicas < 100:
        parser.error("Usa al menos 100 réplicas para los intervalos.")
    try:
        datos, _ = limpiar_solicitudes(leer_csv(args.solicitudes))
        with threadpool_limits(limits=1):
            informe = evaluar(datos, args.replicas)
    except (OSError, ValueError, ImportError) as error:
        parser.exit(1, f"Error al ejecutar el experimento: {error}\n")
    print(json.dumps(informe, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
