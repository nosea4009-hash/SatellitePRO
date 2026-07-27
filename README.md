# SatellitePRO

Script en Python para generar ploteos satelitales estilo **"sandwich"**
(GeoColor: canal visible CH02 en escala de grises + canal IR CH13 realzado
con colormap de temperatura de tope de nube) para **GOES-East**, con
observaciones de estaciones **ASOS** superpuestas (temperatura, punto de
rocío y viento).

![Ejemplo](docs/ejemplo_sandwich.png)

## Contenido del repositorio

| Archivo | Descripción |
|---|---|
| `geocolor_sandwich.py` | Script principal: descarga datos, arma el plot y guarda el PNG. |
| `sandwich_colormap.py` | Define la escala de colores ("colormap") de temperatura de tope de nube. |
| `environment.yml` | Entorno Conda con todas las dependencias (recomendado). |
| `requirements.txt` | Lista de dependencias para `pip` (alternativa, requiere GEOS/PROJ instalados). |
| `goes_data/` | Carpeta donde se cachean los archivos NetCDF descargados de AWS (no se versiona). |
| `output/` | Carpeta donde se guardan los PNG generados (no se versiona). |

## Requisitos

- **Miniconda3** (o Anaconda) instalado. Descarga: https://docs.conda.io/en/latest/miniconda.html
- **VSCode** con la extensión oficial de Python (`ms-python.python`).
- Conexión a internet (se descargan datos de AWS S3 y de la Iowa Environmental
  Mesonet en tiempo real).

## Instalación (VSCode + Miniconda3)

### 1. Cloná el repositorio

```bash
git clone https://github.com/nosea4009-hash/SatellitePRO.git
cd SatellitePRO
```

### 2. Creá el entorno Conda

Abrí una terminal (en VSCode: `Terminal > New Terminal`, o el "Anaconda
Prompt" en Windows) y corré:

```bash
conda env create -f environment.yml
conda activate satellite-pro
```

Esto instala Python 3.11 y todas las librerías necesarias (`cartopy`,
`metpy`, `xarray`, `goes2go`, etc.), incluyendo las dependencias binarias
de sistema (GEOS/PROJ) que `cartopy` necesita — por eso se recomienda Conda
en lugar de `pip` directo.

> Si ya tenés un entorno propio y preferís `pip`, revisá primero que tengas
> GEOS y PROJ instalados en tu sistema y luego corré:
> `pip install -r requirements.txt`

### 3. Seleccioná el interprete en VSCode

1. Abrí la carpeta del repo en VSCode (`File > Open Folder...`).
2. Presioná `Ctrl+Shift+P` (o `Cmd+Shift+P` en Mac) y buscá
   **"Python: Select Interpreter"**.
3. Elegí el interprete correspondiente al entorno `satellite-pro`
   (algo como `Python 3.11.x ('satellite-pro')`).

### 4. Corré el script

Desde la terminal integrada de VSCode (con el entorno activado):

```bash
python geocolor_sandwich.py
```

Por defecto, esto genera el plot con la **imagen GOES-East más reciente
disponible** sobre Argentina, guardándolo en `output/`.

## Uso

### Plotear la última imagen disponible

```bash
python geocolor_sandwich.py
```

### Plotear una fecha/hora específica (hora local ART)

```bash
python geocolor_sandwich.py --datetime "2026-07-27 12:50"
```

El script busca automáticamente la escena GOES más cercana a esa hora y
usa la hora **real** del escaneo (en ART) para el título del plot.

### Cambiar la red de estaciones ASOS

Por defecto usa la red `AR__ASOS` (Argentina). Se puede cambiar a otra red
de la [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml),
por ejemplo `CL__ASOS` (Chile), `BR__ASOS` (Brasil), `UY__ASOS` (Uruguay):

```bash
python geocolor_sandwich.py --network CL__ASOS
```

### Elegir el archivo de salida

```bash
python geocolor_sandwich.py --output mi_imagen.png
```

### Ver todas las opciones

```bash
python geocolor_sandwich.py --help
```

## Configuración avanzada

Casi toda la configuración del script (satélite, dominio, región
lat/lon a recortar, ventana de tiempo de las observaciones ASOS, texto del
watermark, etc.) se puede editar directamente en la sección
`# CONFIGURACION` al principio de `geocolor_sandwich.py`.

Constantes más relevantes:

- `LAT_MIN, LAT_MAX, LON_MIN, LON_MAX`: región geográfica del plot.
- `GOES_SATELLITE`: número de satélite GOES-East (actualmente **19**).
- `ASOS_NETWORK`: red de estaciones por defecto.
- `WATERMARK_TEXT`: texto de la marca de agua.

## Cómo funciona (resumen técnico)

1. **Datos satelitales**: se descarga el producto `ABI-L2-MCMIP` (Full
   Disk) del satélite GOES-East desde el bucket público de AWS S3, usando
   el paquete [`goes2go`](https://github.com/blaylockbk/goes2go). El
   dataset se recorta a la región de interés (en coordenadas de escaneo
   geoestacionario) **antes** de procesarlo, para evitar manipular el
   disco completo (~300 MB).
2. **Canal visible (CH02)**: se toma la reflectancia (0–1), se aplica un
   ajuste gamma (γ≈2.2) y se muestra en escala de grises.
3. **Canal IR (CH13)**: se convierte de Kelvin a Celsius y se colorea
   únicamente donde la temperatura de brillo es ≤ -20 °C, usando la
   escala definida en `sandwich_colormap.py` (de -20 °C a -90 °C, de 10 en
   10 grados). El resto de la escena queda transparente, dejando ver el
   canal visible debajo — de ahí el nombre "sandwich".
4. **Estaciones**: se descargan las observaciones más recientes de la red
   ASOS elegida desde la [Iowa Environmental Mesonet
   (IEM)](https://mesonet.agron.iastate.edu/), y se dibujan como un
   círculo blanco con la temperatura (rojo, arriba) y el punto de rocío
   (verde, abajo), más una barba de viento.
5. **Mapa**: se usan los límites de países/provincias de Natural Earth
   (vía `cartopy`), proyectados en el CRS geoestacionario nativo del
   archivo GOES (sin reproyectar los datos, para máxima performance).

## Créditos

Plot y watermark: **Maxi Ciccolella**.
