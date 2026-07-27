"""
sandwich_colormap.py
=====================

Colormap "arcoiris" (rainbow enhancement) utilizada en los productos
satelitales tipo "sandwich" (GeoColor + IR realzado).

La escala representa la Temperatura de Topes de Nube (°C), calculada a
partir del canal IR limpio (CH13, ~10.3 um) de GOES ABI convertido de
Kelvin a Celsius.

Convención de colores (de mas calido a mas frio):
    -20 C -> gris/beige claro (limite superior, transicion con el visible)
    -30 C -> rojo
    -40 C -> naranja
    -50 C -> amarillo
    -60 C -> verde
    -70 C -> cian
    -80 C -> azul
    -90 C -> violeta
    < -90 C -> gris oscuro (overshooting tops / tapes extremos)

Solo los pixeles con temperatura de brillo <= -20 C se colorean; el resto
de la escena permanece en escala de grises (canal visible CH02), logrando
el efecto "sandwich" (IR frio superpuesto sobre el visible/IR calido).
"""

from __future__ import annotations

import matplotlib.colors as mcolors
import numpy as np

# ---------------------------------------------------------------------------
# Paleta de la escala de temperatura de topes de nube (°C)
# ---------------------------------------------------------------------------
# Los "stops" van de -20 (calido/limite) a -90 (frio) de 10 en 10 grados,
# tal cual lo solicitado. Se define tambien un color de "extend" para
# temperaturas mas frias que -90 C.
SANDWICH_STOPS_C = [-20, -30, -40, -50, -60, -70, -80, -90]

# Colores de cada INTERVALO entre dos stops consecutivos (de mas calido a
# mas frio). Con 8 "stops" (limites) hay 7 intervalos/colores:
#   (-30,-20] -> beige   (-40,-30] -> rojo    (-50,-40] -> naranja
#   (-60,-50] -> amarillo (-70,-60] -> verde  (-80,-70] -> cian
#   (-90,-80] -> azul
SANDWICH_COLORS_HEX = [
    "#ECE9E0",  # (-30, -20] : gris/beige muy claro
    "#D6161B",  # (-40, -30] : rojo
    "#F58A1F",  # (-50, -40] : naranja
    "#FFF200",  # (-60, -50] : amarillo
    "#22B14C",  # (-70, -60] : verde
    "#00C2CB",  # (-80, -70] : cian
    "#1D4FD8",  # (-90, -80] : azul
]

# Color para temperaturas mas frias que el ultimo stop (-90 C): overshoot /
# tapes extremos ("under" del BoundaryNorm).
SANDWICH_EXTEND_COLOR = "#5B2C87"  # violeta oscuro (overshooting tops)
SANDWICH_OVER_COLOR = "#F2F0E9"    # gris/beige clarito (no deberia usarse,
                                    # queda por encima del umbral -20 C)

# Temperatura umbral (C) por encima de la cual la escena queda en B/N.
SANDWICH_THRESHOLD_C = -20.0


def build_sandwich_colormap():
    """Construye el ``ListedColormap``/``BoundaryNorm`` de la escala IR.

    Returns
    -------
    cmap : matplotlib.colors.ListedColormap
    norm : matplotlib.colors.BoundaryNorm
    bounds : list[float]
        Limites (de mas frio a mas calido) usados por el norm, en Celsius.
    """
    # Bounds de mas frio a mas calido para que BoundaryNorm funcione con
    # valores crecientes (matplotlib requiere bounds estrictamente
    # crecientes). Se construye en Celsius creciente.
    bounds = list(reversed(SANDWICH_STOPS_C))  # [-90, -80, ..., -20] (8 limites)
    colors = list(reversed(SANDWICH_COLORS_HEX))  # 7 colores (uno por intervalo)

    cmap = mcolors.ListedColormap(colors, name="sandwich_ir")
    cmap.set_under(SANDWICH_EXTEND_COLOR)  # mas frio que -90 C
    cmap.set_over(SANDWICH_OVER_COLOR)     # no deberia usarse (threshold es -20)

    norm = mcolors.BoundaryNorm(bounds, cmap.N, clip=False)
    return cmap, norm, bounds


def colorize_brightness_temp(bt_celsius: np.ndarray) -> np.ndarray:
    """Convierte un array de temperatura de brillo (C) en imagen RGBA.

    Pixeles con ``bt_celsius > SANDWICH_THRESHOLD_C`` (nubes calidas /
    superficie) se marcan como totalmente transparentes (alpha=0) para
    que se vea el canal visible en escala de grises debajo.

    Parameters
    ----------
    bt_celsius : np.ndarray
        Temperatura de brillo del canal IR (CH13) en grados Celsius.

    Returns
    -------
    rgba : np.ndarray
        Array (H, W, 4) en floats 0-1 listo para ``ax.imshow``.
    """
    cmap, norm, _ = build_sandwich_colormap()

    rgba = cmap(norm(bt_celsius))
    rgba = np.asarray(rgba, dtype=float)

    warm_mask = bt_celsius > SANDWICH_THRESHOLD_C
    rgba[..., 3] = np.where(warm_mask, 0.0, 1.0)

    # NaNs (fuera de escena / sin datos) -> transparente
    nan_mask = ~np.isfinite(bt_celsius)
    rgba[nan_mask, 3] = 0.0

    return rgba
