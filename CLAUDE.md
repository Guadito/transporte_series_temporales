# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este repo

Trabajo práctico de Series Temporales (Maestría, FCEN-UBA): análisis de la demanda de transporte público del AMBA (transacciones SUBE diarias) y su relación con la inflación (IPC) y el precio del boleto mínimo. No hay paquete Python ni tests: todo el análisis vive en notebooks de Jupyter. El código, los comentarios y los nombres de variables están en español; mantener esa convención.

## Entorno y ejecución

```bash
python3 -m venv venv && source venv/bin/activate   # venv/ y .venv/ están en .gitignore
pip install -r requirements.txt
jupyter lab                                        # o abrir los .ipynb en VS Code con el kernel del venv
# Ejecutar el notebook principal de punta a punta sin abrirlo:
jupyter nbconvert --to notebook --execute analisis_transporte_ST.ipynb --output analisis_transporte_ST.ipynb
```

- `requirements.txt` es el único archivo de dependencias, para los dos notebooks. Se basa en un `pip freeze`; `pywin32` y `pywinpty` llevan el marcador `sys_platform == "win32"`.
- `pandas` está fijado en 2.2.3 porque `tfcausalimpact==0.0.19` exige `pandas<=2.2.3`. No subirlo a 3.x sin resolver eso. (En la compu de Guada el venv tiene pandas 3 y la notebook principal corre igual.)
- El kernel del notebook es Python 3.13.
- `fig.write_image(...)` de plotly necesita `kaleido`. Los `.png` de la raíz (`lineas_mensual.png`, `jurisdiccion_mensual.png`, etc.) son salidas que el notebook regenera al ejecutarse.
- `TimeSeries_causality.ipynb` es un ejemplo aparte de CausalImpact (`tfcausalimpact`, sobre TensorFlow) con datos simulados; no usa los datos del repo.
- La notebook principal corre completa con `nbconvert` sin errores (verificado el 21/11/2026).

## Flujo de datos de `analisis_transporte_ST.ipynb`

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

## Vocabulario del análisis

Lo usamos en comentarios, mensajes y conclusiones; mantenerlo:

- **Nivel**: el valor de la serie (índice IPC, boleto en $, cantidad de transacciones).
- **Ritmo**: la variación mensual (ej. inflación 3,88% → 4,69%).
- **Aceleración**: la diferencia del ritmo de un mes al otro (+0,81 puntos). Es lo que entra al Granger cuando el ritmo no pasa el ADF; el mensaje de la notebook lo dice así.
- **Boleto real**: cuánto se encareció el boleto **por encima** de la inflación.

## Decisiones metodológicas tomadas (no revertir sin consultar)

1. **STL no robusto para los precios.** Con `robust=True` el salto de dic-2023 a feb-2024 (boleto promedio de $52,96 a $76,92 a $270; +251% en feb-2024) recibía peso 0 y se iba entero a los residuos (tendencia del ritmo del boleto ~5%). Pero ese aumento no es una anomalía: su efecto sobre el uso del transporte dura varios meses, así que debe verse en la tendencia (con `robust=False`, pico ~25%). Efectos colaterales: parte del salto aparece como **estacionalidad** del boleto en ene/feb (con 5 años, un salto puede "inventar" estacionalidad: no interpretarla sin revisar), y la tendencia empieza a subir a mediados de 2023 por el suavizado de ventana centrada (no es un efecto anticipado).
2. **La variable dependiente es siempre el transporte.** "Transacciones → IPC/boleto" no tiene sentido económico y se eliminó del Granger. (Cuando se testeaba daba significativo, p = 0,019, señal de un factor común: la crisis de fines de 2023.)
3. **Sin separar por jurisdicción** en los tests: con el IPC daba igual en todas (es único) y se decidió trabajar solo con el total.
4. **IPC en ritmo (no aceleración) en los modelos de efecto**, para que IPC y boleto estén en la misma escala y se puedan comparar, aunque el ADF no lo dé estacionario.
5. **Para comparar IPC vs boleto**: efecto por 1 desvío estándar (el boleto varía mucho más: desvío ~35 vs ~5 p.p. en ritmo), test de Wald de "aporta además del otro", R² ajustado y AIC.
6. **La interanual hay que leerla desde 2023**: la de 2022 compara contra 2021 (pandemia); las transacciones suben +38% por la recuperación con el boleto congelado, lo que solo ya fabrica una correlación negativa.

