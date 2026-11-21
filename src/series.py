"""Agregaciones temporales: diaria por grupo/cordón y mensual (total y por día hábil)."""
import pandas as pd

INICIO = pd.Timestamp("2022-01-01")


def ultimo_mes_completo(fechas: pd.Series) -> pd.Timestamp:
    """Primer día del último mes completo (si el último día con datos no es fin de mes,
    ese mes queda afuera)."""
    ultimo = fechas.max()
    return (ultimo + pd.Timedelta(days=1)).to_period("M").to_timestamp() - pd.DateOffset(months=1)


def mensual(df, por=None, ipc=None, inicio=INICIO, fin=None):
    """Total mensual de CANTIDAD (opcionalmente por las columnas `por`), con variación
    mensual e interanual en % y, si se pasa, el IPC del mes.

    Versión del notebook original (notebooks/archivo). Pasarle datos que incluyan el año
    anterior a `inicio`, para que las variaciones del primer año tengan base.
    """
    por = por or []
    fin = fin if fin is not None else ultimo_mes_completo(df["DIA_TRANSPORTE"])
    out = (
        df.groupby([pd.Grouper(key="DIA_TRANSPORTE", freq="MS")] + por)["CANTIDAD"].sum()
        .reset_index()
        .rename(columns={"DIA_TRANSPORTE": "periodo"})
        .sort_values(por + ["periodo"])
    )
    g = out.groupby(por)["CANTIDAD"] if por else out["CANTIDAD"]
    out["var_mensual"] = g.pct_change(1) * 100
    out["var_interanual"] = g.pct_change(12) * 100
    out = out[out["periodo"].between(inicio, fin)]
    if ipc is not None:
        out = out.merge(ipc, left_on="periodo", right_index=True, how="left")
    return out.reset_index(drop=True)


def mensual_por_dia_habil(diario, por=None, excluir_atipicos=True):
    """Promedio de viajes por día hábil en cada mes.

    Resuelve el "problema 3" del notebook original: el total del mes depende de cuántos
    días hábiles tiene; el promedio por día hábil no.

    `diario` tiene: fecha, viajes, habil, atipico (bool) y las columnas de `por`.
    Devuelve: periodo, [por], viajes_mes (total), dias_habiles, viajes_dh.
    """
    por = por or []
    d = diario.assign(periodo=diario["fecha"].dt.to_period("M").dt.to_timestamp())
    total = d.groupby(["periodo"] + por)["viajes"].sum().rename("viajes_mes")
    usar = d["habil"] & (~d["atipico"] if excluir_atipicos else True)
    h = d[usar].groupby(["periodo"] + por).agg(viajes_habiles=("viajes", "sum"), dias_habiles=("fecha", "nunique"))
    out = pd.concat([total, h], axis=1).reset_index()
    out["viajes_dh"] = out["viajes_habiles"] / out["dias_habiles"]
    return out.drop(columns="viajes_habiles")


def inicio_semana(fechas: pd.Series) -> pd.Series:
    """Lunes de la semana de cada fecha (semanas de lunes a domingo)."""
    return (fechas - pd.to_timedelta(fechas.dt.weekday, unit="D")).dt.normalize()


def semanal_por_dia_habil(diario, por=None, excluir_atipicos=True):
    """Igual que `mensual_por_dia_habil` pero por semana (lunes a domingo).

    Devuelve: semana (lunes), [por], viajes_semana, dias (con datos), dias_habiles, viajes_dh.
    Las semanas incompletas (menos de 7 días con datos, al principio o al final de la
    serie) se descartan. Si una semana no tiene días hábiles válidos, viajes_dh queda NaN.
    """
    por = por or []
    d = diario.assign(semana=inicio_semana(diario["fecha"]))
    total = d.groupby(["semana"] + por).agg(viajes_semana=("viajes", "sum"), dias=("fecha", "nunique"))
    usar = d["habil"] & (~d["atipico"] if excluir_atipicos else True)
    h = d[usar].groupby(["semana"] + por).agg(viajes_habiles=("viajes", "sum"), dias_habiles=("fecha", "nunique"))
    out = total.join(h, how="left").reset_index()
    out = out[out["dias"] == 7]
    out["dias_habiles"] = out["dias_habiles"].fillna(0).astype(int)
    out["viajes_dh"] = out["viajes_habiles"] / out["dias_habiles"].where(out["dias_habiles"] > 0)
    return out.drop(columns="viajes_habiles").reset_index(drop=True)


def tarifa_diaria(tarifas: pd.DataFrame, inicio, fin) -> pd.DataFrame:
    """Boleto mínimo vigente cada día para cada grupo tarifario (fecha × grupo).

    `tarifas` tiene fecha_vigencia, grupo_tarifario, boleto_minimo (ver carga.leer_tarifas).
    Cada valor rige desde su fecha_vigencia hasta el día anterior al siguiente cambio.
    """
    dias = pd.date_range(inicio, fin, freq="D")
    out = []
    for g, t in tarifas.groupby("grupo_tarifario"):
        s = t.set_index("fecha_vigencia")["boleto_minimo"].sort_index()
        s = s.reindex(s.index.union(dias)).ffill().reindex(dias)
        out.append(pd.DataFrame({"fecha": dias, "grupo_tarifario": g, "boleto": s.values}))
    return pd.concat(out, ignore_index=True)


def eventos_tarifa(tarifas: pd.DataFrame) -> pd.DataFrame:
    """Un evento por fecha con cambio de tarifa: % de aumento de cada grupo y qué grupos
    cambiaron ese día (para elegir tratados y controles en los análisis de intervención)."""
    t = tarifas.sort_values(["grupo_tarifario", "fecha_vigencia"]).copy()
    t["var_%"] = 100 * t.groupby("grupo_tarifario")["boleto_minimo"].pct_change()
    t = t.dropna(subset=["var_%"])
    ev = t.pivot_table(index="fecha_vigencia", columns="grupo_tarifario", values="var_%")
    ev.columns = [f"var_{c}" for c in ev.columns]
    ev["grupos_que_suben"] = t.groupby("fecha_vigencia")["grupo_tarifario"].apply(lambda s: ",".join(sorted(s)))
    estado = t.groupby("fecha_vigencia")["estado"].agg(
        lambda s: "verificado" if s.isin(["verificado", "aceptado"]).all() else "revisar")
    ev["estado"] = estado
    return ev.reset_index().rename(columns={"fecha_vigencia": "fecha"})
