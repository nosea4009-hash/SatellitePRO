# SatellitePRO

Script en Python para generar un producto satelital tipo **GeoColor "sandwich"**
de GOES-East: combina el canal visible **CH02** (escala de grises, textura de
alta resolucion) con el canal infrarrojo **CH13** (coloreado por temperatura
de tope de nube), y superpone observaciones **ASOS/METAR** en tiempo real.

El estilo visual (recuadro blanco fino, colorbar de temperatura con ticks de
10 en 10 grados, titulo "GOES-East CH02 + CH13" / "ASOS YYYY-MM-DD HH:MM ART"
y marca de agua "Maxi Ciccolella" en Arial negrita con contorno blanco) esta
pensado para reproducir el formato de referencia entregado.

## Como funciona

1. **Descarga de datos GOES-R (AWS S3, publico y sin credenciales):**
   se busca y descarga el archivo `ABI-L2-CMIPF` (Full Disk) de la banda 13
   (IR) mas cercano al horario solicitado, desde el bucket publico del
   satelite GOES-East operativo (**GOES-19** desde el 7 de abril de 2025;
   antes de esa fecha operaba GOES-16). Si la variable elegida es
   `sandwich` (la default), tambien se descarga la banda 2 (visible).
2. **Composicion del producto**, segun `--variable`:
   - `sandwich` (default): el canal IR se recorta al encuadre pedido, se
     convierte a grados Celsius y se colorea con la paleta de temperatura de
     tope de nube elegida. El canal visible se recorta e interpola sobre la
     misma grilla, y ambos se fusionan en el espacio **HSV**
     (Hue/Saturacion del IR coloreado + Value/brillo del visible), la
     tecnica estandar de "Sandwich RGB" usada por EUMETSAT/CIRA/RAMMB. Donde
     la nube no es lo bastante fria, se deja el visible puro en escala de
     grises.
   - `IR`: se colorea unicamente el canal 13 con la paleta elegida, aplicada
     a todo el encuadre (realce IR clasico), sin necesidad del visible.
