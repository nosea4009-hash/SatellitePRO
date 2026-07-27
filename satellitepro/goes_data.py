"""Descarga y lectura de datos GOES-R (ABI) desde el bucket publico de AWS S3.

No requiere credenciales: los buckets ``noaa-goes16``, ``noaa-goes18`` y
``noaa-goes19`` son de acceso publico y anonimo.

GOES-East (satelite operativo al momento de escribir este modulo, ver
``DEFAULT_SATELLITE``) transmite el disco completo (Full Disk, "F") cada 10
minutos en modo escaneo 6 (Mode 6). Usamos el producto ABI-L2-CMIPF, que ya
entrega "Cloud and Moisture Imagery" calibrado:
    - Banda 2  (Visible, 0.64 um): reflectancia (0-1, aprox.)
    - Banda 13 (IR ventana, 10.3 um): temperatura de brillo en Kelvin
"""

from __future__ import annotations

import datetime as dt
import io
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
import requests
import xarray as xr

# GOES-19 es el satelite operativo GOES-East desde el 7 de abril de 2025
# (reemplazo de GOES-16, que paso a ser el respaldo en orbita).
DEFAULT_SATELLITE = "goes19"

_SATELLITE_BUCKETS = {
    "goes16": "noaa-goes16",
    "goes17": "noaa-goes17",
    "goes18": "noaa-goes18",
    "goes19": "noaa-goes19",
}

PRODUCT = "ABI-L2-CMIPF"
S3_BASE_URL = "https://{bucket}.s3.amazonaws.com"


@dataclass
class GoesBandFile:
    """Metadata + datos ya cargados de un archivo de banda ABI."""

    band: int
    key: str
    scan_start: dt.datetime
    local_path: str


def _bucket_for(satellite: str) -> str:
    try:
        return _SATELLITE_BUCKETS[satellite.lower()]
    except KeyError as exc:
        raise ValueError(
            f"Satelite '{satellite}' no reconocido. Opciones: {list(_SATELLITE_BUCKETS)}"
        ) from exc


def _list_bucket(bucket: str, prefix: str) -> list:
    """Lista objetos de un bucket S3 publico usando la API REST simple
    (sin necesidad de boto3/credenciales)."""
    keys = []
    continuation_token: Optional[str] = None
    base = S3_BASE_URL.format(bucket=bucket)
    while True:
        params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if continuation_token:
            params["continuation-token"] = continuation_token
        resp = requests.get(base, params=params, timeout=30)
        resp.raise_for_status()
        text = resp.text
        # Parseo simple sin dependencias XML pesadas
        import xml.etree.ElementTree as ET

        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        root = ET.fromstring(text)
        for c in root.findall("s3:Contents", ns):
            key_el = c.find("s3:Key", ns)
            if key_el is not None:
                keys.append(key_el.text)
        truncated = root.find("s3:IsTruncated", ns)
        token_el = root.find("s3:NextContinuationToken", ns)
        if truncated is not None and truncated.text == "true" and token_el is not None:
            continuation_token = token_el.text
        else:
            break
    return keys


