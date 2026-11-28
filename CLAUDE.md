# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este repo

Trabajo práctico de Series Temporales (Maestría, FCEN-UBA): efecto de las tarifas de colectivo sobre la demanda en el AMBA, con transacciones SUBE diarias. El trabajo se centra en **H2**: análisis de intervención y CausalImpact sobre aumentos puntuales (comunes de 2024 y por grupo tarifario de 2025–2026).

H1 (panel de líneas con efectos fijos sobre el desdoblamiento tarifario) se descartó y se sacó del repo (notebook 05, `resultados/h1_*`, funciones de panel en `src/modelos.py`, `linearmodels`). Está en el historial de git si hace falta. El nombre "H2" se mantiene.

El código, los comentarios y los nombres de variables están en español; mantener esa convención.

## Entorno y ejecución

```bash
python3 -m venv .venv && source .venv/bin/activate   # venv/ y .venv/ están en .gitignore
pip install -r requirements.txt
cd notebooks && for nb in 0*.ipynb; do jupyter nbconvert --to notebook --execute --inplace "$nb"; done
```

- `pandas` está fijado en 2.2.3 porque `tfcausalimpact==0.0.19` exige `pandas<=2.2.3`.
- `requirements.txt` sale de un `pip freeze`. `pywin32` y `pywinpty` llevan el marcador `sys_platform == "win32"`.
- Los notebooks se ejecutan con el directorio de trabajo en `notebooks/`. La primera celda agrega `../src` al `sys.path`. Las rutas de datos se toman de `src/rutas.py`, nunca relativas al notebook.
- Los notebooks se generan a mano o con scripts, pero el `.ipynb` es la fuente de verdad.

## Flujo de datos

Cada notebook lee lo que guardó el anterior en `data/processed/` (en `.gitignore`):

1. `01_preprocesamiento`:
   - filtra `AMBA == "SI"` y `TIPO_TRANSPORTE == "COLECTIVO"`;
   - genera `id_linea` (`src/lineas.py`) y le agrega el calendario y los días atípicos;
   - salida: `diario_linea.parquet` (fecha × línea).
2. `02_clasificacion_lineas`: asigna grupo tarifario y cordón a cada línea, y guarda:
   - `data/referencias/lineas_clasificacion.csv`;
   - `diario_grupo_cordon.parquet`;
   - `mensual_grupo_cordon.parquet`;
   - `mensual_linea.parquet` (con `viajes_dh`, el promedio por día hábil sin días atípicos).
3. `03_tarifas_y_macro`: arma la tarifa diaria y mensual por grupo a partir de `data/referencias/tarifas_amba.csv`, más la tarifa real (IPC GBA del INDEC, `src/carga.leer_ipc_regional`) y los eventos de aumento. Salidas: `tarifas_diarias.parquet`, `tarifas_mensuales.parquet`, `eventos_tarifa.parquet`.
   El 02 también guarda `semanal_linea.parquet` y `semanal_grupo_cordon.parquet` (semanas lunes–domingo), y el 03 guarda `tarifas_semanales.parquet`. Criterio acordado con las autoras: si hay un aumento en la semana, la semana completa toma la tarifa nueva (`boleto` = valor del último día; `boleto_promedio` queda para robustez).
