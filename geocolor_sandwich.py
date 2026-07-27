#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
geocolor_sandwich.py
=====================

Genera un ploteo satelital estilo "sandwich" (GeoColor: CH02 visible en
escala de grises + CH13 IR realzado con colormap de temperatura de tope
de nube) para GOES-East, con observaciones de estaciones ASOS
superpuestas (temperatura, punto de rocio y viento).

Pensado para correr en VSCode + Miniconda3.

Uso rapido
----------
    conda activate satellite-pro
    python geocolor_sandwich.py

Por defecto plotea la hora MAS RECIENTE disponible de GOES-East sobre
Argentina. Podes cambiar la fecha/hora, el dominio y la red de
estaciones editando la seccion "CONFIGURACION" mas abajo, o pasando
argumentos por linea de comandos (ver ``python geocolor_sandwich.py -h``).

Autor del plot / watermark: Maxi Ciccolella
"""

from __future__ import annotations

import argparse
import io
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
import xarray as xr
from matplotlib import patheffects as pe
from matplotlib.patches import Rectangle
from matplotlib import font_manager as fm
from metpy.calc import wind_components
from metpy.units import units

from sandwich_colormap import (
    SANDWICH_COLORS_HEX,
    SANDWICH_STOPS_C,
    SANDWICH_THRESHOLD_C,
    build_sandwich_colormap,
    colorize_brightness_temp,
)

try:
    from goes2go import GOES
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Falta el paquete 'goes2go'. Instala las dependencias con:\n"
        "    conda env create -f environment.yml\n"
        "    conda activate satellite-pro\n"
        f"(detalle: {exc})"
    )


# =============================================================================
# CONFIGURACION -- Editar aca segun lo que se quiera plotear
# =============================================================================

# --- Fecha/hora objetivo ----------------------------------------------------
# Poner en None para usar la ultima imagen disponible (recomendado).
# Si se especifica, la hora se interpreta en la zona horaria ART
# (America/Argentina/Buenos_Aires, UTC-3, sin horario de verano).
# Ejemplo: datetime(2026, 7, 27, 12, 50)
TARGET_DATETIME_LOCAL: datetime | None = None

LOCAL_TZ_NAME = "America/Argentina/Buenos_Aires"
LOCAL_TZ_LABEL = "ART"  # etiqueta que aparece en el titulo

# --- Satelite / producto GOES ----------------------------------------------
GOES_SATELLITE = 19          # GOES-19 es el GOES-East operativo actual
GOES_LABEL = "GOES-East"     # texto fijo para el titulo (no cambia con el nro real)
GOES_DOMAIN = "F"            # Full Disk (necesario para cubrir Sudamerica)
GOES_PRODUCT = "ABI-L2-MCMIP"

# --- Region a plotear (bounding box lat/lon) --------------------------------
LAT_MIN, LAT_MAX = -56.0, -20.0
LON_MIN, LON_MAX = -75.0, -52.0

# --- Estaciones ASOS ---------------------------------------------------------
ASOS_NETWORK = "AR__ASOS"    # red de estaciones (Argentina)
ASOS_WINDOW_MINUTES = 75     # ventana hacia atras para buscar el ultimo dato
                             # (las rutinarias ASOS son horarias; se deja
                             # margen amplio para no perder el ultimo reporte)

# --- Watermark ---------------------------------------------------------------
WATERMARK_TEXT = "Maxi Ciccolella"

# --- Salida -------------------------------------------------------------------
OUTPUT_DIR = Path(__file__).parent / "output"
GOES_CACHE_DIR = Path(__file__).parent / "goes_data"

# =============================================================================
# FIN DE LA CONFIGURACION
# =============================================================================


FONT_CANDIDATES = ["Arial", "Liberation Sans", "Helvetica", "DejaVu Sans"]


def _configure_fonts() -> str:
    """Elige la primera fuente tipo Arial disponible en el sistema."""
    available = {f.name for f in fm.fontManager.ttflist}
    for name in FONT_CANDIDATES:
        if name in available:
            plt.rcParams["font.family"] = name
            return name
    plt.rcParams["font.family"] = "sans-serif"
    return "sans-serif"


@dataclass
class SceneData:
    """Contenedor con todo lo necesario para armar el plot."""

    rgb_gray: np.ndarray       # (H, W) escala de grises 0-1 (CH02)
    ir_rgba: np.ndarray        # (H, W, 4) colormap IR con alpha
    crs: ccrs.Projection       # CRS geostacionario nativo del archivo
    extent_geos: tuple         # (xmin, xmax, ymin, ymax) en metros (crs nativo)
    scan_time_utc: datetime    # hora de inicio de barrido (UTC)


# -----------------------------------------------------------------------------
# 1. Descarga y recorte de datos GOES
# -----------------------------------------------------------------------------
def _lat_lon_to_scan_angles(lat, lon, proj_info):
    """Convierte lat/lon (deg) a angulos de escaneo ABI (rad).

    Implementacion basada en el PUG-L1b (seccion 5.1.2.8.1), igual a la
    utilizada internamente por goes2go.tools.lat_lon_to_scan_angles.
    """
    lat = np.radians(lat)
    lon = np.radians(lon)

    r_eq = float(proj_info.semi_major_axis)
    r_pol = float(proj_info.semi_minor_axis)
    H = float(proj_info.perspective_point_height) + r_eq
    e2 = 1 - (r_pol**2 / r_eq**2)
    lambda_0 = np.radians(float(proj_info.longitude_of_projection_origin))

    phi_c = np.arctan((r_pol**2 / r_eq**2) * np.tan(lat))
    r_c = r_pol / np.sqrt(1 - e2 * np.cos(phi_c) ** 2)

    s_x = H - r_c * np.cos(phi_c) * np.cos(lon - lambda_0)
    s_y = -r_c * np.cos(phi_c) * np.sin(lon - lambda_0)
    s_z = r_c * np.sin(phi_c)

    y = np.arctan(s_z / s_x)
    x = np.arcsin(-s_y / np.sqrt(s_x**2 + s_y**2 + s_z**2))
    return x, y


def _build_geos_crs(proj_info):
    """Construye el CRS ``cartopy.crs.Geostationary`` desde el netCDF."""
    globe = ccrs.Globe(
        ellipse=None,
        semimajor_axis=float(proj_info.semi_major_axis),
        semiminor_axis=float(proj_info.semi_minor_axis),
    )
    crs = ccrs.Geostationary(
        central_longitude=float(proj_info.longitude_of_projection_origin),
        satellite_height=float(proj_info.perspective_point_height),
        globe=globe,
        sweep_axis=str(proj_info.sweep_angle_axis),
    )
    return crs


def fetch_goes_scene(target_utc: datetime) -> SceneData:
    """Descarga (o reutiliza) el archivo GOES mas cercano a ``target_utc``.

    Recorta el dataset a la region definida por LAT/LON MIN/MAX antes de
    procesar nada, para evitar manipular el disco completo (~300 MB).
    """
    print(f"[GOES] Buscando escena mas cercana a {target_utc:%Y-%m-%d %H:%M} UTC "
          f"(satelite GOES-{GOES_SATELLITE}, dominio {GOES_DOMAIN})...")

    # goes2go compara contra timestamps "naive" (sin tz) internamente,
    # por lo que se le pasa el datetime UTC sin tzinfo.
    target_naive = target_utc.replace(tzinfo=None)

    G = GOES(satellite=GOES_SATELLITE, product=GOES_PRODUCT, domain=GOES_DOMAIN)
    ds = G.nearesttime(
        target_naive,
        within=timedelta(hours=2),
        save_dir=GOES_CACHE_DIR,
        download=True,
        overwrite=False,
        return_as="xarray",
        ignore_missing=True,
    )
    if ds is None:
        raise RuntimeError(
            "No se encontraron archivos GOES cerca de la fecha solicitada. "
            "Probar con otra fecha/hora."
        )

    proj_info = ds["goes_imager_projection"]

    # Recorte por bounding box (en angulos de escaneo, radianes)
    xs, ys = [], []
    for lat in (LAT_MIN, LAT_MAX):
        for lon in (LON_MIN, LON_MAX):
            x, y = _lat_lon_to_scan_angles(lat, lon, proj_info)
            xs.append(float(x))
            ys.append(float(y))
    pad = 0.003  # pequeno margen en radianes
    x_lo, x_hi = min(xs) - pad, max(xs) + pad
    y_lo, y_hi = min(ys) - pad, max(ys) + pad

    ds_sub = ds.sel(x=slice(x_lo, x_hi), y=slice(y_hi, y_lo))
    if ds_sub.x.size == 0 or ds_sub.y.size == 0:
        raise RuntimeError("El recorte por region no devolvio datos. Revisar bbox.")

    ch02 = ds_sub["CMI_C02"].values.astype(np.float32)     # reflectancia 0-1
    ch13_k = ds_sub["CMI_C13"].values.astype(np.float32)    # brillo en Kelvin
    ch13_c = ch13_k - 273.15

    # Realce simple del visible (similar a lo usado en GeoColor/TrueColor).
    # Gamma=2.2 da un buen contraste entre nubes, terreno y oceano.
    gray = np.clip(ch02, 0, 1)
    gray = np.power(gray, 1 / 2.2)

    ir_rgba = colorize_brightness_temp(ch13_c)

    crs = _build_geos_crs(proj_info)
    sat_h = float(proj_info.perspective_point_height)
    x_m = ds_sub.x.values * sat_h
    y_m = ds_sub.y.values * sat_h
    extent_geos = (x_m.min(), x_m.max(), y_m.min(), y_m.max())

    scan_time = pd.to_datetime(ds_sub.t.values).to_pydatetime()
    if scan_time.tzinfo is None:
        scan_time = scan_time.replace(tzinfo=timezone.utc)

    print(f"[GOES] Escena obtenida: {scan_time:%Y-%m-%d %H:%M} UTC "
          f"({gray.shape[1]}x{gray.shape[0]} px)")

    return SceneData(
        rgb_gray=gray,
        ir_rgba=ir_rgba,
        crs=crs,
        extent_geos=extent_geos,
        scan_time_utc=scan_time,
    )


# -----------------------------------------------------------------------------
# 2. Descarga de observaciones ASOS
# -----------------------------------------------------------------------------
def fetch_asos_observations(target_utc: datetime) -> pd.DataFrame:
    """Descarga las observaciones ASOS mas recientes cerca de ``target_utc``."""
    start = target_utc - timedelta(minutes=ASOS_WINDOW_MINUTES)
    end = target_utc + timedelta(minutes=5)

    url = (
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?"
        f"network={ASOS_NETWORK}&data=tmpf,dwpf,drct,sknt,skyc1&"
        f"year1={start.year}&month1={start.month}&day1={start.day}"
        f"&hour1={start.hour}&minute1={start.minute}&"
        f"year2={end.year}&month2={end.month}&day2={end.day}"
        f"&hour2={end.hour}&minute2={end.minute}&"
        "tz=UTC&format=onlycomma&latlon=yes&elev=yes&missing=M"
        "&trace=0.0001&direct=no&report_type=3"
    )

    print(f"[ASOS] Descargando observaciones de la red {ASOS_NETWORK}...")
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()

    df = pd.read_csv(io.StringIO(resp.text), na_values=["M"])
    if df.empty:
        print("[ASOS] Advertencia: no se recibieron observaciones.")
        return df

    df["valid"] = pd.to_datetime(df["valid"])
    df = df.sort_values("valid").groupby("station", as_index=False).tail(1)
    df = df.reset_index(drop=True)

    df["tmpc"] = (df["tmpf"] - 32) * 5 / 9
    df["dwpc"] = (df["dwpf"] - 32) * 5 / 9

    # Filtrar dentro del bbox de interes (por si la red incluye estaciones lejanas)
    df = df[
        (df["lat"] >= LAT_MIN) & (df["lat"] <= LAT_MAX)
        & (df["lon"] >= LON_MIN) & (df["lon"] <= LON_MAX)
    ].reset_index(drop=True)

    print(f"[ASOS] {len(df)} estaciones con datos.")
    return df


# -----------------------------------------------------------------------------
# 3. Ploteo de estaciones (simplificado, estilo imagen de referencia)
# -----------------------------------------------------------------------------
def plot_stations(ax, obs: pd.DataFrame) -> None:
    if obs.empty:
        return

    data_crs = ccrs.PlateCarree()
    lons = obs["lon"].to_numpy()
    lats = obs["lat"].to_numpy()
    tmpc = obs["tmpc"].to_numpy()
    dwpc = obs["dwpc"].to_numpy()
    drct = obs["drct"].to_numpy()
    sknt = obs["sknt"].to_numpy()

    # Circulo blanco con borde negro en cada estacion
    ax.scatter(
        lons, lats,
        s=26, facecolor="white", edgecolor="black", linewidth=0.7,
        transform=data_crs, zorder=12,
    )

    offset_transform = data_crs._as_mpl_transform(ax)

    for lon, lat, t, d in zip(lons, lats, tmpc, dwpc):
        if np.isfinite(t):
            ax.annotate(
                f"{t:.0f}",
                xy=(lon, lat), xycoords=offset_transform,
                xytext=(-6, 4), textcoords="offset points",
                color="#E60000", fontsize=6.3, fontweight="bold",
                ha="right", va="bottom", zorder=13,
            )
        if np.isfinite(d):
            ax.annotate(
                f"{d:.0f}",
                xy=(lon, lat), xycoords=offset_transform,
                xytext=(-6, -4), textcoords="offset points",
                color="#1E9E1E", fontsize=6.3, fontweight="bold",
                ha="right", va="top", zorder=13,
            )

    valid_wind = np.isfinite(sknt) & np.isfinite(drct) & (sknt > 0)
    if valid_wind.any():
        u, v = wind_components(
            sknt[valid_wind] * units.knot, drct[valid_wind] * units.degree
        )
        ax.barbs(
            lons[valid_wind], lats[valid_wind], u.m, v.m,
            length=4.3, linewidth=0.55, transform=data_crs, zorder=11,
            barb_increments=dict(half=5, full=10, flag=50),
        )


# -----------------------------------------------------------------------------
# 4. Armado de la figura completa
# -----------------------------------------------------------------------------
def make_plot(scene: SceneData, obs: pd.DataFrame, local_dt: datetime,
              out_path: Path, font_used: str) -> None:
    fig = plt.figure(figsize=(9.2, 10.2), dpi=150)
    fig.patch.set_facecolor("#dadada")

    # Ejes principales del mapa (mismo CRS que los datos -> imshow rapido)
    ax = fig.add_axes([0.06, 0.065, 0.80, 0.845], projection=scene.crs)
    ax.set_facecolor("black")

    # --- Capa 1: visible en escala de grises -------------------------------
    ax.imshow(
        scene.rgb_gray, cmap="gray", vmin=0, vmax=1,
        origin="upper", extent=scene.extent_geos, transform=scene.crs,
        interpolation="nearest", zorder=1,
    )

    # --- Capa 2: IR realzado (sandwich) -------------------------------------
    ax.imshow(
        scene.ir_rgba, origin="upper", extent=scene.extent_geos,
        transform=scene.crs, interpolation="nearest", zorder=2,
    )

    # --- Limites geograficos --------------------------------------------------
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=ccrs.PlateCarree())

    # --- Limites politicos ----------------------------------------------------
    ax.add_feature(cfeature.COASTLINE.with_scale("10m"), edgecolor="white",
                    linewidth=1.1, zorder=6)
    ax.add_feature(cfeature.BORDERS.with_scale("10m"), edgecolor="white",
                    linewidth=1.1, zorder=6)
    ax.add_feature(cfeature.STATES.with_scale("10m"), edgecolor="#8fdcdc",
                    linewidth=0.5, zorder=5)
    ax.add_feature(cfeature.LAKES.with_scale("10m"), edgecolor="#8fdcdc",
                    facecolor="none", linewidth=0.5, zorder=5)

    # --- Estaciones -------------------------------------------------------------
    plot_stations(ax, obs)

    # --- Marco blanco fino alrededor del panel ---------------------------------
    for spine in ax.spines.values():
        spine.set_edgecolor("white")
        spine.set_linewidth(1.4)
    ax.spines["geo"].set_edgecolor("white") if "geo" in ax.spines else None

    # --- Colorbar de temperatura de tope de nube --------------------------------
    cmap, norm, bounds = build_sandwich_colormap()
    cax = fig.add_axes([0.885, 0.10, 0.035, 0.80])
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cbar = fig.colorbar(sm, cax=cax, extend="both", ticks=bounds)
    cbar.ax.set_yticklabels([f"{b:.0f}" for b in bounds])
    cbar.outline.set_linewidth(0.8)
    cbar.ax.tick_params(labelsize=8)
    cbar.set_label(
        "Temperatura de topes de nube (°C)",
        rotation=270, labelpad=14, fontsize=9.5, fontweight="bold",
    )

    # --- Titulos (centrados arriba del panel, igual que la referencia) ---------
    title_line1 = f"{GOES_LABEL} CH02 + CH13"
    title_line2 = f"ASOS {local_dt:%Y-%m-%d %H:%M} {LOCAL_TZ_LABEL}"
    fig.text(
        0.46, 0.975, title_line1, ha="center", va="top",
        fontsize=14.5, fontweight="normal", family=font_used, color="black",
    )
    fig.text(
        0.46, 0.945, title_line2, ha="center", va="top",
        fontsize=12.5, fontweight="normal", family=font_used, color="black",
    )

    # --- Watermark: negro, negrita, contorno blanco fino ------------------------
    ax.text(
        0.985, 0.012, WATERMARK_TEXT,
        transform=ax.transAxes, ha="right", va="bottom",
        fontsize=11, fontweight="bold", color="black", family=font_used,
        zorder=20,
        path_effects=[pe.withStroke(linewidth=2.4, foreground="white")],
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=fig.get_facecolor())
    print(f"[OK] Imagen guardada en: {out_path.resolve()}")
    plt.close(fig)


# -----------------------------------------------------------------------------
# 5. Punto de entrada
# -----------------------------------------------------------------------------
def parse_args():
    parser = argparse.ArgumentParser(
        description="Genera un plot satelital GeoColor 'sandwich' (GOES-East "
                    "CH02+CH13) con estaciones ASOS superpuestas."
    )
    parser.add_argument(
        "--datetime", dest="dt_str", default=None,
        help="Fecha/hora local (ART) en formato 'YYYY-MM-DD HH:MM'. "
             "Si no se especifica, usa la ultima imagen disponible.",
    )
    parser.add_argument(
        "--network", dest="network", default=None,
        help=f"Red de estaciones ASOS/IEM a usar (default: {ASOS_NETWORK}).",
    )
    parser.add_argument(
        "--output", dest="output", default=None,
        help="Ruta del archivo PNG de salida.",
    )
    return parser.parse_args()


def main():
    global ASOS_NETWORK

    args = parse_args()
    if args.network:
        ASOS_NETWORK = args.network

    font_used = _configure_fonts()
    print(f"[FONT] Usando fuente: {font_used}")

    tz_local = ZoneInfo(LOCAL_TZ_NAME)

    if args.dt_str:
        local_dt = datetime.strptime(args.dt_str, "%Y-%m-%d %H:%M").replace(
            tzinfo=tz_local
        )
    elif TARGET_DATETIME_LOCAL is not None:
        local_dt = TARGET_DATETIME_LOCAL.replace(tzinfo=tz_local)
    else:
        local_dt = datetime.now(tz=tz_local)

    target_utc = local_dt.astimezone(timezone.utc)

    scene = fetch_goes_scene(target_utc)

    # Usamos la hora REAL del escaneo (convertida a ART) para el titulo,
    # para que coincida exactamente con la imagen ploteada.
    scan_local_dt = scene.scan_time_utc.astimezone(tz_local)

    obs = fetch_asos_observations(scene.scan_time_utc)

    if args.output:
        out_path = Path(args.output)
    else:
        stamp = scan_local_dt.strftime("%Y%m%d_%H%M")
        out_path = OUTPUT_DIR / f"sandwich_{ASOS_NETWORK}_{stamp}.png"

    make_plot(scene, obs, scan_local_dt, out_path, font_used)


if __name__ == "__main__":
    main()
