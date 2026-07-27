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

# Bbox por defecto: Argentina + paises limitrofes (igual encuadre que la
# imagen de referencia, adaptado a Sudamerica).
DEFAULT_LON_MIN = -76.0
DEFAULT_LON_MAX = -52.0
DEFAULT_LAT_MIN = -56.0
DEFAULT_LAT_MAX = -20.0

# Redes ASOS/METAR de IEM a superponer por defecto.
DEFAULT_METAR_NETWORKS = ["AR__ASOS", "UY__ASOS", "PY__ASOS", "CL__ASOS", "BO__ASOS"]

# Zona horaria local usada en el subtitulo "ASOS YYYY-MM-DD HH:MM ART".
LOCAL_TZ_NAME = "America/Argentina/Buenos_Aires"
LOCAL_TZ_ABBREV = "ART"

# Directorios de trabajo.
CACHE_DIR = "cache"
OUTPUT_DIR = "output"

# Marca de agua.
WATERMARK_TEXT = "Maxi Ciccolella"

# Etiquetas del titulo.
SATELLITE_LABEL = "GOES-East"
CHANNEL_LABEL = "CH02 + CH13"