4. `04_exploratorio`, `05_linea_base`, `06_intervenciones` y `07_conclusiones`. Escriben tablas en `resultados/` y gráficos en `figuras/`.
   - `05_linea_base` es la versión, sobre los datos del pipeline, del notebook mensual de `archivo/`. Recorre STL → Granger → rezagos distribuidos con y sin dummies de la crisis, y no tiene la interanual. Decisiones acordadas con Guada:
     - serie agregada del AMBA, sin abrir por grupo ni por cordón;
     - viajes = suma de `viajes_dh`;
     - es una línea base y tiene que ser **simple**: solo dos series, `viajes_dh` y `boleto` en pesos (promedio simple de los 3 grupos de `tarifas_mensuales`). Sin IPC ni boleto real;
     - variaciones en **% simple** (`pct_change × 100`), con sufijo `_var_mensual` (no usar "ritmo" en el 05);
     - Granger solo boleto → viajes;
     - rezagos distribuidos **sin rezago fijo**: una sola tabla con 0 a 6 meses, todos sobre la misma muestra (desde 2022-08), con columnas "sin dummies" / "con dummies" arriba y efecto acumulado, p, R² aj. y AIC abajo.

     Resultado (28/11/2026): sin dummies el efecto acumulado da entre −0,035 y −0,059 (p < 0,001) con cualquier rezago; con dummies de dic-2023 a mar-2024 nunca es significativo (p ≥ 0,36). Errores HAC con 3 meses fijos (parámetro `hac` de `estimar_efectos`, aparte de `rezagos`). Con el boleto deflactado la conclusión es la misma, y está anotado como precaución.
   - `06_intervenciones` (sección A.2) estima **cuánto tarda el abandono** en los aumentos comunes de enero y febrero 2024. Usa estudio de evento semanal, un modelo de respuesta inmediata (escalón con una elasticidad) como referencia y CausalImpact en niveles con el año anterior como covariable (6/2 con post corto al 27/3 y largo al 31/5; 15/1 al 5/2). Resultado: la caída es inmediata (desde el 6/2) y no se profundiza; elasticidad total ≈ −0,10. El 12/8/2024 se excluye porque la base de agosto 2023 no sirve de contrafáctico. El 06b se unió al 06 y se sacaron las celdas de escalón + ajuste gradual y de grupos de esa parte; `rezagos_resumen.csv`, `rezagos_placebo.csv` y `rezagos_distribuidos_grupos.csv` son salidas de esa versión anterior.
   - **Granularidad:** el análisis de aumentos es **diario**, con robustez semanal.
   - **Elasticidades:** en los aumentos por grupo es **relativa** (propia − cruzada, tratado frente a control); en los comunes de 2024 es **total**.
   - **CausalImpact:** `efecto_causal_impact` fija una semilla. tfcausalimpact es estocástico y, sin semilla, los resultados cambian entre corridas.

## Detalles que no son obvios

- **`id_linea`:**
  - nacionales, CABA y provinciales usan el número (`L60`);
  - las municipales usan partido + número (`M-MORENO-501`), porque cada partido numera sus líneas por su cuenta;
  - el campo `LINEA` original cambia de formato y de nombre con el tiempo.
- **Transferencia a CABA:** el 2025-01-20, 31 líneas pasaron de `NACIONAL` a `C.A.B.A`. El grupo tarifario usa la jurisdicción vigente desde 2025 para todo el período, así que esas líneas son `CABA` también antes de 2025. Hasta 2025-02 pagaban el boleto nacional, y la tabla de tarifas lo refleja.
- **`JURISDICCION` NaN** en el CSV crudo corresponde al subte, que queda afuera por el filtro de colectivos.
- **IPC:**
  - `Indices_aumento.xlsx` (hoja `IPC`, nacional) termina en 2026-09 y trae `Periodo` como serial de Excel (`origin="1899-12-30"`);
  - `indec_ipc_aperturas.xls` llega hasta 2026-10, pero tiene un encabezado mal cargado (`2026-03-26`). El lector normaliza las fechas al día 1.
- **Polígonos de partidos:** vienen de `mgaitan/departamentos_argentina`, derivado del IGN, porque el WFS del IGN no respondía. CABA se arma uniendo las comunas de BA Data.
- **CSV con `;`:** `ipc_transformado.csv` usa `;` como separador y coma decimal. Los CSV de transacciones usan `,`.
- **Archivo:** `notebooks/archivo/` tiene el notebook mensual de IPC y boleto (ver abajo) y el ejemplo de CausalImpact con datos simulados (`TimeSeries_causality.ipynb`, no se modifica).
- **Recorridos (`data/raw/geo/lineas-*/`):** no se versionan (están en `.gitignore`). `src/lineas.py` los necesita para asignar cordones en el notebook 02, así que cada una los copia a mano. Los polígonos de `data/raw/geo/partidos/` sí están en el repo.

## Notebook mensual de IPC y boleto (`notebooks/archivo/analisis_transporte_ST.ipynb`)

Lo trabaja Guada; sigue activo aunque esté en `archivo/`. Todavía usa rutas viejas, relativas a la raíz (`Transacciones diarias/`, `Indices_aumento.xlsx`, `boleto_minimo_2021_2026.xlsx`); los archivos ahora están en `data/raw/`, así que hay que actualizar esas rutas (idealmente con `src/rutas.py`) antes de volver a correrlo.

Las celdas dependen unas de otras en orden (variables globales), así que hay que ejecutarlas de arriba hacia abajo.

