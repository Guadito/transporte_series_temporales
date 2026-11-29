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
# Línea de base (notebook 05): series mensuales agregadas
# Vienen del notebook mensual de IPC y boleto (notebooks/archivo/analisis_transporte_ST.ipynb).
# ---------------------------------------------------------------------------

MESES_CRISIS = pd.date_range("2023-12-01", "2024-03-01", freq="MS")  # devaluación y salto del boleto


def descomponer(series, no_robustas=()):
    """STL (período 12) de cada serie del diccionario {nombre: serie mensual}.

    Por defecto es robusto: los meses extremos pesan poco y su salto va a los residuos.
    Las series en `no_robustas` se descomponen sin eso, para que un salto que se sostiene
    en el tiempo (ej. los aumentos de dic-2023 / feb-2024) quede en la tendencia.
    """
    from statsmodels.tsa.seasonal import STL

    return {nombre: STL(serie.dropna().sort_index(), period=12, robust=nombre not in no_robustas).fit()
            for nombre, serie in series.items()}


def graficar_stl(resultados, titulo, archivo=None):
    """Una fila por serie; columnas: original, tendencia, estacionalidad, residuos."""
    import matplotlib.pyplot as plt

    componentes = ["observed", "trend", "seasonal", "resid"]
    titulos = ["Serie original", "Tendencia", "Estacionalidad", "Residuos"]
    n = len(resultados)
    fig, axes = plt.subplots(nrows=n, ncols=4, figsize=(18, 3.25 * n), sharex="row")
    for i, (nombre, resultado) in enumerate(resultados.items()):
        for j, componente in enumerate(componentes):
            ax = axes[i, j]
            ax.plot(resultado.observed.index, getattr(resultado, componente))
            if i == 0:
                ax.set_title(titulos[j], fontsize=12, fontweight="bold")
            if j == 0:
                ax.set_ylabel(nombre, fontsize=10, fontweight="bold")
            ax.grid(alpha=0.2)
    fig.suptitle(titulo, fontsize=16, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    if archivo is not None:
        fig.savefig(archivo, dpi=150, bbox_inches="tight")
    return fig


def terminos(var, rezagos=3):
    """Nombres de las columnas de `var` en t, t−1, …, t−rezagos."""
    return [f"{var}_l{k}" for k in range(rezagos + 1)]


def armar_datos_efecto(viajes, precios, rezagos=3, meses_crisis=MESES_CRISIS):
    """Datos para los rezagos distribuidos.

    `viajes`: serie mensual de la variable dependiente (ritmo de los viajes sin estacionalidad).
    `precios`: DataFrame mensual con una columna por precio (ritmo). Los rezagos se toman de
    las series completas, así el primer mes no pierde su historia. Se descartan los meses en
    que falta algún dato, así todos los modelos se estiman sobre la misma muestra.
    Agrega una dummy por cada mes de `meses_crisis` (para el chequeo de robustez).
    """
    rez = pd.DataFrame({f"{v}_l{k}": precios[v].shift(k)
                        for v in precios.columns for k in range(rezagos + 1)})
    datos = viajes.rename("viajes").to_frame().join(rez).dropna()
    for fecha in meses_crisis:
        datos[f"crisis_{fecha:%Y%m}"] = (datos.index == fecha).astype(int)
    return datos


def estimar_efectos(datos, modelos, rezagos=3, controlar_crisis=False, hac=3):
    """Ajusta un OLS con rezagos distribuidos por cada modelo y arma la tabla comparativa.

    `modelos`: {nombre: [precios que entran]}, ej. {"Solo IPC": ["ipc"], ...}.
    `rezagos`: meses de historia del precio que entran al modelo (t, t−1, …, t−rezagos).
    `hac`: meses de autocorrelación de los errores que corrigen los errores HAC (Newey-West).
    Va aparte de `rezagos` y fijo, así todos los modelos se comparan con la misma corrección.
    Para cada precio de cada modelo:
    - efecto acumulado (suma de los β) y su p-valor;
    - efecto por 1 desvío estándar del precio (para comparar precios con variabilidad distinta);
    - p del test de Wald de que todos sus β son 0 ("aporta algo además del resto");
    - R² ajustado y AIC del modelo.
    """
    extra = [c for c in datos.columns if c.startswith("crisis_")] if controlar_crisis else []
    filas = []
    for nombre, variables in modelos.items():
        regresores = sum((terminos(v, rezagos) for v in variables), []) + extra
        m = smf.ols("viajes ~ " + " + ".join(regresores), data=datos).fit(
            cov_type="HAC", cov_kwds={"maxlags": hac})
        for v in variables:
            suma = m.t_test(" + ".join(terminos(v, rezagos)) + " = 0")
            conjunto = m.wald_test(", ".join(f"{t} = 0" for t in terminos(v, rezagos)), scalar=True)
            efecto = float(suma.effect[0])
            filas.append({
                "modelo": nombre,
                "precio": v,
                "efecto acumulado": efecto,
                "p (efecto acumulado)": float(suma.pvalue),
                "efecto por 1 desvío": efecto * datos[f"{v}_l0"].std(),
                "p (aporta algo, Wald)": float(conjunto.pvalue),
                "R² ajustado": m.rsquared_adj,
                "AIC": m.aic,
            })
    return pd.DataFrame(filas).set_index(["modelo", "precio"])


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


def panel_estable(diario_linea, ini, fin, umbral=0.98, min_activas=0.97):
    """log viajes diarios de un panel fijo de líneas, con índice diario continuo.

    Se quedan las líneas con viajes en al menos `umbral` de los días de [ini, fin], para que
    altas, bajas y huecos de datos no muevan la serie. Quedan NaN los días no hábiles, los
    atípicos y los días en que menos de `min_activas` de esas líneas tienen datos.
    Devuelve (serie, cantidad de líneas).
    """
    import numpy as np

    d = diario_linea[diario_linea["fecha"].between(ini, fin)]
    cob = d[d["viajes"] > 0].groupby("id_linea")["fecha"].nunique() / d["fecha"].nunique()
    lineas = cob[cob >= umbral].index
    d = d[d["id_linea"].isin(lineas)]
    s = d.groupby("fecha").agg(v=("viajes", "sum"), activas=("viajes", lambda x: (x > 0).sum()),
                               habil=("habil", "first"), atipico=("atipico", "first"))
    ok = s["habil"] & ~s["atipico"] & (s["activas"] >= min_activas * len(lineas))
    return np.log(s["v"]).where(ok).asfreq("D"), len(lineas)


def dlog_tarifa_diaria(tarifas, grupo, ini="2022-01-01", fin="2027-12-31"):
    """Δlog del boleto mínimo de `grupo`, día por día (0 los días sin cambio)."""
    import numpy as np

    t = tarifas[tarifas["grupo_tarifario"] == grupo].set_index("fecha_vigencia")["boleto_minimo"].sort_index()
    dias = pd.date_range(ini, fin, freq="D")
    p = t.reindex(t.index.union(dias)).ffill().reindex(dias)
    return np.log(p).diff().fillna(0.0)


def respuesta_geometrica(dlogp, vida_media):
    """Tarifa "percibida" con ajuste gradual: G_t = Σ_{s≤t} Δlog p_s · (1 − δ^(t−s+1)).

    δ = 0,5^(1/vida_media) (en días corridos): a los `vida_media` días de un aumento ya pesa
    la mitad. Con vida_media = 0 la respuesta es inmediata y G_t = log p_t − log p_0.
    Es el filtro ω/(1 − δB) de los modelos de intervención de Box y Tiao aplicado a Δlog p.
    """
    import numpy as np

    acumulado = dlogp.cumsum()
    if vida_media == 0:
        return acumulado
    delta = 0.5 ** (1 / vida_media)
    resto, a = np.empty(len(dlogp)), 0.0
    for i, x in enumerate(dlogp.to_numpy()):
        a = delta * (a + x)
        resto[i] = a
    return acumulado - pd.Series(resto, index=dlogp.index)


def ajustar_respuesta_gradual(y, regresor, vidas_medias, orden=(1, 0, 0)):
    """Intervención con escalón inmediato + ajuste gradual, por verosimilitud perfilada.

        y_t = c + ω0 · R_t(0) + ω1 · R_t(h) + u_t,   u_t ~ ARMA(`orden`)

    `regresor(h)` devuelve la Serie R(h) (p. ej. `respuesta_geometrica` o su diferencia
    interanual). ω0 es la elasticidad de impacto, ω0 + ω1 la de largo plazo y h la vida media
    del componente gradual. Para cada h de la grilla se estima un SARIMAX y se guarda su
    log-verosimilitud.

    Devuelve (perfil, solo_inmediato): `perfil` tiene una fila por h; `solo_inmediato` es el
    modelo sin componente gradual (ω1 = 0).
    """
    import warnings

    import numpy as np
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    r0 = regresor(0).reindex(y.index)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        base = SARIMAX(y, exog=pd.DataFrame({"x0": r0, "const": 1.0}), order=orden).fit(disp=False)
        filas = []
        for h in vidas_medias:
            ex = pd.DataFrame({"x0": r0, "xg": regresor(h).reindex(y.index), "const": 1.0})
            r = SARIMAX(y, exog=ex, order=orden).fit(disp=False)
            V = r.cov_params().loc[["x0", "xg"], ["x0", "xg"]].to_numpy()
            filas.append({"h": h, "w0": r.params["x0"], "w1": r.params["xg"], "se_w1": r.bse["xg"],
                          "total": r.params["x0"] + r.params["xg"], "se_total": np.sqrt(V.sum()),
                          "llf": r.llf})
    solo = {"w0": base.params["x0"], "se_w0": base.bse["x0"], "llf": base.llf, "n": int(base.nobs)}
    return pd.DataFrame(filas), solo


def fraccion_efecto(w0, w1, h, dias):
    """Fracción del efecto de largo plazo alcanzada `dias` días después del aumento."""
    import numpy as np

    dias = np.asarray(dias, dtype=float)
    return (w0 + w1 * (1 - 0.5 ** ((dias + 1) / h))) / (w0 + w1)


def dias_hasta(w0, w1, h, frac):
    """Días hasta alcanzar la fracción `frac` del efecto de largo plazo (0 si ya está en el impacto)."""
    import numpy as np

    dias = np.arange(0, 3 * 365)
    f = fraccion_efecto(w0, w1, h, dias)
    alcanzado = dias[f >= frac]
    return float(alcanzado[0]) if len(alcanzado) else np.nan


def resumir_respuesta_gradual(perfil, solo):
    """Resumen del perfil: vida media óptima, IC 95% por razón de verosimilitud, elasticidades,
    test del componente gradual y días hasta el 50% y el 90% del efecto total.

    El LR "gradual vs inmediato" es aproximado: bajo H0 (ω1 = 0) h no está identificado y la
    distribución no es una χ²(1) (problema de Davies). Como referencia: χ²(1) 3,84; χ²(2) 5,99.
    """
    b = perfil.loc[perfil["llf"].idxmax()]
    en_ic = perfil[perfil["llf"] >= b["llf"] - 1.92]
    t50 = [dias_hasta(r.w0, r.w1, r.h, 0.5) for r in en_ic.itertuples()]
    t90 = [dias_hasta(r.w0, r.w1, r.h, 0.9) for r in en_ic.itertuples()]
    return {"elas_solo_inmediato": solo["w0"], "elas_inm_ci_inf": solo["w0"] - 1.96 * solo["se_w0"],
            "elas_inm_ci_sup": solo["w0"] + 1.96 * solo["se_w0"], "vida_media": b["h"], "vida_media_ic_inf": en_ic["h"].min(),
            "vida_media_ic_sup": en_ic["h"].max(), "elas_impacto": b["w0"], "elas_largo_plazo": b["total"],
            "elas_lp_ci_inf": b["total"] - 1.96 * b["se_total"], "elas_lp_ci_sup": b["total"] + 1.96 * b["se_total"],
            "lr_gradual": 2 * (b["llf"] - solo["llf"]),
            "dias_50": dias_hasta(b["w0"], b["w1"], b["h"], 0.5), "dias_50_min": min(t50), "dias_50_max": max(t50),
            "dias_90": dias_hasta(b["w0"], b["w1"], b["h"], 0.9), "dias_90_min": min(t90), "dias_90_max": max(t90),
            "n": solo["n"]}


def estudio_evento_semanal(y, fecha, semana_min, semana_max, hac=5):
    """Efecto por semana relativa a `fecha` (semana k = días [fecha + 7k, fecha + 7k + 6]).

    MCO sobre los días con dato, con una dummy por semana entre `semana_min` y `semana_max`
    y errores HAC (Newey–West, `hac` rezagos) por la autocorrelación diaria. La referencia son
    los días anteriores a `semana_min`. (Con un SARIMAX y ~30 dummies la optimización no
    converge bien.) Devuelve semana, efecto, IC 95% y cantidad de días con dato.
    """
    import numpy as np
    import statsmodels.api as sm

    y = y.dropna()
    k = np.floor((y.index - fecha).days / 7).astype(int)
    cols = [f"s{j}" for j in range(semana_min, semana_max + 1)]
    X = pd.DataFrame({f"s{j}": (k == j).astype(float) for j in range(semana_min, semana_max + 1)}, index=y.index)
    r = sm.OLS(y, sm.add_constant(X)).fit(cov_type="HAC", cov_kwds={"maxlags": hac})
    ci = r.conf_int()
    return pd.DataFrame({"semana": range(semana_min, semana_max + 1), "efecto": r.params[cols].to_numpy(),
                         "ci_inf": ci.loc[cols, 0].to_numpy(), "ci_sup": ci.loc[cols, 1].to_numpy(),
                         "dias": X[cols].sum().astype(int).to_numpy()})


def rezagos_distribuidos_semanal(y_diaria, dx_diaria, max_rezago, ini, fin, hac=4):
    """Rezagos distribuidos semanales en primeras diferencias (sin imponer forma a la respuesta).

        Δy_w = c + Σ_{k=0..K} b_k · Δx_{w−k} + e_w     (errores HAC)

    `y_diaria` se promedia por semana y `dx_diaria` (Δlog tarifa) se suma. La respuesta
    acumulada a k semanas es b_0 + … + b_k. Trabajar en diferencias saca la tendencia común.
    """
    import numpy as np
    import statsmodels.api as sm

    y = y_diaria.resample("W-SUN").mean()
    dx = dx_diaria.resample("W-SUN").sum()
    cols = [f"L{k}" for k in range(max_rezago + 1)]
    X = pd.concat({c: dx.shift(k) for k, c in enumerate(cols)}, axis=1)
    d = pd.concat([y.diff().rename("dy"), X], axis=1).loc[ini:fin].dropna()
    r = sm.OLS(d["dy"], sm.add_constant(d[cols])).fit(cov_type="HAC", cov_kwds={"maxlags": hac})
    b, V = r.params[cols].to_numpy(), r.cov_params().loc[cols, cols].to_numpy()
    se = [np.sqrt(V[:k + 1, :k + 1].sum()) for k in range(max_rezago + 1)]
    acum = np.cumsum(b)
    return pd.DataFrame({"semana": range(max_rezago + 1), "acumulado": acum, "se": se,
                         "ci_inf": acum - 1.96 * np.array(se), "ci_sup": acum + 1.96 * np.array(se),
                         "n_semanas": int(r.nobs)})


def causal_impact_fechas(datos, fecha, semilla=0):
    """CausalImpact sobre `datos` (1ª columna = y, resto = covariables; índice de fechas con
    huecos, p. ej. sólo días hábiles). Devuelve (objeto CausalImpact, fechas de cada fila).

    El modelo trabaja con índice entero (días con dato consecutivos); las fechas se guardan
    aparte para graficar.
    """
    import warnings

    import numpy as np
    import tensorflow as tf
    from causalimpact import CausalImpact

    datos = datos.dropna()
    pre = int((datos.index < fecha).sum())
    np.random.seed(semilla)
    tf.random.set_seed(semilla)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ci = CausalImpact(datos.reset_index(drop=True), [0, pre - 1], [pre, len(datos) - 1])
    return ci, datos.index


def graficar_causal_impact(ci, fechas, fecha, titulo="", unidad="", axes=None):
    """Gráfico típico de CausalImpact en tres paneles, con fechas en el eje x:
    observado vs. contrafáctico, efecto puntual y efecto acumulado (IC 95%)."""
    import matplotlib.pyplot as plt
    import numpy as np

    inf = ci.inferences.set_index(fechas)
    y = pd.Series(ci.data.iloc[:, 0].to_numpy(), index=fechas)
    post = fechas >= fecha
    if axes is None:
        fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    banda = dict(color="tab:blue", alpha=0.25, lw=0)

    ax = axes[0]
    ax.plot(y.index, y, color="k", lw=1, label="observado")
    ax.plot(inf.index, inf["complete_preds_means"], color="tab:blue", ls="--", lw=1, label="contrafáctico")
    ax.fill_between(inf.index, inf["complete_preds_lower"], inf["complete_preds_upper"], **banda)
    ax.set_ylabel(f"original\n{unidad}"); ax.legend(fontsize=8, loc="lower left")

    ax = axes[1]
    ax.plot(inf.index, inf["point_effects_means"], color="tab:blue", ls="--", lw=1)
    ax.fill_between(inf.index, inf["point_effects_lower"], inf["point_effects_upper"], **banda)
    ax.set_ylabel(f"puntual\n{unidad}")

    ax = axes[2]
    acum = inf[["post_cum_effects_means", "post_cum_effects_lower", "post_cum_effects_upper"]].copy()
    acum[~post] = 0.0
    ax.plot(acum.index, acum["post_cum_effects_means"], color="tab:blue", ls="--", lw=1)
    ax.fill_between(acum.index, acum["post_cum_effects_lower"], acum["post_cum_effects_upper"], **banda)
    ax.set_ylabel(f"acumulado\n{unidad}")

    for ax in axes:
        ax.axvline(fecha, color="grey", ls="--"); ax.grid(alpha=0.3)
    for ax in axes[1:]:
        ax.axhline(0, color="grey", lw=0.8)
    axes[0].set_title(titulo)
    return axes


def efecto_intervencion(y, fechas_escalon, exog_extra=None, orden=(1, 0, 0), devolver_modelo=False):
    """Regresión con errores ARMA (SARIMAX) con un escalón en cada fecha.

    `y` diaria (puede tener NaN: el filtro de Kalman los saltea). Devuelve un dict por
    escalón con el coeficiente (log-puntos), IC 95% y p-valor. Con `devolver_modelo=True`
    devuelve además el resultado ajustado y la matriz de regresores: `(out, res, exog)`.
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
    return (out, r, ex) if devolver_modelo else out
