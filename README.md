# Demanda de transporte público e inflación en el AMBA

Trabajo de la materia Series Temporales (Maestría, FCEN-UBA). Analiza la evolución de las transacciones SUBE en colectivos del AMBA entre 2022 y 2026, y su relación con la inflación medida por el IPC.

## Preguntas de análisis

- ¿Cómo evolucionó la cantidad de viajes en el total y por jurisdicción (nacional, provincial, municipal, CABA)?
- ¿Qué parte de esa evolución es tendencia, cuál es estacionalidad y cuál es residuo?
- ¿La variación del IPC y del precio del boleto mínimo ayuda a predecir la variación de los viajes?

## Metodología

- **Período:** desde enero de 2022 hasta el último mes completo con datos. 2021 se excluye por ser un año atípico (pandemia), pero se usa como base para calcular las variaciones de 2022.
- **Series mensuales:** transacciones SUBE diarias por mes, Índice IPC y boleto mínimo, con variación mensual e interanual.
- **Descomposición:** STL.
- **Causalidad:** test de Granger entre la variación mensual del IPC y la de las transacciones. Antes del test, a las transacciones se les quita la estacionalidad y se verifica estacionariedad con el test ADF (si no la hay, se diferencia la serie). El número de rezagos se orienta con un VAR (AIC).

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `analisis_transporte_ST.ipynb` | Notebook principal: carga, agregación mensual, gráficos, STL y Granger |
| `TimeSeries_causality.ipynb` | Ejemplo de CausalImpact sobre datos simulados |
| `Transacciones diarias/` | Transacciones SUBE diarias por línea, un CSV por año (2020–2026) |
| `Indices_aumento.xlsx` | IPC mensual (hoja `IPC`) |
| `boleto_minimo_2021_2026.xlsx` | Boleto mensual |
| `*.png` | Gráficos que genera el notebook principal |
| `lineas-nacionales/`, `lineas-provinciales/`, `lineas-municipales/` | Recorridos de colectivos (shapefile, GeoJSON, KML) |

## Cómo ejecutarlo

Requiere Python 3.13.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
jupyter lab
```

El mismo entorno sirve para los dos notebooks. Incluye `tfcausalimpact`, que instala TensorFlow, por lo que la instalación es pesada.

Abrir `analisis_transporte_ST.ipynb` y ejecutar las celdas en orden. Para correrlo completo desde la terminal:

```bash
jupyter nbconvert --to notebook --execute analisis_transporte_ST.ipynb --output analisis_transporte_ST.ipynb
```
