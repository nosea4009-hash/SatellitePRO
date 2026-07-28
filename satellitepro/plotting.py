"""Generacion de la figura final: producto sandwich + mapa + observaciones
ASOS/METAR + colorbar de temperatura + titulo + watermark, replicando el
estilo visual de referencia (recuadro blanco fino, texto en Arial/Liberation
Sans, colorbar con ticks de 10 en 10 grados, watermark en la esquina
inferior derecha).
"""

from __future__ import annotations

import datetime as dt
from typing import List, Optional

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import patheffects
from matplotlib.colors import Normalize

from .colormaps import build_ir_colormap
from .metar_data import MetarObs
from .provinces import load_province_boundaries
from .sandwich import SandwichResult

# ---------------------------------------------------------------------------
# Tipografia: usamos Liberation Sans como sustituto metricamente compatible
# de Arial (no disponible de forma nativa en Linux). Si el sistema tuviera
# Arial instalada, matplotlib la preferira automaticamente por el orden de
# `font.family`.
# ---------------------------------------------------------------------------
def _register_fonts() -> str:
    """Registra fuentes tipo Arial disponibles en el sistema y configura
    ``font.family`` con la mejor opcion encontrada, sin generar warnings por
    familias ausentes.

    Orden de preferencia: Arial (si esta instalada en el sistema) ->
    Liberation Sans (sustituto metricamente compatible, incluido en la
    mayoria de distros Linux) -> Helvetica -> DejaVu Sans (fallback de
    matplotlib, siempre disponible).
    """
    liberation_paths = [
        "/usr/share/fonts/liberation-sans/LiberationSans-Regular.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Italic.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-BoldItalic.ttf",
    ]
    for path in liberation_paths:
        try:
            fm.fontManager.addfont(path)
        except Exception:
            pass

    available = {f.name for f in fm.fontManager.ttflist}
    preferred_order = ["Arial", "Liberation Sans", "Helvetica", "DejaVu Sans"]
    family_list = [name for name in preferred_order if name in available] or ["DejaVu Sans"]

    plt.rcParams["font.family"] = family_list
    return family_list[0]


ACTIVE_FONT = _register_fonts()


def _sky_color(skyc1: Optional[str]) -> str:
    return {
        "SKC": "white",
        "CLR": "white",
        "NSC": "white",
        "FEW": "white",
        "SCT": "white",
        "BKN": "white",
        "OVC": "white",
        "VV": "white",
    }.get((skyc1 or "").upper(), "white")


def _draw_station(ax, obs: MetarObs, transform):
    """Dibuja un marcador de estacion estilo METAR: circulo blanco con borde
    negro, temperatura en rojo (arriba-izq) y punto de rocio en verde
    (abajo-izq), en grados Celsius, mas una pequena barba de viento si hay
    datos de viento disponibles."""
    lon, lat = obs.lon, obs.lat

    ax.plot(
        lon,
        lat,
        marker="o",
        markersize=5,
        markerfacecolor="white",
        markeredgecolor="black",
        markeredgewidth=0.8,
        transform=transform,
        zorder=6,
    )

    outline = [patheffects.withStroke(linewidth=1.6, foreground="black")]

    if obs.tmpc is not None:
        ax.text(
            lon - 0.12,
            lat + 0.10,
            f"{obs.tmpc:.0f}",
            color="#ff2b2b",
            fontsize=6.2,
            fontweight="bold",
            ha="right",
            va="bottom",
            transform=transform,
            zorder=7,
            path_effects=outline,
        )

    if obs.dwpc is not None:
        ax.text(
            lon - 0.12,
            lat - 0.10,
            f"{obs.dwpc:.0f}",
            color="#33cc33",
            fontsize=6.2,
            fontweight="bold",
            ha="right",
            va="top",
            transform=transform,
            zorder=7,
            path_effects=outline,
        )

    if obs.sknt is not None and obs.drct is not None and obs.sknt > 0:
        u = -obs.sknt * np.sin(np.deg2rad(obs.drct))
        v = -obs.sknt * np.cos(np.deg2rad(obs.drct))
        ax.barbs(
            [lon],
            [lat],
            [u],
            [v],
            length=4.2,
            linewidth=0.6,
            color="white",
            transform=transform,
            zorder=6,
        )


