# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Qué es este repo

Trabajo práctico de Series Temporales (Maestría, FCEN-UBA): efecto de las tarifas de colectivo sobre la demanda en el AMBA, con transacciones SUBE diarias. Hay dos hipótesis:

- **H1:** el desdoblamiento tarifario de 2025–2026 como experimento natural (panel de líneas con efectos fijos de mes);
- **H2:** análisis de intervención y CausalImpact sobre aumentos puntuales.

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
4. `04`–`07`: exploratorio, H1, H2 y comparación. Escriben tablas en `resultados/` y gráficos en `figuras/`.
   - **Granularidad:** H1 es **semanal**, con robustez mensual. H2 es **diaria**, con robustez semanal.
   - **H1:** PanelOLS con efectos fijos de línea + semana + grupo × mes del año. El β es la elasticidad **relativa** (propia − cruzada).
   - **H2:** `efecto_causal_impact` fija una semilla. tfcausalimpact es estocástico y, sin semilla, los resultados cambian entre corridas.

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
- **Archivo:** `notebooks/archivo/` tiene el notebook original (Granger IPC vs. viajes sobre todo el país y todos los modos) y el ejemplo de CausalImpact con datos simulados. No se modifican.
