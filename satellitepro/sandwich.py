"""Composicion del producto 'sandwich': CH02 (visible, escala de grises)
como capa de brillo/textura + CH13 (IR, coloreado por temperatura de tope de
nube) como capa de color, fusionadas en el espacio HSV.

Esta es la tecnica clasica de "Sandwich RGB" usada por EUMETSAT/CIRA/RAMMB:
se toma el Hue y la Saturacion del producto IR coloreado, y el Value (brillo)
del canal visible de alta resolucion. Donde el IR no tiene color asignado
(nubes tibias / superficie, por encima de ``TEMP_WARM_C``) se deja pasar el
visible en escala de grises puro (saturacion 0), tal como en la imagen de
referencia.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import xarray as xr
from matplotlib.colors import rgb_to_hsv, hsv_to_rgb
from pyproj import CRS, Transformer

from .colormaps import build_ir_colormap, TEMP_WARM_C, TEMP_COLD_C, DEFAULT_CMAP_NAME


@dataclass
class SandwichResult:
    rgb: np.ndarray          # (ny, nx, 3) float en [0,1] -- imagen final
    lon: np.ndarray          # (ny, nx) longitudes
    lat: np.ndarray          # (ny, nx) latitudes
    x: np.ndarray            # coordenadas geoestacionarias x (rad)
    y: np.ndarray            # coordenadas geoestacionarias y (rad)
    tempc_ir: np.ndarray     # (ny, nx) temperatura IR en grados C (para referencia/debug)
    proj_params: dict
    cmap_name: str = DEFAULT_CMAP_NAME  # paleta de temperatura usada para colorear el IR
    variable: str = "sandwich"  # "sandwich" (CH02+CH13) o "IR" (solo CH13)
    invert_cmap: bool = False  # si la paleta se aplico invertida


def _geos_crs(proj_params: dict) -> CRS:
    return CRS.from_proj4(
        "+proj=geos +h={h} +a={a} +b={b} +lon_0={lon0} +sweep={sweep} +units=m +no_defs".format(
            h=proj_params["sat_height"],
            a=proj_params["semi_major_axis"],
            b=proj_params["semi_minor_axis"],
            lon0=proj_params["lon_origin"],
            sweep=proj_params["sweep"],
        )
    )


def bbox_to_geos_rad(lon_min, lon_max, lat_min, lat_max, proj_params: dict, pad_frac: float = 0.03):
    """Convierte un bbox lon/lat a un rango de coordenadas geoestacionarias
    (en radianes, como las usa el NetCDF de GOES-R), con un pequeno margen."""
    crs = _geos_crs(proj_params)
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    lons = [lon_min, lon_max]
    lats = np.linspace(lat_min, lat_max, 25)
    xs, ys = [], []
    for lon in np.linspace(lon_min, lon_max, 25):
        for lat in lats:
            x, y = transformer.transform(lon, lat)
            if np.isfinite(x) and np.isfinite(y):
                xs.append(x)
                ys.append(y)

    sat_h = proj_params["sat_height"]
    x_min_rad, x_max_rad = min(xs) / sat_h, max(xs) / sat_h
    y_min_rad, y_max_rad = min(ys) / sat_h, max(ys) / sat_h

    pad_x = (x_max_rad - x_min_rad) * pad_frac
    pad_y = (y_max_rad - y_min_rad) * pad_frac
    return (
        x_min_rad - pad_x,
        x_max_rad + pad_x,
        y_min_rad - pad_y,
        y_max_rad + pad_y,
    )


def geos_grid_to_lonlat(x_rad: np.ndarray, y_rad: np.ndarray, proj_params: dict):
    """Convierte una grilla 1D x/y (radianes geoestacionarios) a longitud y
    latitud 2D (usa la formula geometrica estandar GOES-R, vectorizada)."""
    sat_h = proj_params["sat_height"]
    r_eq = proj_params["semi_major_axis"]
    r_pol = proj_params["semi_minor_axis"]
    lon0 = np.deg2rad(proj_params["lon_origin"])
    H = sat_h + r_eq

    xx, yy = np.meshgrid(x_rad, y_rad)

    a = np.sin(xx) ** 2 + (np.cos(xx) ** 2) * (
        np.cos(yy) ** 2 + (r_eq / r_pol) ** 2 * np.sin(yy) ** 2
    )
    b = -2 * H * np.cos(xx) * np.cos(yy)
    c = H ** 2 - r_eq ** 2

    with np.errstate(invalid="ignore"):
        disc = b ** 2 - 4 * a * c
        disc = np.where(disc < 0, np.nan, disc)
        r_s = (-b - np.sqrt(disc)) / (2 * a)

        s_x = r_s * np.cos(xx) * np.cos(yy)
        s_y = -r_s * np.sin(xx)
        s_z = r_s * np.cos(xx) * np.sin(yy)

        lat = np.arctan((r_eq / r_pol) ** 2 * s_z / np.sqrt((H - s_x) ** 2 + s_y ** 2))
        lon = lon0 - np.arctan(s_y / (H - s_x))

    return np.rad2deg(lon), np.rad2deg(lat)


def build_sandwich(
    ds_vis: xr.Dataset,
    ds_ir: xr.Dataset,
    proj_params: dict,
    lon_min: float,
    lon_max: float,
    lat_min: float,
    lat_max: float,
    ir_temp_warm_c: float = TEMP_WARM_C,
    ir_temp_cold_c: float = TEMP_COLD_C,
    vis_gamma: float = 0.85,
    cmap_name: str = DEFAULT_CMAP_NAME,
    invert_cmap: bool = False,
) -> SandwichResult:
    """Genera la imagen sandwich recortada al bbox solicitado.

    - ``ds_vis``: dataset abierto de CH02 (variable ``CMI``, reflectancia).
    - ``ds_ir``:  dataset abierto de CH13 (variable ``CMI``, Kelvin).
    - ``cmap_name``: paleta de temperatura de tope de nube a usar para
      colorear el IR (ver ``satellitepro.colormaps.CMAP_LUTS`` /
      ``CMAP_MPL_NAMES``).
    - ``invert_cmap``: invierte el orden de colores de la paleta elegida
      (los niveles de temperatura no cambian).
    - El recorte se hace en el espacio nativo geoestacionario (x/y en
      radianes) para evitar reproyecciones costosas de la grilla completa.
    """
    x_min, x_max, y_min, y_max = bbox_to_geos_rad(lon_min, lon_max, lat_min, lat_max, proj_params)

    ir_crop = ds_ir.sel(x=slice(x_min, x_max), y=slice(y_max, y_min))
    vis_crop = ds_vis.sel(x=slice(x_min, x_max), y=slice(y_max, y_min))

    # Interpolamos el visible (mayor resolucion) sobre la grilla del IR para
    # mantener un tamano de imagen manejable, preservando el detalle visual
    # relativo entre ambos canales (igual resultado visual, mucho mas rapido).
    vis_on_ir = vis_crop["CMI"].interp(x=ir_crop.x, y=ir_crop.y, method="linear")

    vis = vis_on_ir.values.astype(np.float32)
    ir_k = ir_crop["CMI"].values.astype(np.float32)

    lon2d, lat2d = geos_grid_to_lonlat(ir_crop.x.values, ir_crop.y.values, proj_params)

    # Los pixeles cercanos al "limbo" del disco (borde del planeta visto por
    # el satelite) pueden caer fuera del globo terraqueo y devuelven NaN en
    # la conversion geometrica. matplotlib no admite coordenadas no finitas
    # en pcolormesh, asi que los empujamos bien afuera del encuadre pedido
    # (quedan recortados por `set_extent`, sin afectar el resto de la imagen).
    invalid = ~np.isfinite(lon2d) | ~np.isfinite(lat2d)
    if invalid.any():
        lon2d = np.where(invalid, lon_min - 10.0, lon2d)
        lat2d = np.where(invalid, lat_min - 10.0, lat2d)

    # --- Capa de brillo (Value) desde el visible ---
    vis = np.clip(vis, 0.0, 1.0)
    vis = np.nan_to_num(vis, nan=0.0)
    value = np.clip(vis, 0.0, 1.0) ** vis_gamma

    # --- Capa de color (Hue/Sat) desde el IR ---
    ir_c = ir_k - 273.15
    cmap, vmin, vmax, _ticks = build_ir_colormap(cmap_name=cmap_name, invert=invert_cmap)
    norm = np.clip((ir_c - vmin) / (vmax - vmin), 0.0, 1.0)
    ir_rgb = cmap(norm)[..., :3]

    hsv_ir = rgb_to_hsv(ir_rgb)
    hue = hsv_ir[..., 0]
    sat = hsv_ir[..., 1]

    # Solo coloreamos donde la nube es lo bastante fria (por debajo del
    # extremo "tibio" de la LUT); en el resto dejamos el visible en gris puro
    # (saturacion 0), igual que en la referencia GeoColor.
    is_cold = ir_c <= ir_temp_warm_c
    sat_final = np.where(is_cold, sat, 0.0)
    hue_final = np.where(is_cold, hue, 0.0)

    hsv_final = np.stack([hue_final, sat_final, value], axis=-1)
    rgb_final = hsv_to_rgb(hsv_final)
    rgb_final = np.clip(rgb_final, 0.0, 1.0)

    return SandwichResult(
        rgb=rgb_final,
        lon=lon2d,
        lat=lat2d,
        x=ir_crop.x.values,
        y=ir_crop.y.values,
        tempc_ir=ir_c,
        proj_params=proj_params,
        cmap_name=cmap_name,
        variable="sandwich",
        invert_cmap=invert_cmap,
    )


def build_ir_only(
    ds_ir: xr.Dataset,
    proj_params: dict,
    lon_min: float,
    lon_max: float,
    lat_min: float,
    lat_max: float,
    cmap_name: str = DEFAULT_CMAP_NAME,
    invert_cmap: bool = False,
) -> SandwichResult:
    """Genera el producto de solo temperatura de tope de nube (canal IR
    CH13), sin combinar con el visible.

    A diferencia de ``build_sandwich``, aca la paleta se aplica a **toda**
    la imagen (no solo a las nubes frias): es el clasico "realce IR" de
    temperatura de brillo, util para ver de noche o cuando no se necesita el
    contexto de textura del visible.

    No requiere descargar el canal visible (CH02), por lo que es mas rapido
    y liviano que ``build_sandwich``.
    """
    x_min, x_max, y_min, y_max = bbox_to_geos_rad(lon_min, lon_max, lat_min, lat_max, proj_params)

    ir_crop = ds_ir.sel(x=slice(x_min, x_max), y=slice(y_max, y_min))
    ir_k = ir_crop["CMI"].values.astype(np.float32)

    lon2d, lat2d = geos_grid_to_lonlat(ir_crop.x.values, ir_crop.y.values, proj_params)

    invalid = ~np.isfinite(lon2d) | ~np.isfinite(lat2d)
    if invalid.any():
        lon2d = np.where(invalid, lon_min - 10.0, lon2d)
        lat2d = np.where(invalid, lat_min - 10.0, lat2d)

    ir_c = ir_k - 273.15
    cmap, vmin, vmax, _ticks = build_ir_colormap(cmap_name=cmap_name, invert=invert_cmap)
    norm = np.clip((ir_c - vmin) / (vmax - vmin), 0.0, 1.0)
    rgb_final = np.clip(cmap(norm)[..., :3], 0.0, 1.0)

    return SandwichResult(
        rgb=rgb_final,
        lon=lon2d,
        lat=lat2d,
        x=ir_crop.x.values,
        y=ir_crop.y.values,
        tempc_ir=ir_c,
        proj_params=proj_params,
        cmap_name=cmap_name,
        variable="IR",
        invert_cmap=invert_cmap,
    )