## Resultados obtenidos (corrida del 21/11/2026, período 2022-01 a 2026-10)

- **Granger (precio → transacciones, total)**: IPC (aceleración) p = 0,017 / 0,017 / 0,002 / 0,001 en rezagos 1–4 (VAR sugiere 3); boleto (ritmo) p < 0,001 en todos (VAR sugiere 2). Ambos *anticipan* a las transacciones; Granger no da signo ni tamaño.
- **Rezagos distribuidos (mensual)**: solo boleto → efecto acumulado −0,046 por p.p. (p < 0,001; −1,6 p.p. por desvío; R² aj. 0,11); solo IPC → −0,09, no significativo (p = 0,43). **Con dummies de la crisis el efecto del boleto desaparece** (+0,02, p = 0,79): depende casi todo del shock de 2024. R² bajo: la serie mensual es muy ruidosa.
- **Interanual desde 2023 (el resultado más claro)**: solo IPC β = +0,06 (p = 0,29, R² 0,04); solo boleto nominal −0,03 (p = 0,30); **solo boleto real −0,15 (p = 0,001, R² aj. 0,33)**; IPC + boleto real: IPC +0,09 (p = 0,01), boleto real −0,17 (p < 0,001), R² aj. 0,47. Con 2022 incluido el boleto real da −0,35 (inflado por la pandemia).
- **Conclusión de trabajo**: lo que se asocia al uso del transporte es el **boleto real**, no la inflación ni el boleto nominal por separado. Si el boleto sube 10% por encima de la inflación, las transacciones caen ~1,5–1,7% interanual.

### Precauciones al redactar conclusiones

- Desde 2023, el ADF de los residuos de la interanual da p = 0,24–0,34 (no estacionarios): **posible relación espuria**.
- Poca información independiente: cada interanual comparte 11 de 12 meses con la anterior (en la práctica ~4 años).
- Es asociación/anticipación, **no causalidad**: la crisis de fines de 2023 (devaluación + salto de inflación + aumento del boleto) mueve todas las series a la vez.
- El IPC a veces da coeficiente positivo (más inflación → más viajes); no interpretarlo sin más análisis.
- En el gráfico interanual las escalas son muy distintas (boleto hasta +670%, transacciones ±20%); queda pendiente usar dos paneles o segundo eje.

### Ideas pendientes

- Nivel del boleto deflactado por el IPC (boleto real en nivel, no solo en variación).
- Cointegración entre transacciones y boleto real (por los residuos no estacionarios).
- Modelo de intervención que marque los meses de aumento del boleto.

## Datos geoespaciales (no los usan los notebooks)

`lineas-{nacionales,provinciales,municipales}/` (shapefiles, GeoJSON y KML de recorridos), `hexagonos 2019 (Q y grilla)/` y `hexagonos 2025 Q y grilla/` (demanda por hexágono H3, por hora y modo) y `proyecto_gis/*.gpkg` alimentan el proyecto QGIS `demanda_transporte.qgz`, enfocado en la línea 60. Todo eso (las carpetas `lineas-*`, las de hexágonos, `proyecto_gis/` y el `.qgz`) está en `.gitignore`: existe solo en local, no en el repo. Al hacer `pull` de los commits que las sacaron, Git las borra de la carpeta local, así que quien las use tiene que respaldarlas antes. Ojo con los formatos de CSV: `hexagonos_2019.csv` e `ipc_transformado.csv` usan `;` como separador (y el IPC usa coma decimal), mientras que los CSV de transacciones y `trx2025.csv` usan `,`.
