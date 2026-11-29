"""Preparación de los CSV de CLIVI Smart Queue y resumen agregado de calidad."""

import argparse
import json
from pathlib import Path
import unicodedata

import pandas as pd


COLUMNAS_SOLICITUDES = (
    "lead_id", "fecha_registro", "canal", "anuncio", "estado", "edad", "objetivo",
    "plan_de_interes", "telefono", "asesor", "primer_contacto", "resultado",
    "monto_venta",
)
COLUMNAS_GASTO = ("fecha", "canal", "gasto_mxn")

CANALES = ("Meta", "TikTok", "Google", "Referido", "Orgánico")
ESTADOS = (
    "CDMX", "Estado de México", "Nuevo León", "Jalisco", "Puebla", "Guanajuato",
    "Querétaro", "Veracruz", "Baja California", "Yucatán", "Chihuahua", "Oaxaca",
    "Sonora",
)
RESULTADOS = (
    "sin_contactar", "no_contesta", "en_seguimiento", "no_interesado", "venta",
)


def leer_csv(ruta: str | Path) -> pd.DataFrame:
    """Lee un CSV de origen como texto para preservar teléfonos e identificadores."""
    return pd.read_csv(ruta, encoding="utf-8-sig", dtype="string", keep_default_na=False)


def _preparar_texto(datos, columnas):
    faltantes = [columna for columna in columnas if columna not in datos]
    if faltantes:
        raise ValueError(f"Columnas requeridas ausentes: {', '.join(faltantes)}")
    return datos.loc[:, list(columnas)].apply(
        lambda serie: serie.astype("string").str.strip().replace("", pd.NA)
    )


def _clave_categoria(valor):
    sin_acentos = "".join(
        letra for letra in unicodedata.normalize("NFD", valor.casefold())
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_acentos.split())


def _normalizar_categoria(serie, categorias):
    catalogo = {_clave_categoria(valor): valor for valor in categorias}
    claves = serie.map(_clave_categoria, na_action="ignore")
    return claves.map(catalogo).fillna(serie).astype("string")


def _resumen_base(datos, texto):
    return {
        "dimensiones_origen": [int(datos.shape[0]), int(datos.shape[1])],
        "columnas": list(datos.columns),
        "faltantes_origen": texto.isna().sum().to_dict(),
        "filas_identicas_adicionales": int(datos.duplicated().sum()),
    }


def _resumen_conversiones(texto, datos, columnas):
    return {
        columna: int((texto[columna].notna() & datos[columna].isna()).sum())
        for columna in columnas
    }


def _convertir_numero(serie):
    numero = pd.to_numeric(serie, errors="coerce")
    return numero.mask(numero.isin([float("inf"), float("-inf")]))


def _rango_fechas(serie):
    if serie.dropna().empty:
        return None
    return [serie.min().isoformat(sep=" "), serie.max().isoformat(sep=" ")]


def _clasificar_telefonos(datos):
    clasificacion = pd.Series("sin_repetir", index=datos.index, dtype="string")
    telefono = datos["telefono_normalizado"]
    clasificacion.loc[telefono.isna()] = "sin_telefono_valido"
    repetidos = telefono.notna() & telefono.duplicated(keep=False)
    for _, grupo in datos.loc[repetidos].groupby("telefono_normalizado"):
        perfil = grupo[["edad", "estado"]]
        # El teléfono y un perfil compatible indican una coincidencia probable.
        # Cada fila sigue siendo una solicitud distinta para el conteo histórico.
        coincide = perfil.notna().all().all() and perfil.nunique().eq(1).all()
        clasificacion.loc[grupo.index] = "coincidencia_clara" if coincide else "ambiguo"
    return clasificacion