3. **Observaciones ASOS/METAR:** se consultan en el [Iowa Environmental
   Mesonet (IEM)](https://mesonet.agron.iastate.edu/) para el horario del
   escaneo satelital, y se grafican con temperatura (rojo), punto de rocio
   (verde) y barba de viento, estilo estacion meteorologica clasica.
4. **Render final:** figura con Cartopy + Matplotlib, tipografia Arial (o el
   sustituto metricamente compatible mas cercano disponible en el sistema).

## Estructura del proyecto

```
SatellitePRO/
├── goes_sandwich.py          # Script principal (ejecutable)
├── config.py                 # Configuracion / valores por defecto
├── requirements.txt          # Dependencias (pip)
├── environment.yml           # Entorno Miniconda/Anaconda
├── satellitepro/
│   ├── __init__.py
│   ├── goes_data.py          # Descarga GOES-R desde AWS S3
│   ├── colormaps.py          # Colormaps de temperatura de tope de nube (CH13)
│   ├── sandwich.py           # Recorte geografico + blend HSV sandwich
│   ├── metar_data.py         # Descarga de observaciones ASOS/METAR (IEM)
│   ├── provinces.py          # Limites provinciales de Argentina (GeoJSON)
│   ├── plotting.py           # Figura final (mapa, colorbar, titulo, watermark)
│   └── data/
│       └── ar_provincias.json  # Limites provinciales (fuente: simplemaps.com)
├── cache/                     # NetCDF descargados (no se versiona el contenido)
└── output/                    # PNG generados (no se versiona el contenido)
```

## Instalacion (VSCode + Miniconda3)

1. Instala [Miniconda3](https://docs.conda.io/en/latest/miniconda.html) si
   todavia no lo tenes.
2. Abri esta carpeta (`SatellitePRO/`) en VSCode.
3. Abri una terminal (``Terminal > New Terminal``) y crea el entorno:

   ```bash
   conda env create -f environment.yml
   conda activate satellitepro
   ```

   Si prefieres usar solo `pip` dentro de un entorno ya creado:

   ```bash
   conda create -n satellitepro python=3.11
   conda activate satellitepro
   pip install -r requirements.txt
   ```

4. En VSCode, selecciona el interprete `satellitepro` (``Ctrl+Shift+P`` ->
   *Python: Select Interpreter*).

> **Nota sobre la tipografia:** el script pide la fuente **Arial**. En
> Windows/macOS, Arial suele estar instalada de forma nativa y se usara
> automaticamente. En Linux, Arial no se distribuye libremente; el script
> detecta esto y usa **Liberation Sans** (sustituto metricamente idéntico a
> Arial, de codigo abierto) de forma automatica y transparente.

## Uso

Generar el producto para el horario UTC mas reciente disponible, con el
encuadre por defecto (Argentina y paises limitrofes):

```bash
python goes_sandwich.py
```

Generar el producto para una fecha/hora UTC especifica:

```bash
python goes_sandwich.py --datetime 2026-07-27T16:00
```

Cambiar el encuadre geografico (`lon_min lon_max lat_min lat_max`):

```bash
python goes_sandwich.py --datetime 2026-07-27T16:00 --bbox -70 -55 -45 -25
```

Usar una **region predefinida** en lugar de escribir coordenadas a mano
(ver `config.REGIONS`):

```bash
# NEA: Nordeste Argentino (Misiones, Corrientes, Formosa, Chaco)
python goes_sandwich.py --datetime 2026-07-27T16:00 --region nea

# Sur de Brasil (Rio Grande do Sul, Santa Catarina, Parana) + porcion
# limitrofe del NEA argentino
python goes_sandwich.py --datetime 2026-07-27T16:00 --region sur_brasil

# Litoral: Entre Rios, Santa Fe, norte de Buenos Aires, oeste de Uruguay
# y extremo este de Cordoba
python goes_sandwich.py --datetime 2026-07-27T16:00 --region litoral
```

Cada region predefinida ademas selecciona automaticamente redes ASOS/METAR
sugeridas (por ejemplo, `sur_brasil` agrega la red `BR__ASOS`). Si se pasa
`--bbox` explicitamente, este tiene prioridad sobre `--region`.

Elegir una **paleta de colores** distinta para la temperatura de tope de
nube (IR) con `--cmap` (ver seccion [Paletas de color](#paletas-de-color-ch13--ir)):

```bash
python goes_sandwich.py --datetime 2026-07-27T16:00 --cmap IR_default
python goes_sandwich.py --datetime 2026-07-27T16:00 --cmap IR_custom
python goes_sandwich.py --datetime 2026-07-27T16:00 --cmap nipy_spectral --invert-cmap
```

Graficar **solo el canal IR** (CH13), sin combinarlo con el visible, con
`--variable` (no distingue mayusculas/minusculas):

```bash
python goes_sandwich.py --datetime 2026-07-27T16:00 --variable IR
python goes_sandwich.py --datetime 2026-07-27T16:00 --variable sandwich   # default
```

En modo `--variable IR` no se descarga el canal visible (CH02): es mas
rapido y liviano, y la paleta de temperatura se aplica a **todo** el
encuadre (no solo a las nubes frias), como el clasico realce IR. Combina
con `--region` y `--cmap` igual que el modo `sandwich`:

```bash
python goes_sandwich.py --region sur_brasil --variable IR --cmap IR_custom
```

Elegir otro satelite GOES (por defecto usa el GOES-East operativo, GOES-19):

```bash
python goes_sandwich.py --satellite goes19
```

Elegir redes ASOS/METAR distintas, o desactivar las observaciones:

```bash
python goes_sandwich.py --metar-networks AR__ASOS BR__ASOS UY__ASOS
python goes_sandwich.py --no-metar
```

El mapa incluye por defecto los **limites provinciales de Argentina**
(fuente: simplemaps.com, ver `satellitepro/data/ar_provincias.json`), como
lineas blancas finas dentro del pais. Para desactivarlos:

```bash
python goes_sandwich.py --no-provinces
```

Ver todas las opciones:

```bash
python goes_sandwich.py --help
```

La imagen final se guarda en `output/` (o en la ruta indicada con
`--output`).

## Configuracion (`config.py`)

Ahi se pueden ajustar los valores por defecto: satelite, bandas, encuadre
geografico, redes ASOS/METAR, zona horaria del subtitulo, texto de la marca
de agua y etiquetas del titulo.

### Regiones predefinidas

El diccionario `REGIONS` en `config.py` define encuadres geograficos listos
para usar con `--region <nombre>`:

| Nombre        | Cobertura                                                        |
|---------------|-------------------------------------------------------------------|
| `default`     | Argentina + paises limitrofes (mismo encuadre que sin `--region`) |
| `nea`         | Nordeste Argentino: Misiones, Corrientes, Formosa, Chaco           |
| `sur_brasil`  | Sur de Brasil (Rio Grande do Sul, Santa Catarina, Parana) + porcion limitrofe del NEA argentino |
| `litoral`     | Litoral argentino: Entre Rios, Santa Fe, norte de Buenos Aires, oeste de Uruguay y extremo este de Cordoba |

Para agregar una region propia, solo hay que sumar una entrada a `REGIONS`
(y opcionalmente a `REGION_METAR_NETWORKS`) con el formato
`"nombre": (lon_min, lon_max, lat_min, lat_max)`.

## Variable / producto (`--variable`)

El diccionario `VARIABLE_CHOICES` en `config.py` define los productos
disponibles:

| Nombre      | Descripcion                                                                      |
|-------------|-----------------------------------------------------------------------------------|
| `sandwich`  | (default) Blend CH02 (visible) + CH13 (IR), el producto original.                |
| `IR`        | Solo CH13: realce de temperatura de tope de nube en todo el encuadre, sin descargar el visible (mas rapido). |

## Paletas de color (CH13 / IR)

El script soporta multiples paletas de colores para la temperatura de tope
de nube, seleccionables con `--cmap <nombre>`. Todas comparten los mismos
**niveles de temperatura** (rango de **-20 °C a -90 °C**, con ticks
automaticos de 10 en 10 grados en la colorbar "Temperatura de topes de nube
(°C)"); lo que cambia entre paletas es unicamente el color asignado a cada
nivel. Por encima de -20 °C (nubes tibias o superficie) no se aplica color
en ninguna paleta: se muestra el canal visible en escala de grises puro,
igual que en el estilo de referencia.

Paletas disponibles (definidas en `satellitepro/colormaps.py` -> `CMAP_LUTS`):

| Nombre          | Descripcion                                                              |
|-----------------|---------------------------------------------------------------------------|
| `IR_default`    | Paleta propia (original): grises -> cian/azul -> verde/amarillo -> rojo -> magenta/violeta oscuro. |
| `IR_custom`     | Paleta propia alternativa: grises -> rosa palido -> naranjas/rojos -> amarillo/verde -> turquesas/celestes -> violeta -> rosa palido. |
| `nipy_spectral` | Paleta nativa de Matplotlib (arcoiris extendido). Se ve especialmente bien con `--invert-cmap`. |

### Invertir una paleta (`--invert-cmap`)

Cualquier paleta (propia o de Matplotlib) puede invertirse con
`--invert-cmap`: se invierte el orden de colores, pero **los niveles de
temperatura no cambian** (siguen siendo -20 °C a -90 °C, de 10 en 10).

```bash
python goes_sandwich.py --cmap nipy_spectral --invert-cmap
```

### Agregar una paleta propia

Para agregar una LUT propia, alcanza con sumar una entrada al diccionario
`CMAP_LUTS` en `satellitepro/colormaps.py` con el mismo formato de LUT
(17 pares `[byte, [r, g, b, a]]`); aparecera automaticamente como opcion de
`--cmap`. Para agregar otra paleta nativa de Matplotlib (ver la [lista
completa de colormaps de
Matplotlib](https://matplotlib.org/stable/users/explain/colors/colormaps.html)),
alcanza con sumarla al diccionario `CMAP_MPL_NAMES`.

## Limites provinciales de Argentina

El archivo `satellitepro/data/ar_provincias.json` es un GeoJSON con las 24
provincias argentinas (fuente: simplemaps.com), usado por
`satellitepro/provinces.py` para dibujar las fronteras interprovinciales
como lineas blancas finas sobre el mapa (activado por defecto, desactivable
con `--no-provinces`). Estos limites se dibujan ademas de las fronteras
internacionales y costas que ya provee Cartopy.

## Fuentes de datos

- **GOES-R ABI (CH02 / CH13):** [NOAA GOES on AWS](https://registry.opendata.aws/noaa-goes/)
  (bucket publico `noaa-goes19`, producto `ABI-L2-CMIPF`).
- **ASOS/METAR:** [Iowa Environmental Mesonet (IEM)](https://mesonet.agron.iastate.edu/request/download.phtml).
- **Limites provinciales de Argentina:** [simplemaps.com](https://simplemaps.com/).

## Limitaciones conocidas

- El servicio de descarga METAR del IEM aplica un limite de ~1 request por
  segundo por IP; el script ya espacia las consultas por red, pero si se
  piden muchas redes a la vez el proceso puede tardar unos segundos mas.
- Los datos de GOES en AWS tienen normalmente unos pocos minutos de latencia
  respecto al tiempo real; si se pide un horario demasiado reciente puede
  que el archivo aun no este disponible.
