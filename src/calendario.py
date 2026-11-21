"""Calendario: día de la semana, feriados, días hábiles y eventos (paros, cortes)."""
import holidays
import numpy as np
import pandas as pd

from rutas import REFERENCIAS


def calendario(inicio, fin) -> pd.DataFrame:
    """Una fila por día con: dia_semana (0=lunes), finde, feriado, nombre_feriado, habil.

    Los feriados salen de la librería `holidays` (Argentina), que incluye los feriados
    puente y los días no laborables con fines turísticos.
    """
    dias = pd.date_range(inicio, fin, freq="D")
    fer = holidays.Argentina(years=range(dias.min().year, dias.max().year + 1))
    cal = pd.DataFrame({"fecha": dias})
    cal["dia_semana"] = cal["fecha"].dt.weekday
    cal["finde"] = cal["dia_semana"] >= 5
    cal["nombre_feriado"] = cal["fecha"].map(lambda d: fer.get(d.date()))
    cal["feriado"] = cal["nombre_feriado"].notna()
    cal["habil"] = ~cal["finde"] & ~cal["feriado"]
    return cal


def leer_eventos() -> pd.DataFrame:
    """Eventos anotados a mano (data/referencias/eventos.csv): paros, cortes, etc."""
    return pd.read_csv(REFERENCIAS / "eventos.csv", parse_dates=["fecha"])


def detectar_atipicos(diario: pd.DataFrame, umbral=-0.35) -> pd.DataFrame:
    """Días con muchos menos viajes que lo esperable para ese tipo de día.

    `diario` tiene columnas fecha, total, dia_semana, feriado. Lo esperable es la mediana
    de los viajes del mismo día de la semana en una ventana de ±5 semanas (sin feriados).
    Devuelve los días con desvío logarítmico menor a `umbral` (≈ -30%) que no son feriado:
    candidatos a paro, corte o problema de datos.
    """
    d = diario.sort_values("fecha").copy()
    d["log_total"] = np.log(d["total"].clip(lower=1))
    base = d["log_total"].where(~d["feriado"])
    esperado = (
        base.groupby(d["dia_semana"])
        .transform(lambda s: s.rolling(11, center=True, min_periods=5).median())
    )
    d["desvio_log"] = d["log_total"] - esperado
    return d[(d["desvio_log"] < umbral) & ~d["feriado"]][["fecha", "dia_semana", "total", "desvio_log"]]
