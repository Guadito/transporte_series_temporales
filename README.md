# Tarifas y demanda de colectivos en el AMBA

Trabajo de la materia Series Temporales (Maestría, FCEN-UBA). Usa las transacciones SUBE diarias de los colectivos del AMBA (2022–2026) para estudiar cómo responde la demanda a los aumentos de boleto, separando el efecto de la tarifa del contexto económico.

## Preguntas

- **Línea de base – transacciones y boleto mínimo mensual.** ¿La variación del boleto mínimo ayuda a predecir la variación de los viajes? En `notebooks/05_linea_base.ipynb`, sobre los datos del pipeline y con la serie agregada del AMBA: STL, Granger y rezagos distribuidos, con y sin los meses de la crisis (dic-2023 a mar-2024).
- **Aumentos puntuales.** ¿Cuánto caen los viajes después de un aumento concreto? Se analiza con modelos de intervención (SARIMAX) y CausalImpact sobre datos diarios, en dos tipos de eventos:
  - aumentos comunes de 2024 (15/1, 6/2 y 12/8), con el mismo día del año anterior como contrafáctico;
  - aumentos por grupo de 2025–2026: desde marzo 2025 (desdoblamiento tarifario), las líneas de CABA, de la Provincia (PBA) y las nacionales tienen boletos distintos, así que el grupo que no sube sirve de control.

## Cómo se divide el AMBA

Sólo se usan colectivos del AMBA. El interior, los trenes, el subte y las lanchas tienen tarifas propias y quedan afuera. Cada línea tiene dos etiquetas fijas en el tiempo:

- **Grupo tarifario:** `CABA` (las 31 líneas transferidas a la Ciudad en enero 2025), `NACIONAL` (las que cruzan CABA–PBA) y `PBA` (provinciales y municipales).
- **Cordón:** `CABA`, `1`, `2` o `3`. Las municipales se asignan por su partido; las nacionales y provinciales, por el cordón donde está la mayor parte de su recorrido fuera de CABA.

## Estructura

| Ruta | Contenido |
|---|---|
| `notebooks/01_preprocesamiento.ipynb` | Filtra colectivos AMBA, ID de línea estable, calendario, días atípicos (paros, elecciones) |
| `notebooks/02_clasificacion_lineas.ipynb` | Grupo tarifario y cordón de cada línea; series diarias y mensuales por grupo × cordón |
| `notebooks/03_tarifas_y_macro.ipynb` | Boleto por grupo (diario y mensual), tarifa real con IPC GBA, eventos de aumento |
| `notebooks/04_exploratorio.ipynb` | Series semanales y mensuales por grupo y cordón, viajes relativos desestacionalizados, STL |
| `notebooks/05_linea_base.ipynb` | Línea de base mensual con la serie agregada: STL, Granger (boleto → viajes) y rezagos distribuidos del boleto promedio, con y sin dummies de la crisis |
| `notebooks/06_intervenciones.ipynb` | Aumentos puntuales con datos **diarios**. A: aumentos comunes de 2024 (ventana corta con SARIMAX y CausalImpact; cuánto tarda el abandono en enero–febrero con estudio de evento, modelo de respuesta inmediata y CausalImpact con post corto y largo; elasticidades; por qué se excluye el 12/8/2024). B: aumentos por grupo de 2025–26 (CausalImpact e intervención SARIMAX, combinado, placebos, robustez semanal) |
| `notebooks/07_conclusiones.ipynb` | Resumen de series agregadas, resumen de elasticidades de los aumentos puntuales, caso central (6/2/2024) y conclusiones |
| `notebooks/archivo/` | Notebook mensual de IPC y boleto mínimo (STL, Granger, rezagos distribuidos, boleto real) y el ejemplo de CausalImpact con datos simulados |
| `src/` | Funciones que usan los notebooks: `carga`, `lineas`, `calendario`, `series`, `modelos` |
| `data/raw/` | Datos originales: transacciones SUBE, IPC (Excel original e INDEC por región), tablas de boleto mínimo (`boleto_minimo_2022_2026.xlsx` y `boleto_minimo_2021_2026.xlsx`) y polígonos de partidos |
| `data/raw/geo/lineas-*/` | Recorridos de colectivos (shapefile, GeoJSON, KML). **No se versionan**: cada una los tiene que copiar a mano para correr el notebook 02 |
| `data/referencias/` | Tablas revisadas a mano: `tarifas_amba.csv`, `partidos_cordon.csv`, `eventos.csv`, `lineas_clasificacion.csv` |
| `data/processed/` | Parquets intermedios que generan los notebooks 01–03 (no se versionan) |
| `figuras/`, `resultados/` | Gráficos y tablas de resultados |

## Cómo ejecutarlo

Requiere Python 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

La instalación es pesada porque `tfcausalimpact` trae TensorFlow.

Los notebooks se ejecutan en orden, porque cada uno lee lo que guardó el anterior en `data/processed/`:

```bash
cd notebooks
for nb in 0*.ipynb; do jupyter nbconvert --to notebook --execute --inplace "$nb"; done
```

## Datos a validar

- **`data/referencias/tarifas_amba.csv`:** cada fila tiene un `estado`.
  - `verificado`: confirmado con resoluciones o prensa;
  - `fecha_a_confirmar`: el valor es correcto pero falta la fecha exacta;
  - `excel_sin_verificar`: viene de la tabla original sin chequear. Son la mayoría de los ajustes mensuales de CABA y PBA en 2025–2026.
- **`data/referencias/eventos.csv`:** días atípicos. Los marcados `a_confirmar` no están identificados.
- **`data/referencias/partidos_cordon.csv`:** criterio de cordones. La Matanza va entera al 1° cordón y La Plata al 3°.
