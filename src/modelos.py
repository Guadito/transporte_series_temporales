"""Tests y modelos reutilizables. ADF y Granger vienen del notebook original (celda 29)."""
import warnings

import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller, grangercausalitytests


def test_adf(serie):
    """p-valor del test ADF (H0: la serie NO es estacionaria)."""
    return adfuller(serie.dropna(), autolag="AIC")[1]


def desestacionalizar_mes(serie: pd.Series) -> pd.Series:
    """Residuo de OLS contra dummies de mes (serie con índice mensual)."""
    d = pd.DataFrame({"y": serie, "mes": serie.index.month}).dropna()
    return smf.ols("y ~ C(mes)", data=d).fit().resid


def estacionarizar(datos: pd.DataFrame, alfa=0.05, verbose=True) -> pd.DataFrame:
    """Diferencia cada columna que no rechaza ADF a nivel `alfa`."""
    datos = datos.copy()
    for col in datos.columns:
        p = test_adf(datos[col])
        if p >= alfa:
            datos[col] = datos[col].diff()
            if verbose:
                print(f"ADF {col:<12} p = {p:.3f} NO estacionaria -> diferencia (p = {test_adf(datos[col]):.3f})")
        elif verbose:
            print(f"ADF {col:<12} p = {p:.3f} estacionaria")
    return datos.dropna()


def granger(datos, causa, efecto, max_lag):
    """p-valores del test de Granger (H0: `causa` NO ayuda a predecir `efecto`) por rezago."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = grangercausalitytests(datos[[efecto, causa]], maxlag=max_lag, verbose=False)
    return pd.Series({lag: r[0]["ssr_ftest"][1] for lag, r in res.items()}, name=f"{causa} -> {efecto}")


def rezagos_var(datos, max_lag=4):
    """Rezago sugerido por AIC en un VAR."""
    return VAR(datos).select_order(max_lag).aic


# ---------------------------------------------------------------------------
# H2: intervenciones con datos diarios
# ---------------------------------------------------------------------------

def perfil_estacional(semanal, desde="2023-01-02", hasta="2024-08-26"):
    """Perfil estacional por semana ISO del año: promedio de (log viajes − media del año).

    `semanal`: Serie indexada por semana (lunes) con viajes por día hábil. Se estima en un
    período en que todos los grupos pagaban lo mismo (por defecto 2023 – agosto 2024, antes
    del fin de la Red SUBE), así que no incluye efectos de tarifas diferenciadas.
    """
    import numpy as np

    s = np.log(semanal.loc[desde:hasta].dropna())
    anio = s.index.year
    dev = s - s.groupby(anio).transform("mean")
    woy = s.index.isocalendar().week.clip(upper=52).values
    return dev.groupby(woy).mean()


def desestacionalizar_diario(log_diario, perfil):
    """Resta a una serie diaria (log) el perfil de su semana ISO del año."""
    woy = log_diario.index.isocalendar().week.clip(upper=52).values
    return log_diario - perfil.reindex(woy).values


def efecto_causal_impact(y, X, fecha, semilla=0):
    """CausalImpact sobre series en log (días consecutivos o días hábiles, índice entero).

    Devuelve el efecto promedio en log-puntos (≈ % para efectos chicos) con IC 95% y p-valor.
    """
    import warnings

    from causalimpact import CausalImpact

    datos = pd.concat([y.rename("y"), X], axis=1).dropna()
    pre = int((datos.index < fecha).sum())
    if pre < 5 or pre == len(datos):
        return None
    datos_i = datos.reset_index(drop=True)
    # La inferencia de tfcausalimpact es estocástica (inferencia variacional + muestreo):
    # se fija la semilla para que los resultados sean reproducibles.
    import numpy as np
    import tensorflow as tf

    np.random.seed(semilla)
    tf.random.set_seed(semilla)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ci = CausalImpact(datos_i, [0, pre - 1], [pre, len(datos_i) - 1])
    s = ci.summary_data
    return {"efecto": s.loc["abs_effect", "average"], "ci_inf": s.loc["abs_effect_lower", "average"],
            "ci_sup": s.loc["abs_effect_upper", "average"], "p": float(ci.p_value),
            "n_pre": pre, "n_post": len(datos_i) - pre}


def efecto_causal_impact_semillas(y, X, fecha, semillas=range(6)):
    """Corre `efecto_causal_impact` con varias semillas y resume la variación entre corridas.

    tfcausalimpact es estocástico: fijar una sola semilla da un resultado reproducible pero
    arbitrario. Con varias semillas se reporta:
    - efecto, ci_inf, ci_sup, p: promedios entre semillas;
    - efecto_min, efecto_max, efecto_sd: dispersión del efecto puntual entre semillas;
    - semillas_signif: cuántas semillas dan p < 0,05.
    """
    import numpy as np

    corridas = [efecto_causal_impact(y, X, fecha, semilla=s) for s in semillas]
    corridas = [c for c in corridas if c is not None]
    if not corridas:
        return None
    d = pd.DataFrame(corridas)
    return {"efecto": d["efecto"].mean(), "ci_inf": d["ci_inf"].mean(), "ci_sup": d["ci_sup"].mean(),
            "p": d["p"].mean(), "efecto_min": d["efecto"].min(), "efecto_max": d["efecto"].max(),
            "efecto_sd": d["efecto"].std(), "semillas_signif": int((d["p"] < 0.05).sum()),
            "n_semillas": len(d), "n_pre": int(d["n_pre"].iloc[0]), "n_post": int(d["n_post"].iloc[0])}


def efecto_intervencion(y, fechas_escalon, exog_extra=None, orden=(1, 0, 0)):
    """Regresión con errores ARMA (SARIMAX) con un escalón en cada fecha.

    `y` diaria (puede tener NaN: el filtro de Kalman los saltea). Devuelve un dict por
    escalón con el coeficiente (log-puntos), IC 95% y p-valor.
    """
    import warnings

    from statsmodels.tsa.statespace.sarimax import SARIMAX

    ex = pd.DataFrame({f"escalon_{f:%Y-%m-%d}": (y.index >= f).astype(float) for f in fechas_escalon}, index=y.index)
    ex["const"] = 1.0
    if exog_extra is not None:
        ex = pd.concat([ex, exog_extra], axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = SARIMAX(y, exog=ex, order=orden).fit(disp=False)
    ci = r.conf_int()
    out = []
    for f in fechas_escalon:
        k = f"escalon_{f:%Y-%m-%d}"
        out.append({"fecha": f, "efecto": r.params[k], "ci_inf": ci.loc[k, 0], "ci_sup": ci.loc[k, 1],
                    "p": r.pvalues[k], "n": int(r.nobs)})
    return out
