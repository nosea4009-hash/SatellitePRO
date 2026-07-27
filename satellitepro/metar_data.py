"""Descarga de observaciones ASOS/METAR desde el Iowa Environmental Mesonet
(IEM) para superponer sobre el producto satelital.

El servicio ``/cgi-bin/request/asos.py`` de IEM es publico y no requiere
API key. Puede filtrarse por red (``network``) y ventana horaria.

Redes de Sudamerica disponibles en IEM (nomenclatura ``XX__ASOS``):
    AR__ASOS  Argentina
    BR__ASOS  Brasil
    CL__ASOS  Chile
    UY__ASOS  Uruguay
    PY__ASOS  Paraguay
    BO__ASOS  Bolivia
"""

from __future__ import annotations

import datetime as dt
import io
import time
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
import pandas as pd
import requests

IEM_ASOS_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"

DEFAULT_NETWORKS = ["AR__ASOS"]

# El servicio de IEM aplica un throttle de ~1 request por segundo por IP.
# Espaciamos las consultas entre redes para evitar HTTP 429 y reintentamos
# una vez si de todas formas ocurre.
_REQUEST_SPACING_SECONDS = 1.1
_MAX_RETRIES = 3


@dataclass
class MetarObs:
    station: str
    lon: float
    lat: float
    valid_utc: dt.datetime
    tmpf: Optional[float]
    dwpf: Optional[float]
    drct: Optional[float]
    sknt: Optional[float]
    skyc1: Optional[str]
    skyl1: Optional[float]

    @property
    def tmpc(self) -> Optional[float]:
        return None if self.tmpf is None else (self.tmpf - 32.0) * 5.0 / 9.0

    @property
    def dwpc(self) -> Optional[float]:
        return None if self.dwpf is None else (self.dwpf - 32.0) * 5.0 / 9.0


def fetch_metar_observations(
    valid_time_utc: dt.datetime,
    networks: List[str] = None,
    window_minutes: int = 40,
    timeout: int = 60,
) -> List[MetarObs]:
    """Descarga observaciones ASOS/METAR mas cercanas a ``valid_time_utc``
    (UTC) para una o mas redes IEM, quedandonos con el reporte mas reciente
    de cada estacion dentro de la ventana +/- ``window_minutes``.
    """
    networks = networks or DEFAULT_NETWORKS
    start = valid_time_utc - dt.timedelta(minutes=window_minutes)
    end = valid_time_utc + dt.timedelta(minutes=5)

    all_rows = []
    for idx, network in enumerate(networks):
        if idx > 0:
            time.sleep(_REQUEST_SPACING_SECONDS)

        params = {
            "network": network,
            "data": "tmpf,dwpf,skyc1,skyl1,drct,sknt",
            "year1": start.year,
            "month1": start.month,
            "day1": start.day,
            "hour1": start.hour,
            "minute1": start.minute,
            "year2": end.year,
            "month2": end.month,
            "day2": end.day,
            "hour2": end.hour,
            "minute2": end.minute,
            "tz": "Etc/UTC",
            "format": "onlycomma",
            "latlon": "yes",
            "elev": "no",
            "missing": "empty",
            "trace": "empty",
            "direct": "no",
            "report_type": ["3", "4"],
        }

        resp = None
        for attempt in range(_MAX_RETRIES):
            resp = requests.get(IEM_ASOS_URL, params=params, timeout=timeout)
            if resp.status_code == 429:
                time.sleep(_REQUEST_SPACING_SECONDS * (attempt + 2))
                continue
            break
        resp.raise_for_status()

        if not resp.text.strip():
            continue
        df = pd.read_csv(io.StringIO(resp.text))
        if df.empty:
            continue
        df["network"] = network
        all_rows.append(df)

    if not all_rows:
        return []

    df = pd.concat(all_rows, ignore_index=True)
    df["valid"] = pd.to_datetime(df["valid"], utc=True)

    # Nos quedamos con la observacion mas reciente (<= valid_time) por estacion
    df = df.sort_values("valid")
    df = df.groupby("station", as_index=False).last()

    observations = []
    for _, row in df.iterrows():
        def _get(col):
            val = row.get(col)
            if val is None or (isinstance(val, float) and np.isnan(val)):
                return None
            return val

        observations.append(
            MetarObs(
                station=row["station"],
                lon=float(row["lon"]),
                lat=float(row["lat"]),
                valid_utc=row["valid"].to_pydatetime(),
                tmpf=_get("tmpf"),
                dwpf=_get("dwpf"),
                drct=_get("drct"),
                sknt=_get("sknt"),
                skyc1=row.get("skyc1") if isinstance(row.get("skyc1"), str) else None,
                skyl1=_get("skyl1"),
            )
        )
    return observations


def filter_bbox(
    observations: List[MetarObs], lon_min: float, lon_max: float, lat_min: float, lat_max: float
) -> List[MetarObs]:
    return [
        o
        for o in observations
        if lon_min <= o.lon <= lon_max and lat_min <= o.lat <= lat_max
    ]
