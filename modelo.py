"""Experimento retrospectivo de ventas observadas en CLIVI Smart Queue."""

import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from preparacion_datos import leer_csv, limpiar_solicitudes


CAPACIDAD_REFERENCIA = 25
MEJORA_MINIMA_AP = 0.01
COLUMNAS_EXPERIMENTO = [
    "fecha_registro", "canal", "anuncio", "plan_de_interes", "telefono_normalizado", "resultado",
]
VARIABLES = {
    "canal": "Canal",
    "anuncio": "Anuncio",
    "plan_de_interes": "Plan de interés",
    "dia": "Día de la semana",
    "hora": "Hora de registro",
}
DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def _caracteristicas(datos):
    variables = datos[["canal", "anuncio", "plan_de_interes"]].copy()
    registro = datos["fecha_registro"].dt
    variables["dia"] = registro.day_of_week.map(dict(enumerate(DIAS)))
    variables["hora"] = registro.strftime("%H:00")
    return variables.astype("string").fillna("(faltante)")


def _particion(datos):
    elegibles = datos.dropna(subset=["fecha_registro", "resultado"]).sort_values(
        "fecha_registro", kind="stable"
    )
    if len(elegibles) < 2:
        raise ValueError("Se necesitan registros con fecha y resultado para dividir la muestra.")

    fecha_corte = elegibles["fecha_registro"].iloc[int(len(elegibles) * 0.8)]
    anteriores = elegibles["fecha_registro"].lt(fecha_corte)
    entrenamiento = elegibles.loc[anteriores]
    evaluacion = elegibles.loc[~anteriores]
    telefonos_evaluacion = evaluacion["telefono_normalizado"].dropna()
    compartidos = entrenamiento["telefono_normalizado"].isin(telefonos_evaluacion)
    return entrenamiento.loc[~compartidos], evaluacion, fecha_corte, int(compartidos.sum())


def _metricas(ventas, estimaciones, k):
    posiciones = pd.Series(estimaciones, dtype=float).sort_values(
        ascending=False, kind="stable"
    ).index[:k]
    ventas_k = int(ventas.iloc[posiciones].sum())
    precision = ventas_k / k
    return {
        "roc_auc": float(roc_auc_score(ventas, estimaciones)),
        "average_precision": float(average_precision_score(ventas, estimaciones)),
        "brier": float(brier_score_loss(ventas, estimaciones)),
        "precision_k": precision,
        "lift_k": float(precision / ventas.mean()),
        "ventas_k": ventas_k,
    }


def _resumen_muestra(datos, ventas):
    return {
        "registros": len(datos),
        "ventas": int(ventas.sum()),
        "primera_alta": datos["fecha_registro"].min().isoformat(sep=" ", timespec="minutes"),
        "ultima_alta": datos["fecha_registro"].max().isoformat(sep=" ", timespec="minutes"),
    }


def _factores(modelo):
    codificador, regresion = modelo.steps[0][1], modelo.steps[1][1]
    categorias = [
        (VARIABLES[variable], categoria)
        for variable, valores in zip(VARIABLES, codificador.categories_)
        for categoria in valores
    ]
    factores = sorted(
        zip(categorias, regresion.coef_[0]), key=lambda fila: abs(fila[1]), reverse=True
    )
    return [
        {"variable": variable, "categoria": categoria, "coeficiente": float(coeficiente)}
        for (variable, categoria), coeficiente in factores[:8]
    ]


def evaluar_modelo(datos: pd.DataFrame, capacidad: int = CAPACIDAD_REFERENCIA) -> dict:
    """Entrena una vez y compara estimaciones sobre la misma muestra posterior."""
    if capacidad < 1:
        raise ValueError("La capacidad debe ser de al menos una solicitud.")
    entrenamiento, evaluacion, corte, excluidos = _particion(datos)
    x_entrenamiento = _caracteristicas(entrenamiento)
    x_evaluacion = _caracteristicas(evaluacion)
    y_entrenamiento = entrenamiento["resultado"].eq("venta")
    y_evaluacion = evaluacion["resultado"].eq("venta")
    if y_entrenamiento.nunique() != 2 or y_evaluacion.nunique() != 2:
        raise ValueError("Ambos conjuntos deben contener solicitudes con y sin venta observada.")
    k = min(capacidad, len(evaluacion))

    tasa_base = float(y_entrenamiento.mean())
    por_canal = y_entrenamiento.groupby(x_entrenamiento["canal"]).mean()
    estimacion_canal = x_evaluacion["canal"].map(por_canal).fillna(tasa_base).to_numpy()
    modelo = make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(solver="lbfgs", max_iter=500),
    )
    modelo.fit(x_entrenamiento, y_entrenamiento)
    metricas = {
        "Constante": _metricas(y_evaluacion, [tasa_base] * len(evaluacion), k),
        "Por canal": _metricas(y_evaluacion, estimacion_canal, k),
        "Regresión logística": _metricas(y_evaluacion, modelo.predict_proba(x_evaluacion)[:, 1], k),
    }
    canal, regresion = metricas["Por canal"], metricas["Regresión logística"]
    supera_canal = (
        regresion["average_precision"] - canal["average_precision"] >= MEJORA_MINIMA_AP
        and regresion["ventas_k"] > canal["ventas_k"]
        and regresion["brier"] <= canal["brier"]
    )
    return {
        "fecha_corte": corte.isoformat(sep=" ", timespec="minutes"),
        "entrenamiento": _resumen_muestra(entrenamiento, y_entrenamiento),
        "evaluacion": _resumen_muestra(evaluacion, y_evaluacion),
        "excluidos_por_telefono": excluidos,
        "excluidos_sin_fecha_o_resultado": len(datos) - len(entrenamiento) - len(evaluacion) - excluidos,
        "k": k,
        "tasa_evaluacion": float(y_evaluacion.mean()),
        "metricas": metricas,
        "factores": _factores(modelo),
        "supera_canal": supera_canal,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", type=Path, help="Ruta a leads_ficticios.csv")
    parser.add_argument("--capacidad", type=int, default=CAPACIDAD_REFERENCIA)
    args = parser.parse_args()
    try:
        solicitudes, _ = limpiar_solicitudes(leer_csv(args.solicitudes))
        resultado = evaluar_modelo(solicitudes[COLUMNAS_EXPERIMENTO], args.capacidad)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error al evaluar el modelo: {error}\n")
    print(json.dumps(resultado, indent=2))


if __name__ == "__main__":
    main()