def plot_sandwich(
    sandwich: SandwichResult,
    lon_min: float,
    lon_max: float,
    lat_min: float,
    lat_max: float,
    valid_time_utc: dt.datetime,
    local_tz_name: str,
    local_time_abbrev: str,
    metar_obs: Optional[List[MetarObs]] = None,
    satellite_label: str = "GOES-East",
    channel_label: str = "CH02 + CH13",
    watermark_text: str = "Maxi Ciccolella",
    output_path: str = "output/sandwich.png",
    figsize=(11, 11),
    dpi: int = 150,
    show_provinces: bool = True,
    provinces_geojson_path: Optional[str] = None,
):
    """Renderiza la figura final y la guarda en ``output_path``."""
    import zoneinfo

    proj_map = ccrs.PlateCarree()
    fig = plt.figure(figsize=figsize, dpi=dpi, facecolor="white")
    ax = fig.add_axes([0.06, 0.05, 0.80, 0.86], projection=proj_map)
    ax.set_extent([lon_min, lon_max, lat_min, lat_max], crs=proj_map)

    ax.pcolormesh(
        sandwich.lon,
        sandwich.lat,
        sandwich.rgb[:-1, :-1, :],
        transform=proj_map,
        shading="flat",
        zorder=1,
    )

    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="white", linewidth=1.1, zorder=3)
    ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="white", linewidth=0.5, zorder=3)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="cyan", linewidth=0.6, zorder=3)
    ax.add_feature(cfeature.LAKES.with_scale("50m"), edgecolor="cyan", facecolor="none", linewidth=0.5, zorder=3)

    # --- Limites provinciales de Argentina (GeoJSON propio, simplemaps.com) ---
    # Se dibujan aparte de cfeature.STATES (que solo cubre EE.UU./Canada) para
    # tener fronteras interprovinciales precisas dentro de Argentina.
    if show_provinces:
        for ring in load_province_boundaries(provinces_geojson_path):
            lons = [pt[0] for pt in ring]
            lats = [pt[1] for pt in ring]
            ax.plot(
                lons,
                lats,
                color="white",
                linewidth=0.5,
                transform=proj_map,
                zorder=3,
            )

    if metar_obs:
        for obs in metar_obs:
            _draw_station(ax, obs, proj_map)

    ax.set_xticks([])
    ax.set_yticks([])

    # --- Recuadro blanco fino alrededor del plot ---
    # Se dibuja como un rectangulo a nivel de figura (en vez de usar los
    # "spines" del axes) para garantizar que quede visible por encima de la
    # imagen satelital independientemente del backend/proyeccion usada.
    ax_pos = ax.get_position()
    frame = plt.Rectangle(
        (ax_pos.x0, ax_pos.y0),
        ax_pos.width,
        ax_pos.height,
        transform=fig.transFigure,
        fill=False,
        edgecolor="white",
        linewidth=1.6,
        zorder=10,
    )
    fig.add_artist(frame)

    # --- Colorbar de temperatura IR (misma paleta usada en la composicion) ---
    cmap, vmin, vmax, ticks = build_ir_colormap(cmap_name=sandwich.cmap_name, invert=sandwich.invert_cmap)
    norm = Normalize(vmin=vmin, vmax=vmax)
    cax = fig.add_axes([0.885, 0.08, 0.028, 0.80])
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cbar = fig.colorbar(sm, cax=cax, extend="both", ticks=ticks)
    # Sin invertir: el extremo "tibio" (-20) queda arriba y el extremo mas
    # frio (-90) abajo, igual que en la imagen de referencia.
    cbar.ax.tick_params(labelsize=9, color="black")
    cbar.outline.set_linewidth(0.8)
    cbar.set_label(
        "Temperatura de topes de nube (\u00b0C)",
        fontsize=10,
        rotation=270,
        labelpad=14,
        fontfamily=plt.rcParams["font.family"],
    )

    # --- Titulo (arriba, centrado sobre el plot) ---
    local_dt = valid_time_utc.astimezone(zoneinfo.ZoneInfo(local_tz_name))
    title_line1 = f"{satellite_label} {channel_label}"
    title_line2 = f"ASOS {local_dt.strftime('%Y-%m-%d %H:%M')} {local_time_abbrev}"

    fig.text(
        0.46,
        0.965,
        title_line1,
        ha="center",
        va="top",
        fontsize=15,
        color="black",
        fontfamily=plt.rcParams["font.family"],
    )
    fig.text(
        0.46,
        0.935,
        title_line2,
        ha="center",
        va="top",
        fontsize=13,
        color="black",
        fontfamily=plt.rcParams["font.family"],
    )

    # --- Watermark (esquina inferior derecha del plot) ---
    wm_outline = [patheffects.withStroke(linewidth=2.2, foreground="white")]
    ax.text(
        0.985,
        0.02,
        watermark_text,
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=11,
        fontweight="bold",
        color="black",
        fontfamily=plt.rcParams["font.family"],
        path_effects=wm_outline,
        zorder=8,
    )

    fig.savefig(output_path, dpi=dpi, facecolor="white")
    plt.close(fig)
    return output_path
