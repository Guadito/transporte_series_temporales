"""Identificación y clasificación de líneas de colectivo del AMBA.

El campo LINEA del dataset SUBE no es consistente: la misma línea aparece como
`BSAS_LINEA_060`, `LINEA 107`, `CABA_LINEA_ 42`, `BS_ASLINEA_123`, `LINEA_164_AMBA`,
y cambia de nombre cuando cambia de jurisdicción (2025-01-20, transferencia a CABA).
"""
import re

import pandas as pd

# Grupo tarifario vigente desde 2025: cada uno con su propio boleto mínimo.
GRUPO_POR_JURISDICCION = {
    "NACIONAL": "NACIONAL",
    "C.A.B.A": "CABA",
    "PROVINCIAL": "PBA",
    "MUNICIPAL": "PBA",
}

_NUMERO = re.compile(r"(\d+)")


def numero_linea(linea: str):
    """Primer número que aparece en el nombre de la línea (sin ceros a la izquierda), o None."""
    m = _NUMERO.search(str(linea))
    return int(m.group(1)) if m else None


def id_linea(linea: str, jurisdiccion: str, municipio: str) -> str:
    """ID estable de la línea a lo largo del tiempo.

    - Nacionales, CABA y provinciales: el número (`L60`, `L237`). Así una línea transferida
      de NACIONAL a CABA conserva el ID, y los ramales con letra (237A, 237B) se suman.
    - Municipales: partido + número (`M-MORENO-501`), porque cada partido numera sus
      líneas por su cuenta (hay una 501 en Moreno, otra en Pilar, otra en Almirante Brown).
      Si no tiene número (`LINEA OESTE` de La Plata) se usa el nombre.
    """
    n = numero_linea(linea)
    if jurisdiccion == "MUNICIPAL":
        sufijo = n if n is not None else re.sub(r"\s+", "_", str(linea).strip().upper())
        return f"M-{municipio}-{sufijo}"
    return f"L{n}" if n is not None else f"X-{linea}"


def agregar_id_linea(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega `id_linea` y `numero` calculando sobre las combinaciones únicas (rápido)."""
    claves = df[["LINEA", "JURISDICCION", "MUNICIPIO"]].drop_duplicates()
    claves["id_linea"] = [id_linea(l, j, m) for l, j, m in claves.itertuples(index=False)]
    claves["numero"] = claves["LINEA"].map(numero_linea)
    return df.merge(claves, on=["LINEA", "JURISDICCION", "MUNICIPIO"], how="left")


# ---------------------------------------------------------------------------
# Clasificación por grupo tarifario y cordón
# ---------------------------------------------------------------------------

def grupo_tarifario(diario_linea: pd.DataFrame, desde="2025-06-01") -> pd.DataFrame:
    """Grupo tarifario de cada línea según la jurisdicción vigente desde 2025, aplicado a
    todo el período (así la transferencia del 2025-01-20 no corta las series).

    - Si alguna vez figuró como C.A.B.A → CABA (son las 31 líneas transferidas).
    - Si no, la última jurisdicción: NACIONAL → NACIONAL; PROVINCIAL o MUNICIPAL → PBA.
    - `revisar = 1` si desde `desde` tiene viajes en más de una jurisdicción con una
      participación minoritaria mayor al 5%.
    """
    d = diario_linea
    ultima = d.sort_values("fecha").groupby("id_linea")["jurisdiccion"].last()
    fue_caba = d.groupby("id_linea")["jurisdiccion"].agg(lambda s: (s == "C.A.B.A").any())
    grupo = ultima.map(GRUPO_POR_JURISDICCION).where(~fue_caba, "CABA")

    reciente = d[d["fecha"] >= desde]
    part = reciente.groupby(["id_linea", "jurisdiccion"])["viajes"].sum().unstack(fill_value=0)
    part = part.div(part.sum(axis=1), axis=0)
    revisar = ((part > 0.05).sum(axis=1) > 1).reindex(grupo.index, fill_value=False)
    return pd.DataFrame({"grupo_tarifario": grupo, "jurisdiccion_ultima": ultima, "revisar": revisar.astype(int)})


def cargar_partidos():
    """Polígonos de los partidos del AMBA + CABA, con su cordón (EPSG:22185, metros)."""
    import geopandas as gpd

    from rutas import GEO, REFERENCIAS

    cord = pd.read_csv(REFERENCIAS / "partidos_cordon.csv", dtype={"cordon": str})
    dep = gpd.read_file(GEO / "partidos" / "departamentos_buenos_aires.geojson")
    dep = dep[dep["departamento"].isin(cord["partido"])][["departamento", "geometry"]]
    dep = dep.rename(columns={"departamento": "partido"})
    caba = (gpd.read_file(GEO / "partidos" / "comunas_caba.geojson")[["geometry"]]
            .dissolve().assign(partido="CIUDAD AUTONOMA DE BUENOS AIRES"))
    return pd.concat([dep, caba]).merge(cord, on="partido").to_crs(22185)


def recorridos_nacionales_provinciales():
    """Recorridos (sentido ida) de las líneas nacionales y provinciales, uno por número."""
    import geopandas as gpd
    from shapely import force_2d

    from rutas import GEO

    partes = []
    for carpeta, archivo in [("lineas-nacionales", "lineasbusrmbajurisdiccionnacional.geojson"),
                             ("lineas-provinciales", "lineasbusrmbajurisdiccionprovincial.geojson")]:
        g = gpd.read_file(GEO / carpeta / archivo)
        g["geometry"] = force_2d(g.geometry)  # el de nacionales viene en 3D (EPSG:4979)
        g = g.set_crs(4326, allow_override=True).to_crs(22185)
        g["numero"] = pd.to_numeric(g["LINEA"], errors="coerce").astype("Int64")
        g = g[g["SENTIDO"].astype(str).str.upper().isin(["IDA", "0"])]
        partes.append(g[["numero", "geometry"]])
    return pd.concat(partes).dissolve("numero").reset_index()


def cordon_por_recorrido(umbral_fuera=0.10) -> pd.DataFrame:
    """Participación del recorrido de cada línea en CABA y en cada cordón, y cordón asignado:
    el de mayor longitud fuera de CABA, o "CABA" si menos del `umbral_fuera` del recorrido
    pasa por la Provincia."""
    import geopandas as gpd

    part = cargar_partidos()
    rec = recorridos_nacionales_provinciales()
    inter = gpd.overlay(rec, part[["cordon", "geometry"]], how="intersection", keep_geom_type=False)
    inter["km"] = inter.length / 1000
    km = inter.groupby(["numero", "cordon"])["km"].sum().unstack(fill_value=0)
    share = km.div(km.sum(axis=1), axis=0)
    fuera = share.drop(columns="CABA", errors="ignore")
    share.columns = [f"share_{c}" for c in share.columns]
    share["cordon"] = fuera.idxmax(axis=1).where(fuera.sum(axis=1) >= umbral_fuera, "CABA")
    return share.reset_index()
