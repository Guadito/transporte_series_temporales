"""Lectura de los datos crudos: transacciones SUBE, IPC y tarifas."""
import pandas as pd

from rutas import TRANSACCIONES, RAW, REFERENCIAS


def leer_transacciones(solo_amba_colectivo=True):
    """Concatena todos los dat-ab-usos-AAAA.csv.

    Con `solo_amba_colectivo=True` (por defecto) se queda sólo con colectivos del AMBA,
    que es el universo del trabajo: el interior tiene otras tarifas, y trenes, subte y
    lanchas también.
    """
    archivos = sorted(TRANSACCIONES.glob("dat-ab-usos-*.csv"))
    df = pd.concat([pd.read_csv(a) for a in archivos], ignore_index=True)
    df["DIA_TRANSPORTE"] = pd.to_datetime(df["DIA_TRANSPORTE"])
    if solo_amba_colectivo:
        df = df[(df["AMBA"] == "SI") & (df["TIPO_TRANSPORTE"] == "COLECTIVO")]
    return df.reset_index(drop=True)


def leer_ipc():
    """IPC mensual (hoja IPC de Indices_aumento.xlsx), indexado por el primer día del mes.

    `Periodo` viene como número serial de Excel.
    """
    ipc = pd.read_excel(RAW / "Indices_aumento.xlsx", sheet_name="IPC")
    ipc["Periodo"] = pd.to_datetime(ipc["Periodo"], unit="D", origin="1899-12-30")
    return (
        ipc.rename(columns={
            "Periodo": "periodo",
            "Indice": "ipc_indice",
            "Var mensual %": "ipc_var_mensual",
            "Var interanual %": "ipc_var_interanual",
        })
        .set_index("periodo")
        .sort_index()
    )


def leer_tarifas():
    """Tabla validada de tarifas (data/referencias/tarifas_amba.csv): una fila por
    (fecha_vigencia, grupo_tarifario) con el boleto mínimo que rige desde ese día."""
    t = pd.read_csv(REFERENCIAS / "tarifas_amba.csv", parse_dates=["fecha_vigencia"])
    return t.sort_values(["grupo_tarifario", "fecha_vigencia"]).reset_index(drop=True)


def leer_ipc_regional(region="GBA", apertura="Nivel general"):
    """IPC del INDEC por región (data/raw/indec_ipc_aperturas.xls, hoja de índices,
    base dic-2016 = 100). Devuelve una serie mensual indexada por el primer día del mes.

    Fuente: https://www.indec.gob.ar/ftp/cuadros/economia/sh_ipc_aperturas.xls
    """
    hoja = pd.read_excel(RAW / "indec_ipc_aperturas.xls", sheet_name="Índices aperturas", header=None)
    col0 = hoja[0].astype(str).str.strip()
    fila_region = col0[col0 == f"Región {region}"].index[0]
    fechas = pd.to_datetime(hoja.loc[fila_region, 1:], errors="coerce")
    siguientes = col0.loc[fila_region + 1:]
    fila = siguientes[siguientes == apertura].index[0]
    serie = pd.Series(pd.to_numeric(hoja.loc[fila, 1:], errors="coerce").values, index=fechas.values,
                      name=f"ipc_{region.lower()}")
    serie = serie[serie.index.notna()].dropna()
    # El archivo trae algún encabezado mal cargado (p. ej. "2026-03-26"): se lleva al día 1
    serie.index = pd.DatetimeIndex(serie.index).to_period("M").to_timestamp().rename("periodo")
    assert not serie.index.duplicated().any(), "meses duplicados en el IPC del INDEC"
    return serie