def find_closest_band_file(
    target_time_utc: dt.datetime,
    band: int,
    satellite: str = DEFAULT_SATELLITE,
    search_window_minutes: int = 90,
) -> str:
    """Busca en S3 el archivo ABI-L2-CMIPF de una banda dada cuyo inicio de
    escaneo (campo ``s...`` del nombre) sea el mas cercano a
    ``target_time_utc``.

    Devuelve la S3 key completa del archivo encontrado.
    """
    bucket = _bucket_for(satellite)
    band_tag = f"M6C{band:02d}"

    candidates = []
    # GOES full-disk escanea cada 10 min => recorremos algunas horas
    # alrededor del horario objetivo para tener margen (huecos de datos,
    # horarios "en punto" con distinto minuto de inicio, etc.)
    hours_to_check = set()
    for delta_min in range(-search_window_minutes, search_window_minutes + 1, 10):
        t = target_time_utc + dt.timedelta(minutes=delta_min)
        hours_to_check.add((t.year, t.timetuple().tm_yday, t.hour))

    for year, doy, hour in sorted(hours_to_check):
        prefix = f"{PRODUCT}/{year}/{doy:03d}/{hour:02d}/OR_{PRODUCT}-{band_tag}_{satellite.upper().replace('GOES', 'G')}_"
        try:
            keys = _list_bucket(bucket, prefix)
        except requests.HTTPError:
            keys = []
        candidates.extend(keys)

    if not candidates:
        raise FileNotFoundError(
            f"No se encontraron archivos de {PRODUCT} banda {band} para "
            f"{satellite} cerca de {target_time_utc.isoformat()}Z. "
            "Verifica la fecha/hora (los datos de GOES en AWS suelen tener "
            "pocos minutos de latencia respecto al tiempo real)."
        )

    def _scan_start_from_key(key: str) -> dt.datetime:
        # ..._s20262081600211_e...
        fname = key.rsplit("/", 1)[-1]
        s_field = next(p for p in fname.split("_") if p.startswith("s2"))
        raw = s_field[1:-1]  # quita 's' y el decimo de segundo final
        year = int(raw[0:4])
        doy = int(raw[4:7])
        hour = int(raw[7:9])
        minute = int(raw[9:11])
        second = int(raw[11:13])
        base_date = dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=doy - 1)
        return base_date.replace(hour=hour, minute=minute, second=second)

    best_key = min(
        candidates,
        key=lambda k: abs((_scan_start_from_key(k) - target_time_utc).total_seconds()),
    )
    return best_key


def download_band(
    target_time_utc: dt.datetime,
    band: int,
    cache_dir: str,
    satellite: str = DEFAULT_SATELLITE,
    search_window_minutes: int = 90,
) -> GoesBandFile:
    """Descarga (con cache local) el archivo NetCDF de una banda ABI mas
    cercano al horario solicitado."""
    bucket = _bucket_for(satellite)
    key = find_closest_band_file(
        target_time_utc, band, satellite=satellite, search_window_minutes=search_window_minutes
    )
    fname = key.rsplit("/", 1)[-1]
    os.makedirs(cache_dir, exist_ok=True)
    local_path = os.path.join(cache_dir, fname)

    if not os.path.exists(local_path):
        url = f"{S3_BASE_URL.format(bucket=bucket)}/{key}"
        with requests.get(url, stream=True, timeout=120) as resp:
            resp.raise_for_status()
            tmp_path = local_path + ".part"
            with open(tmp_path, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    fh.write(chunk)
            os.replace(tmp_path, local_path)

    fname_parts = fname.split("_")
    s_field = next(p for p in fname_parts if p.startswith("s2"))
    raw = s_field[1:-1]
    year, doy, hour, minute, second = (
        int(raw[0:4]),
        int(raw[4:7]),
        int(raw[7:9]),
        int(raw[9:11]),
        int(raw[11:13]),
    )
    scan_start = dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(
        days=doy - 1, hours=hour, minutes=minute, seconds=second
    )

    return GoesBandFile(band=band, key=key, scan_start=scan_start, local_path=local_path)


def open_band_dataset(band_file: GoesBandFile) -> xr.Dataset:
    """Abre el NetCDF de una banda ABI-L2-CMIPF ya descargado."""
    return xr.open_dataset(band_file.local_path)


def projection_params(ds: xr.Dataset) -> dict:
    """Extrae los parametros de la proyeccion geoestacionaria GOES-R."""
    attrs = ds["goes_imager_projection"].attrs
    return {
        "sat_height": float(attrs["perspective_point_height"]),
        "semi_major_axis": float(attrs["semi_major_axis"]),
        "semi_minor_axis": float(attrs["semi_minor_axis"]),
        "lon_origin": float(attrs["longitude_of_projection_origin"]),
        "sweep": attrs["sweep_angle_axis"],
    }
