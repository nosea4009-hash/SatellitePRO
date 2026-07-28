"""Configuracion por defecto de SatellitePRO.

Todos estos valores pueden sobreescribirse por linea de comandos al llamar a
``goes_sandwich.py`` (ver ``python goes_sandwich.py --help``).
"""

# Satelite GOES-East operativo (ver satellitepro/goes_data.py). GOES-19 es el
# satelite operativo GOES-East desde el 7 de abril de 2025.
SATELLITE = "goes19"

# Bandas ABI usadas por el producto sandwich.
BAND_VISIBLE = 2
BAND_IR = 13

# Paleta de temperatura de tope de nube (CH13/IR) usada por defecto.
# Ver satellitepro/colormaps.py -> CMAP_CHOICES para las paletas disponibles
# ("IR_default", "IR_custom", "nipy_spectral"), seleccionables con --cmap.
# Cualquier paleta puede invertirse con --invert-cmap.
DEFAULT_CMAP = "IR_default"
DEFAULT_INVERT_CMAP = False

# Variable/producto a graficar, seleccionable con --variable:
#   "sandwich" -> blend CH02 (visible) + CH13 (IR), el producto original.
#   "IR"       -> solo CH13, realce de temperatura de tope de nube en todo
#                 el encuadre (no descarga el canal visible).
VARIABLE_CHOICES = ["sandwich", "IR"]
DEFAULT_VARIABLE = "sandwich"

# Etiqueta de canal usada en el titulo, por variable.
VARIABLE_CHANNEL_LABEL = {
    "sandwich": "CH02 + CH13",
    "IR": "CH13",
}

# Bbox por defecto: Argentina + paises limitrofes (igual encuadre que la
# imagen de referencia, adaptado a Sudamerica).
DEFAULT_LON_MIN = -76.0
DEFAULT_LON_MAX = -52.0
DEFAULT_LAT_MIN = -56.0
DEFAULT_LAT_MAX = -20.0

# ---------------------------------------------------------------------------
# Regiones predefinidas: encuadres geograficos listos para usar con
# `--region <nombre>` en lugar de tener que pasar `--bbox` a mano.
# Formato: nombre -> (lon_min, lon_max, lat_min, lat_max)
# ---------------------------------------------------------------------------
REGIONS = {
    # Encuadre por defecto (Argentina + paises limitrofes), disponible
    # tambien por nombre para poder combinarlo con otras regiones.
    "default": (DEFAULT_LON_MIN, DEFAULT_LON_MAX, DEFAULT_LAT_MIN, DEFAULT_LAT_MAX),
    # NEA: Nordeste Argentino (Misiones, Corrientes, Formosa, Chaco y norte
    # de Santa Fe / Santiago del Estero).
    "nea": (-64.0, -53.0, -31.0, -21.0),
    # Sur de Brasil (Rio Grande do Sul, Santa Catarina, Parana) extendido
    # hasta abarcar la porcion del NEA argentino (Misiones/Corrientes) con
    # la que hace frontera.
    "sur_brasil": (-58.0, -46.0, -34.0, -21.0),
    # Litoral: Entre Rios, Santa Fe, norte de Buenos Aires, oeste de Uruguay
    # y extremo este de Cordoba.
    "litoral": (-64.0, -55.5, -35.0, -27.5),
}

# Redes ASOS/METAR de IEM a superponer por defecto.
DEFAULT_METAR_NETWORKS = ["AR__ASOS", "UY__ASOS", "PY__ASOS", "CL__ASOS", "BO__ASOS"]

# Redes ASOS/METAR sugeridas por region (se usan cuando no se especifica
# `--metar-networks` explicitamente junto con `--region`). Se agrega BR__ASOS
# en las regiones que incluyen territorio brasilero.
REGION_METAR_NETWORKS = {
    "default": DEFAULT_METAR_NETWORKS,
    "nea": ["AR__ASOS", "PY__ASOS", "BR__ASOS"],
    "sur_brasil": ["BR__ASOS", "AR__ASOS", "PY__ASOS", "UY__ASOS"],
    "litoral": ["AR__ASOS", "UY__ASOS"],
}

# Zona horaria local usada en el subtitulo "ASOS YYYY-MM-DD HH:MM ART".
LOCAL_TZ_NAME = "America/Argentina/Buenos_Aires"
LOCAL_TZ_ABBREV = "ART"

# Directorios de trabajo.
CACHE_DIR = "cache"
OUTPUT_DIR = "output"

# GeoJSON con los limites provinciales de Argentina (fuente: simplemaps.com),
# usado para dibujar las fronteras interprovinciales sobre el mapa (ver
# satellitepro/provinces.py). Ruta relativa al paquete satellitepro/.
PROVINCES_GEOJSON = "data/ar_provincias.json"

# Marca de agua.
WATERMARK_TEXT = "Maxi Ciccolella"

# Etiquetas del titulo.
SATELLITE_LABEL = "GOES-East"
# Alias retrocompatible: etiqueta de canal para el producto por defecto
# ("sandwich"). Para el resto de las variables ver VARIABLE_CHANNEL_LABEL.
CHANNEL_LABEL = VARIABLE_CHANNEL_LABEL[DEFAULT_VARIABLE]
