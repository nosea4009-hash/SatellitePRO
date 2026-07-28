"""Colormaps de temperatura de topes de nube (canal IR CH13) para el producto
sandwich.

Cada paleta se define como una LUT (tabla de colores) -- una lista de pares
``[byte, [r, g, b, a]]``, el formato clasico de "color stops" que usan
muchos visores satelitales web. En estas tablas, a medida que el "byte"
(indice de la tabla) aumenta, la temperatura de brillo representada disminuye
(es la convencion estandar en imagenes infrarrojas: cuanto mas fria la nube,
mas alto el valor de cuenta/indice).

Todas las paletas se anclan al mismo rango de temperatura real en grados
Celsius (los "niveles" son los mismos para cualquier paleta):
    - byte mas bajo  (15)  -> TEMP_WARM_C  (borde "tibio" desde el cual arranca
                                             el coloreado IR, por defecto -20 C)
    - byte mas alto  (254) -> TEMP_COLD_C  (extremo mas frio de la escala,
                                             por defecto -90 C)

Por encima de TEMP_WARM_C (nubes bajas/tibias o superficie) el producto
"sandwich" no aplica color: se deja el canal visible (CH02) en escala de
grises, tal cual se ve en el estilo GeoColor de referencia.

Paletas disponibles (ver ``CMAP_LUTS`` / ``CMAP_MPL_NAMES`` / ``--cmap`` en
``goes_sandwich.py``):
    - "IR_default": paleta original (grises -> cian/azul -> verde/amarillo
      -> rojo -> magenta -> violeta oscuro).
    - "IR_custom": paleta alternativa provista por el usuario (grises ->
      rosa palido -> naranjas/rojos -> amarillo/verde -> turquesas/celestes
      -> violeta -> rosa palido).
    - "nipy_spectral": paleta nativa de Matplotlib (arcoiris extendido).
      Se ve especialmente bien invertida (ver ``--invert-cmap``).

Cualquier paleta puede invertirse (mismos niveles de temperatura, orden de
colores al reves) pasando ``invert=True`` a ``build_ir_colormap`` (o
``--invert-cmap`` en la linea de comandos).
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import matplotlib as mpl
import numpy as np
from matplotlib.colors import Colormap, LinearSegmentedColormap

# ---------------------------------------------------------------------------
# LUTs de temperatura de topes de nube para CH13 (IR).
# Formato: [byte_0_255, [r, g, b, a]] (a en 0-255, no se usa para el cmap).
# ---------------------------------------------------------------------------
IR_LUT_DEFAULT: List[Tuple[int, Tuple[int, int, int, int]]] = [
    (15, (24, 24, 24, 255)),
    (33, (61, 61, 61, 255)),
    (52, (128, 128, 128, 255)),
    (70, (158, 158, 158, 255)),
    (125, (181, 181, 181, 255)),
    (135, (13, 192, 212, 255)),
    (144, (51, 128, 184, 255)),
    (150, (11, 11, 181, 255)),
    (159, (17, 199, 20, 255)),
    (168, (127, 224, 63, 255)),
    (177, (142, 227, 44, 255)),
    (186, (240, 236, 31, 255)),
    (195, (227, 164, 27, 255)),
    (205, (235, 2, 2, 255)),
    (214, (163, 10, 111, 255)),
    (236, (102, 4, 89, 255)),
    (254, (23, 0, 19, 255)),
]

IR_LUT_CUSTOM: List[Tuple[int, Tuple[int, int, int, int]]] = [
    (15, (0, 0, 0, 255)),
    (33, (61, 61, 61, 255)),
    (52, (145, 145, 145, 255)),
    (70, (158, 158, 158, 255)),
    (125, (181, 181, 181, 255)),
    (135, (227, 179, 179, 255)),
    (144, (204, 61, 36, 255)),
    (150, (204, 83, 50, 255)),
    (159, (222, 134, 42, 255)),
    (168, (240, 217, 72, 255)),
    (177, (210, 227, 77, 255)),
    (186, (0, 201, 34, 255)),
    (195, (82, 227, 145, 255)),
    (205, (74, 235, 181, 255)),
    (214, (92, 186, 212, 255)),
    (236, (145, 45, 186, 255)),
    (254, (224, 168, 215, 255)),
]

# Registro de paletas propias (LUT), seleccionables con ``--cmap <nombre>``.
CMAP_LUTS: Dict[str, List[Tuple[int, Tuple[int, int, int, int]]]] = {
    "IR_default": IR_LUT_DEFAULT,
    "IR_custom": IR_LUT_CUSTOM,
}

# Registro de paletas nativas de Matplotlib, seleccionables con el mismo
# ``--cmap <nombre>``. Se remapean a los mismos niveles de temperatura
# (-20 C a -90 C) que las paletas propias, para que la colorbar sea
# consistente sin importar la paleta elegida.
CMAP_MPL_NAMES = {
    "nipy_spectral": "nipy_spectral",
}

# Union de todos los nombres de paleta validos para --cmap.
CMAP_CHOICES = sorted(set(CMAP_LUTS) | set(CMAP_MPL_NAMES))

DEFAULT_CMAP_NAME = "IR_default"

# Alias retrocompatible (algunos modulos/notebooks viejos pueden referenciar
# el nombre original de la LUT).
IR_LUT_RAW = IR_LUT_DEFAULT

# Extremos de temperatura (deg C) que anclan todas las LUTs. Elegidos para
# que los ticks caigan exactos de 10 en 10, igual que el estilo de
# referencia. Son los mismos "niveles" para cualquier paleta.
TEMP_WARM_C = -20.0   # corresponde al byte mas bajo de la LUT (15)
TEMP_COLD_C = -90.0   # corresponde al byte mas alto de la LUT (254)


def _build_from_lut(lut, invert: bool) -> LinearSegmentedColormap:
    """Construye un LinearSegmentedColormap a partir de una LUT propia
    (lista de pares byte -> rgba).

    La LUT esta ordenada por byte ascendente, que por convencion va de
    "tibio" (byte bajo) a "frio" (byte alto). El colormap resultante debe
    quedar orientado de frio (posicion 0.0) a tibio (posicion 1.0) -- por
    eso se recorre en orden inverso al de la tabla por defecto. Con
    ``invert=True`` se vuelve a invertir (queda en el orden original de la
    tabla), lo que intercambia que color queda en cada extremo de
    temperatura.
    """
    colors = [(r / 255.0, g / 255.0, b / 255.0) for _byte_val, (r, g, b, _a) in lut]
    # Orden por defecto: frio -> tibio (coincide con el comportamiento
    # original de las paletas IR_default / IR_custom).
    colors = colors[::-1]
    if invert:
        colors = colors[::-1]

    n_stops = len(colors)
    positions = [i / (n_stops - 1) for i in range(n_stops)]
    cdict_pos = list(zip(positions, colors))
    return LinearSegmentedColormap.from_list("ir_cloudtop_temp_lut", cdict_pos, N=256)


def _build_from_mpl(mpl_name: str, invert: bool) -> Colormap:
    """Obtiene una paleta nativa de Matplotlib por nombre, invirtiendola si
    corresponde (usando el sufijo estandar "_r" de Matplotlib)."""
    name = f"{mpl_name}_r" if invert else mpl_name
    try:
        return mpl.colormaps[name]
    except (KeyError, AttributeError):
        # Compatibilidad con versiones viejas de Matplotlib.
        return plt_get_cmap(name)


def plt_get_cmap(name: str) -> Colormap:  # pragma: no cover - fallback legacy
    import matplotlib.pyplot as plt

    return plt.get_cmap(name)


def build_ir_colormap(
    cmap_name: str = DEFAULT_CMAP_NAME, n_ticks_step: float = 10.0, invert: bool = False
) -> Tuple[Colormap, float, float, np.ndarray]:
    """Construye el colormap continuo de temperatura de topes de nube para
    la paleta ``cmap_name`` (ver ``CMAP_LUTS`` para paletas propias y
    ``CMAP_MPL_NAMES`` para paletas nativas de Matplotlib como
    "nipy_spectral").

    Los niveles de temperatura son siempre los mismos sin importar la
    paleta elegida: se anclan entre ``TEMP_WARM_C`` (calido) y
    ``TEMP_COLD_C`` (frio), con ticks prolijos de 10 en 10 grados.

    Con ``invert=True`` se invierte el orden de colores de la paleta
    elegida (los niveles de temperatura no cambian, solo el color asignado
    a cada uno). Algunas paletas -- por ejemplo "nipy_spectral" -- suelen
    verse mejor invertidas.

    Devuelve
    -------
    cmap : Colormap
        Colormap ya orientado de frio (0.0) a calido (1.0), listo para usar
        con ``Normalize(vmin=TEMP_COLD_C, vmax=TEMP_WARM_C)``.
    vmin, vmax : float
        Limites de temperatura (grados C) para el ``Normalize``.
    ticks : np.ndarray
        Ticks sugeridos para la colorbar, de ``n_ticks_step`` en
        ``n_ticks_step`` grados.
    """
    if cmap_name in CMAP_LUTS:
        cmap = _build_from_lut(CMAP_LUTS[cmap_name], invert=invert)
    elif cmap_name in CMAP_MPL_NAMES:
        cmap = _build_from_mpl(CMAP_MPL_NAMES[cmap_name], invert=invert)
    else:
        raise ValueError(f"Paleta '{cmap_name}' no reconocida. Opciones: {CMAP_CHOICES}")

    vmin, vmax = TEMP_COLD_C, TEMP_WARM_C

    lo = np.ceil(vmin / n_ticks_step) * n_ticks_step
    hi = np.floor(vmax / n_ticks_step) * n_ticks_step
    ticks = np.arange(lo, hi + n_ticks_step, n_ticks_step)
    return cmap, vmin, vmax, ticks


def ir_temp_to_rgb(temp_c: np.ndarray, cmap: LinearSegmentedColormap, vmin: float, vmax: float) -> np.ndarray:
    """Aplica el colormap IR a un array de temperaturas (grados C).

    Devuelve un array (..., 3) float en [0, 1] con los colores RGB.
    """
    norm = np.clip((temp_c - vmin) / (vmax - vmin), 0.0, 1.0)
    rgba = cmap(norm)
    return rgba[..., :3]