1. **Transacciones**: concatena todos los `Transacciones diarias/dat-ab-usos-AAAA.csv` (2020–2026) en `df_final`. Columnas clave: `DIA_TRANSPORTE`, `LINEA`, `JURISDICCION` (NACIONAL / PROVINCIAL / MUNICIPAL / C.A.B.A.), `CANTIDAD`, `DATO_PRELIMINAR`.
2. **IPC**: lee la hoja `IPC` de `Indices_aumento.xlsx`. `Periodo` viene como número serial de Excel y se convierte con `origin="1899-12-30"`. Resultado: `ipc` indexado por `periodo` (primer día de mes), con `ipc_indice`, `ipc_var_mensual` e `ipc_var_interanual`.
3. **Boleto mínimo**: lee `boleto_minimo_2021_2026.xlsx` (una hoja). Las columnas del Excel (`Año`, `Mes`, `CABA (Líneas 1-199)`, `PBA (Líneas 200+)`, `Nacional (AMBA)`, `Esquema Tarifario`, `Promedio`) se renombran al cargar a `anio`, `mes`, `caba_lineas_1_199`, `pba_lineas_200_mas`, `nacional_amba`, `esquema_tarifario`. Con `con_variaciones()` se arman:
   - `boleto_general`: el **promedio** de las tres tarifas, con `boleto`, `boleto_var_mensual`, `boleto_var_interanual`;
   - `boleto_jur`: la tarifa propia de cada jurisdicción (C.A.B.A. → CABA; PROVINCIAL y **MUNICIPAL → PBA**, porque las municipales están en provincia; NACIONAL → nacional).
   - 2021 está solo como base de comparación para 2022. Los últimos meses de 2026 son proyectados (`esquema_tarifario`); quedan afuera por el corte en `FIN`.
4. **Agregación mensual**: la función `mensual(df, por=None)` es el núcleo:
   - suma `CANTIDAD` por mes (`freq="MS"`) y calcula `var_mensual` y `var_interanual` en % (×100, misma escala que el IPC);
   - recorta a `INICIO` = 2022-01 y `FIN` = último mes completo (hoy 2026-10; un mes parcial al final queda afuera);
   - une el IPC y el boleto del mes (si `por` incluye `JURISDICCION`, el boleto de cada jurisdicción).

   **Siempre se le pasa `df_final`, que incluye 2021**, para que 2022 tenga base de comparación; 2021 se descarta después (año atípico por la pandemia). No pasarle `df_22_26`.
5. Datasets derivados: `df_mes_general` y `df_mes_jurisdiccion` (`por=["JURISDICCION"]`). **La línea 60 se sacó de este análisis** (ya no existen `df_mes_linea_60` ni `filtrar_linea_60`).
6. **Análisis** (en este orden en la notebook):
   - **STL** (`descomponer` + `graficar_stl`): una figura de 6 filas, primero niveles (transacciones, índice IPC, boleto $) y después ritmos (variaciones mensuales). Las series de transporte van con `robust=True`; las de **precios (IPC y boleto) con `robust=False`** (ver decisiones).
   - Gráfico de variación interanual con transacciones, IPC y boleto juntos; scatter IPC vs transacciones.
   - **Granger** (`preparar_series` → `granger` → `analizar_causalidad(df_mes, nombre, col, alias)`): solo dirección **precio → transacciones** y solo el **total** (`df_mes_general`), una vez para el IPC y otra para el boleto. A la variación mensual de transacciones se le saca la estacionalidad (residuo de OLS contra dummies de mes); si el ADF no rechaza a α=0.05 se usa la serie diferenciada.
   - **Efecto con rezagos distribuidos** (`armar_datos_efecto`, `estimar_efectos`): OLS de transacciones (var. mensual sin estacionalidad) contra el ritmo del IPC y/o del boleto en t…t−3, errores HAC. Modelos solo IPC / solo boleto / ambos; chequeo de robustez con dummies para dic-2023 a mar-2024 (`MESES_CRISIS`).
   - **Efecto en variación interanual** (`datos_anual`, `estimar_interanual`): log-variaciones interanuales (`100·log(1+var/100)`), β = elasticidad, errores HAC con 12 rezagos. Incluye `boleto_real` = log-var. boleto − log-var. IPC. Se estima con todo el período y **desde 2023**.

En el notebook (celda "Problema 1/2/3") están anotados los problemas metodológicos que guían el análisis: tendencia permanente del IPC (riesgo de correlación espuria; el IPC funciona como aproximación al salario real), estacionalidad compartida, y que los viajes son un flujo (dependen de la cantidad de días del mes) mientras que el IPC es un precio.

### Vocabulario del análisis

Lo usamos en comentarios, mensajes y conclusiones; mantenerlo:

- **Nivel**: el valor de la serie (índice IPC, boleto en $, cantidad de transacciones).
- **Ritmo**: la variación mensual (ej. inflación 3,88% → 4,69%).
- **Aceleración**: la diferencia del ritmo de un mes al otro (+0,81 puntos). Es lo que entra al Granger cuando el ritmo no pasa el ADF; el mensaje de la notebook lo dice así.
- **Boleto real**: cuánto se encareció el boleto **por encima** de la inflación.

