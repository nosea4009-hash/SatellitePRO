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

Paletas disponibles (ver ``CMAP_LUTS`` / ``--cmap`` en ``goes_sandwich.py``):
    - "IR_default": paleta original (grises -> cian/azul -> verde/amarillo
      -> rojo -> magenta -> violeta oscuro).
    - "IR_custom": paleta alternativa provista por el usuario (grises ->
      rosa palido -> naranjas/rojos -> amarillo/verde -> turquesas/celestes
      -> violeta -> rosa palido).
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np
from matplotlib.colors import LinearSegmentedColormap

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

# Registro de paletas disponibles, seleccionables con ``--cmap <nombre>``.
CMAP_LUTS: Dict[str, List[Tuple[int, Tuple[int, int, int, int]]]] = {
    "IR_default": IR_LUT_DEFAULT,
    "IR_custom": IR_LUT_CUSTOM,
}

DEFAULT_CMAP_NAME = "IR_default"

# Alias retrocompatible (algunos modulos/notebooks viejos pueden referenciar
# el nombre original de la LUT).
IR_LUT_RAW = IR_LUT_DEFAULT

# Extremos de temperatura (deg C) que anclan todas las LUTs. Elegidos para
# que los ticks caigan exactos de 10 en 10, igual que el estilo de
# referencia. Son los mismos "niveles" para cualquier paleta.
TEMP_WARM_C = -20.0   # corresponde al byte mas bajo de la LUT (15)
TEMP_COLD_C = -90.0   # corresponde al byte mas alto de la LUT (254)


def build_ir_colormap(
    cmap_name: str = DEFAULT_CMAP_NAME, n_ticks_step: float = 10.0
) -> Tuple[LinearSegmentedColormap, float, float, np.ndarray]:
    """Construye el colormap continuo de temperatura de topes de nube para
    la paleta ``cmap_name`` (ver ``CMAP_LUTS``).

    Los 17 colores de la LUT elegida se distribuyen de forma pareja entre
    ``TEMP_WARM_C`` (primer color de la lista) y ``TEMP_COLD_C`` (ultimo
    color), preservando el orden exacto de la tabla y dejando una escala
    prolija de 10 en 10 grados -- estos niveles de temperatura son los
    mismos sin importar la paleta elegida.

    Devuelve
    -------
    cmap : LinearSegmentedColormap
        Colormap ya orientado de frio (0.0) a calido (1.0), listo para usar
        con ``Normalize(vmin=TEMP_COLD_C, vmax=TEMP_WARM_C)``.
    vmin, vmax : float
        Limites de temperatura (grados C) para el ``Normalize``.
    ticks : np.ndarray
        Ticks sugeridos para la colorbar, de ``n_ticks_step`` en
        ``n_ticks_step`` grados.
    """
    try:
        lut = CMAP_LUTS[cmap_name]
    except KeyError as exc:
        raise ValueError(
            f"Paleta '{cmap_name}' no reconocida. Opciones: {sorted(CMAP_LUTS)}"
        ) from exc

    n_stops = len(lut)
    stops = []
    for i, (_byte_val, (r, g, b, _a)) in enumerate(lut):
        frac = i / (n_stops - 1)
        temp_c = TEMP_WARM_C + frac * (TEMP_COLD_C - TEMP_WARM_C)
        stops.append((temp_c, (r / 255.0, g / 255.0, b / 255.0)))

    # Ordenar de mas frio a mas calido -> posicion 0.0 (frio) a 1.0 (calido)
    stops.sort(key=lambda s: s[0])
    vmin, vmax = stops[0][0], stops[-1][0]

    cdict_pos = []
    for temp_c, rgb in stops:
        pos = (temp_c - vmin) / (vmax - vmin)
        cdict_pos.append((pos, rgb))
    # Evitar duplicados de posicion por errores de redondeo
    cdict_pos[0] = (0.0, cdict_pos[0][1])
    cdict_pos[-1] = (1.0, cdict_pos[-1][1])

    cmap = LinearSegmentedColormap.from_list(f"ir_cloudtop_temp_{cmap_name}", cdict_pos, N=256)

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