def limpiar_solicitudes(origen: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Devuelve solicitudes preparadas y un resumen agregado de su calidad."""
    texto = _preparar_texto(origen, COLUMNAS_SOLICITUDES).reset_index(drop=True)
    datos = texto.copy()
    fechas = ("fecha_registro", "primer_contacto")
    numeros = ("edad", "plan_de_interes", "monto_venta")
    for columna in fechas:
        datos[columna] = pd.to_datetime(texto[columna], format="%d/%m/%Y %H:%M", errors="coerce")
    for columna in numeros:
        datos[columna] = _convertir_numero(texto[columna])
    datos["canal"] = _normalizar_categoria(texto["canal"], CANALES)
    datos["estado"] = _normalizar_categoria(texto["estado"], ESTADOS)
    datos["resultado"] = _normalizar_categoria(texto["resultado"], RESULTADOS)

    digitos = texto["telefono"].str.replace(r"[-().\s]", "", regex=True)
    digitos = digitos.str.replace(r"^\+?52(?=[0-9]{10}$)", "", regex=True)
    datos["telefono_normalizado"] = digitos.where(digitos.str.fullmatch(r"[0-9]{10}"))
    datos["clasificacion_telefono"] = _clasificar_telefonos(datos)

    id_lead = datos["lead_id"]
    edad = datos["edad"]
    edad_atipica = edad.lt(18) | edad.gt(120) | edad.mod(1).ne(0)
    registro = datos["fecha_registro"]
    contacto = datos["primer_contacto"]
    venta = datos["resultado"].eq("venta")
    sin_contactar = datos["resultado"].eq("sin_contactar")
    monto = datos["monto_venta"]
    minutos = (contacto - registro).dt.total_seconds().div(60)
    telefonos_repetidos = {}
    for clase in ("coincidencia_clara", "ambiguo"):
        grupo = datos.loc[datos["clasificacion_telefono"].eq(clase), "telefono_normalizado"]
        telefonos_repetidos[clase] = {"telefonos": int(grupo.nunique()), "solicitudes": int(len(grupo))}

    calidad = _resumen_base(origen, texto)
    calidad.update({
        "fechas_invalidas": _resumen_conversiones(texto, datos, fechas),
        "numeros_invalidos": _resumen_conversiones(texto, datos, numeros),
        "categorias_fuera_catalogo": {
            columna: int((datos[columna].notna() & ~datos[columna].isin(catalogo)).sum())
            for columna, catalogo in (("canal", CANALES), ("estado", ESTADOS), ("resultado", RESULTADOS))
        },
        "filas_con_id_repetido": int((id_lead.notna() & id_lead.duplicated(keep=False)).sum()),
        "edades_atipicas": int(edad_atipica.sum()),
        "telefonos_invalidos": int((texto["telefono"].notna() & datos["telefono_normalizado"].isna()).sum()),
        "telefonos_repetidos": telefonos_repetidos,
        "rango_registros": _rango_fechas(registro),
        "rango_primer_contacto": _rango_fechas(contacto),
        "rango_minutos_hasta_contacto": (
            [float(minutos.min()), float(minutos.max())] if minutos.notna().any() else None
        ),
        "contactos_anteriores_al_registro": int(contacto.lt(registro).sum()),
        "sin_contactar_con_asesor_o_fecha": int(
            (sin_contactar & (datos["asesor"].notna() | contacto.notna())).sum()
        ),
        "otros_resultados_sin_asesor_o_fecha": int(
            (~sin_contactar & (datos["asesor"].isna() | contacto.isna())).sum()
        ),
        "ventas_sin_monto": int((venta & monto.isna()).sum()),
        "ventas_con_monto_cero": int((venta & monto.eq(0)).sum()),
        "montos_negativos": int(monto.lt(0).sum()),
        "montos_con_resultado_distinto_de_venta": int((~venta & monto.notna()).sum()),
    })
    return datos, calidad


def limpiar_gasto(origen: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Devuelve el gasto diario preparado y sus comprobaciones básicas."""
    texto = _preparar_texto(origen, COLUMNAS_GASTO)
    datos = texto.copy()
    datos["fecha"] = pd.to_datetime(texto["fecha"], format="%Y-%m-%d", errors="coerce")
    datos["canal"] = _normalizar_categoria(texto["canal"], CANALES)
    datos["gasto_mxn"] = _convertir_numero(texto["gasto_mxn"])

    claves = ["fecha", "canal"]
    claves_validas = datos.dropna(subset=claves)
    calidad = _resumen_base(origen, texto)
    calidad.update({
        "fechas_invalidas": _resumen_conversiones(texto, datos, ("fecha",)),
        "numeros_invalidos": _resumen_conversiones(texto, datos, ("gasto_mxn",)),
        "canales_fuera_catalogo": int((datos["canal"].notna() & ~datos["canal"].isin(CANALES)).sum()),
        "filas_con_fecha_y_canal_repetidos": int(claves_validas.duplicated(claves, keep=False).sum()),
        "gastos_negativos": int(datos["gasto_mxn"].lt(0).sum()),
        "rango_fechas": _rango_fechas(datos["fecha"]),
    })
    return datos, calidad


def resumir_conversion(solicitudes: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Cuenta solicitudes por resultado y calcula ventas sobre todas las solicitudes."""
    canal = solicitudes["canal"].fillna("(sin canal)")
    resultado = solicitudes["resultado"].fillna("(sin resultado)")
    conteos = pd.crosstab(canal, resultado).reindex(
        columns=list(dict.fromkeys([*RESULTADOS, *resultado.unique()])), fill_value=0
    )
    por_canal = conteos.assign(solicitudes=conteos.sum(axis=1))
    por_canal["conversion_pct"] = (100 * por_canal["venta"] / por_canal["solicitudes"]).round(2)

    total = len(solicitudes)
    ventas = int(conteos["venta"].sum())
    general = {
        "solicitudes": total,
        "por_resultado": conteos.sum().to_dict(),
        "conversion_pct": round(100 * ventas / total, 2) if total else None,
    }
    return general, por_canal


def generar_resumen(ruta_solicitudes: str | Path, ruta_gasto: str | Path) -> dict:
    """Carga ambos CSV y genera un informe que solo contiene datos agregados."""
    solicitudes, calidad_solicitudes = limpiar_solicitudes(leer_csv(ruta_solicitudes))
    gasto, calidad_gasto = limpiar_gasto(leer_csv(ruta_gasto))
    general, por_canal = resumir_conversion(solicitudes)
    canales_gasto = gasto["canal"].dropna()
    dias_gasto = gasto["fecha"].dropna()
    claves_gasto = pd.MultiIndex.from_frame(gasto[["fecha", "canal"]].dropna().drop_duplicates())
    fechas_registro = solicitudes["fecha_registro"].dt.normalize()
    claves_registro = pd.MultiIndex.from_arrays([fechas_registro, solicitudes["canal"]])
    canales_comunes = solicitudes["canal"].isin(canales_gasto)
    return {
        "calidad_solicitudes": calidad_solicitudes,
        "calidad_gasto": calidad_gasto,
        "cobertura_gasto": {
            "canales_de_solicitudes_sin_gasto_registrado": sorted(
                solicitudes.loc[~canales_comunes, "canal"].dropna().unique()
            ),
            "solicitudes_con_fecha_fuera_de_los_dias_de_gasto": int(
                (fechas_registro.notna() & ~fechas_registro.isin(dias_gasto)).sum()
            ),
            "solicitudes_en_canales_con_gasto_sin_fila_para_su_fecha": int(
                (canales_comunes & fechas_registro.notna() & ~claves_registro.isin(claves_gasto)).sum()
            ),
        },
        "conversion_general": general,
        "conversion_por_canal": por_canal.reset_index(names="canal").to_dict(orient="records"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solicitudes", type=Path, help="Ruta a leads_ficticios.csv")
    parser.add_argument("gasto", type=Path, help="Ruta a gasto_por_canal.csv")
    args = parser.parse_args()
    try:
        resumen = generar_resumen(args.solicitudes, args.gasto)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error al preparar los datos: {error}\n")
    print(json.dumps(resumen, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
