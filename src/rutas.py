"""Rutas del proyecto, para que los notebooks funcionen sin importar desde dónde se ejecuten."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

DATA = RAIZ / "data"
RAW = DATA / "raw"
REFERENCIAS = DATA / "referencias"
PROCESSED = DATA / "processed"
FIGURAS = RAIZ / "figuras"
RESULTADOS = RAIZ / "resultados"

TRANSACCIONES = RAW / "transacciones"
GEO = RAW / "geo"

for _d in (PROCESSED, FIGURAS, RESULTADOS):
    _d.mkdir(parents=True, exist_ok=True)
