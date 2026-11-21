# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este repo

Trabajo práctico de Series Temporales (Maestría, FCEN-UBA): análisis de la demanda de transporte público del AMBA (transacciones SUBE diarias) y su relación con la inflación (IPC). No hay paquete Python ni tests: todo el análisis vive en notebooks de Jupyter. El código, los comentarios y los nombres de variables están en español; mantener esa convención.

## Entorno y ejecución

```bash
python3 -m venv venv && source venv/bin/activate   # venv/ y .venv/ están en .gitignore
pip install -r requirements.txt
jupyter lab                                        # o abrir los .ipynb en VS Code con el kernel del venv
# Ejecutar el notebook principal de punta a punta sin abrirlo:
jupyter nbconvert --to notebook --execute analisis_transporte_ST.ipynb --output analisis_transporte_ST.ipynb
```

- `requirements.txt` es el único archivo de dependencias, para los dos notebooks. Se basa en un `pip freeze`; `pywin32` y `pywinpty` llevan el marcador `sys_platform == "win32"`.
- `pandas` está fijado en 2.2.3 porque `tfcausalimpact==0.0.19` exige `pandas<=2.2.3`. No subirlo a 3.x sin resolver eso.
- El kernel del notebook es Python 3.13.
- `fig.write_image(...)` de plotly necesita `kaleido`. Los `.png` de la raíz (`lineas_mensual.png`, `jurisdiccion_mensual.png`, `linea_60_mensual.png`, etc.) son salidas que el notebook regenera al ejecutarse.
- `TimeSeries_causality.ipynb` es un ejemplo aparte de CausalImpact (`tfcausalimpact`, sobre TensorFlow) con datos simulados; no usa los datos del repo.
- La celda 19 de `analisis_transporte_ST.ipynb` (`df_anual.head()`) se ejecuta antes de que la celda 20 defina `df_anual`, así que la ejecución completa con `nbconvert` falla ahí salvo que se agregue `--allow-errors`.

## Flujo de datos de `analisis_transporte_ST.ipynb`

Las celdas dependen unas de otras en orden (variables globales), así que hay que ejecutarlas de arriba hacia abajo.

1. **Transacciones**: concatena todos los `Transacciones diarias/dat-ab-usos-AAAA.csv` (2020–2026) en `df_final`. Columnas clave: `DIA_TRANSPORTE`, `LINEA` (por ejemplo `LINEA_060`), `JURISDICCION` (NACIONAL / PROVINCIAL / MUNICIPAL / C.A.B.A.), `CANTIDAD`, `DATO_PRELIMINAR`.
2. **IPC**: lee la hoja `IPC` de `Indices_aumento.xlsx`. `Periodo` viene como número serial de Excel y se convierte con `origin="1899-12-30"`. Resultado: `ipc` indexado por `periodo` (primer día de mes), con `ipc_indice`, `ipc_var_mensual` e `ipc_var_interanual`.
3. **Agregación mensual**: la función `mensual(df, por=None)` es el núcleo:
   - suma `CANTIDAD` por mes (`freq="MS"`) y calcula `var_mensual` y `var_interanual` en % (×100, misma escala que el IPC);
   - recorta a `INICIO` = 2022-01 y `FIN` = último mes completo (un mes parcial al final queda afuera);
   - une el IPC del mes.

   **Siempre se le pasa `df_final`, que incluye 2021**, para que 2022 tenga base de comparación; 2021 se descarta después (año atípico por la pandemia). No pasarle `df_22_26`.
4. Datasets derivados: `df_mes_general`, `df_mes_jurisdiccion` (`por=["JURISDICCION"]`) y `df_mes_linea_60` (con `filtrar_linea_60`: `LINEA_060` y jurisdicción NACIONAL).
5. **Análisis**: descomposición STL (`period=12`, `robust=True`) de transacciones e IPC, y causalidad de Granger (`preparar_series` → `granger` → `analizar_causalidad`). Antes del test, a la variación mensual de transacciones se le saca la estacionalidad (residuo de OLS contra dummies de mes), y si el ADF no rechaza a α=0.05 se usa la serie diferenciada. Las jurisdicciones con menos de 36 meses (C.A.B.A.) se excluyen del test.

En el notebook (celda "Problema 1/2/3") están anotados los problemas metodológicos que guían el análisis: tendencia permanente del IPC (riesgo de correlación espuria; el IPC funciona como aproximación al salario real), estacionalidad compartida, y que los viajes son un flujo (dependen de la cantidad de días del mes) mientras que el IPC es un precio.

## Datos geoespaciales (no los usan los notebooks)

`lineas-{nacionales,provinciales,municipales}/` (shapefiles, GeoJSON y KML de recorridos), `hexagonos 2019 (Q y grilla)/` y `hexagonos 2025 Q y grilla/` (demanda por hexágono H3, por hora y modo) y `proyecto_gis/*.gpkg` alimentan el proyecto QGIS `demanda_transporte.qgz`, enfocado en la línea 60. Las carpetas de hexágonos, `proyecto_gis/` y el `.qgz` están en `.gitignore`: existen solo en local, no en el repo. Ojo con los formatos de CSV: `hexagonos_2019.csv` e `ipc_transformado.csv` usan `;` como separador (y el IPC usa coma decimal), mientras que los CSV de transacciones y `trx2025.csv` usan `,`.
