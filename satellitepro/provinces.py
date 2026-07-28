"""Limites provinciales de Argentina, cargados desde un GeoJSON local (ver
``satellitepro/data/ar_provincias.json``, fuente: simplemaps.com) para
dibujarlos sobre el mapa como una capa de fronteras interprovinciales.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import List

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def _default_geojson_path() -> str:
    return os.path.join(_PACKAGE_DIR, "data", "ar_provincias.json")


@lru_cache(maxsize=4)
def _load_geojson(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _polygon_rings(geometry: dict) -> List[List[List[float]]]:
    """Devuelve la lista de anillos (cada anillo es una lista de [lon, lat])
    de una geometria Polygon o MultiPolygon."""
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    if geom_type == "Polygon":
        return coords
    if geom_type == "MultiPolygon":
        rings = []
        for polygon in coords:
            rings.extend(polygon)
        return rings
    return []


def load_province_boundaries(geojson_path: str = None) -> List[List[List[float]]]:
    """Carga el GeoJSON de provincias y devuelve la lista de anillos
    (contornos) de todas las provincias, listos para graficar con
    ``ax.plot(lons, lats, ...)`` en un ``matplotlib``/``cartopy`` axes.

    Cada anillo es una lista de pares ``[lon, lat]``. Se devuelven todos los
    anillos (exteriores) de todas las features del GeoJSON, sin recortar por
    encuadre -- el recorte visual lo hace ``ax.set_extent`` en
    ``plotting.py``.
    """
    path = geojson_path or _default_geojson_path()
    data = _load_geojson(path)

    rings: List[List[List[float]]] = []
    for feature in data.get("features", []):
        geometry = feature.get("geometry")
        if not geometry:
            continue
        rings.extend(_polygon_rings(geometry))
    return rings