### Decisiones metodológicas tomadas (no revertir sin consultar)

1. **STL no robusto para los precios.** Con `robust=True` el salto de dic-2023 a feb-2024 (boleto promedio de $52,96 a $76,92 a $270; +251% en feb-2024) recibía peso 0 y se iba entero a los residuos (tendencia del ritmo del boleto ~5%). Pero ese aumento no es una anomalía: su efecto sobre el uso del transporte dura varios meses, así que debe verse en la tendencia (con `robust=False`, pico ~25%). Efectos colaterales: parte del salto aparece como **estacionalidad** del boleto en ene/feb (con 5 años, un salto puede "inventar" estacionalidad: no interpretarla sin revisar), y la tendencia empieza a subir a mediados de 2023 por el suavizado de ventana centrada (no es un efecto anticipado).
2. **La variable dependiente es siempre el transporte.** "Transacciones → IPC/boleto" no tiene sentido económico y se eliminó del Granger. (Cuando se testeaba daba significativo, p = 0,019, señal de un factor común: la crisis de fines de 2023.)
3. **Sin separar por jurisdicción** en los tests: con el IPC daba igual en todas (es único) y se decidió trabajar solo con el total.
4. **IPC en ritmo (no aceleración) en los modelos de efecto**, para que IPC y boleto estén en la misma escala y se puedan comparar, aunque el ADF no lo dé estacionario.
5. **Para comparar IPC vs boleto**: efecto por 1 desvío estándar (el boleto varía mucho más: desvío ~35 vs ~5 p.p. en ritmo), test de Wald de "aporta además del otro", R² ajustado y AIC.
6. **La interanual hay que leerla desde 2023**: la de 2022 compara contra 2021 (pandemia); las transacciones suben +38% por la recuperación con el boleto congelado, lo que solo ya fabrica una correlación negativa.

### Resultados obtenidos (corrida del 21/11/2026, período 2022-01 a 2026-10)

- **Granger (precio → transacciones, total)**: IPC (aceleración) p = 0,017 / 0,017 / 0,002 / 0,001 en rezagos 1–4 (VAR sugiere 3); boleto (ritmo) p < 0,001 en todos (VAR sugiere 2). Ambos *anticipan* a las transacciones; Granger no da signo ni tamaño.
- **Rezagos distribuidos (mensual)**: solo boleto → efecto acumulado −0,046 por p.p. (p < 0,001; −1,6 p.p. por desvío; R² aj. 0,11); solo IPC → −0,09, no significativo (p = 0,43). **Con dummies de la crisis el efecto del boleto desaparece** (+0,02, p = 0,79): depende casi todo del shock de 2024. R² bajo: la serie mensual es muy ruidosa.
- **Interanual desde 2023 (el resultado más claro)**: solo IPC β = +0,06 (p = 0,29, R² 0,04); solo boleto nominal −0,03 (p = 0,30); **solo boleto real −0,15 (p = 0,001, R² aj. 0,33)**; IPC + boleto real: IPC +0,09 (p = 0,01), boleto real −0,17 (p < 0,001), R² aj. 0,47. Con 2022 incluido el boleto real da −0,35 (inflado por la pandemia).
- **Conclusión de trabajo**: lo que se asocia al uso del transporte es el **boleto real**, no la inflación ni el boleto nominal por separado. Si el boleto sube 10% por encima de la inflación, las transacciones caen ~1,5–1,7% interanual.

#### Precauciones al redactar conclusiones

- Desde 2023, el ADF de los residuos de la interanual da p = 0,24–0,34 (no estacionarios): **posible relación espuria**.
- Poca información independiente: cada interanual comparte 11 de 12 meses con la anterior (en la práctica ~4 años).
- Es asociación/anticipación, **no causalidad**: la crisis de fines de 2023 (devaluación + salto de inflación + aumento del boleto) mueve todas las series a la vez.
- El IPC a veces da coeficiente positivo (más inflación → más viajes); no interpretarlo sin más análisis.
- En el gráfico interanual las escalas son muy distintas (boleto hasta +670%, transacciones ±20%); queda pendiente usar dos paneles o segundo eje.

#### Ideas pendientes

- Nivel del boleto deflactado por el IPC (boleto real en nivel, no solo en variación).
- Cointegración entre transacciones y boleto real (por los residuos no estacionarios).
- Modelo de intervención que marque los meses de aumento del boleto.
