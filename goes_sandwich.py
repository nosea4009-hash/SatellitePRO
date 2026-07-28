#!/usr/bin/env python3
"""SatellitePRO - Producto satelital "sandwich" GOES-East (CH02 + CH13)

Genera una imagen tipo "GeoColor sandwich": el canal visible CH02 en escala
de grises como capa de brillo/textura, combinado con el canal infrarrojo
CH13 coloreado por temperatura de tope de nube, mas observaciones ASOS/METAR
superpuestas.

Uso basico (usa la fecha/hora actual en UTC, redondeada al escaneo GOES mas
cercano, y el encuadre por defecto definido en config.py):

    python goes_sandwich.py

Uso especificando fecha/hora UTC del disco completo GOES a graficar:

    python goes_sandwich.py --datetime 2026-07-27T16:00

Uso especificando un encuadre geografico distinto (lon_min lon_max lat_min lat_max):

    python goes_sandwich.py --datetime 2026-07-27T16:00 --bbox -70 -55 -45 -25

Uso con una region predefinida (ver config.REGIONS: "nea", "sur_brasil",
"litoral", etc.):

    python goes_sandwich.py --datetime 2026-07-27T16:00 --region nea
    python goes_sandwich.py --datetime 2026-07-27T16:00 --region sur_brasil
    python goes_sandwich.py --datetime 2026-07-27T16:00 --region litoral

Uso con una paleta de colores IR distinta (ver satellitepro/colormaps.py),
incluyendo paletas nativas de Matplotlib como "nipy_spectral" e invirtiendo
el orden de colores con --invert-cmap:

    python goes_sandwich.py --datetime 2026-07-27T16:00 --cmap IR_custom
    python goes_sandwich.py --datetime 2026-07-27T16:00 --cmap nipy_spectral --invert-cmap

Uso para graficar solo el canal IR (CH13), sin el visible (mas rapido, no
descarga CH02):

    python goes_sandwich.py --datetime 2026-07-27T16:00 --variable IR
    python goes_sandwich.py --datetime 2026-07-27T16:00 --variable sandwich

Ver todas las opciones:

    python goes_sandwich.py --help
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

import config
from satellitepro import colormaps, goes_data, metar_data, plotting, sandwich


def _normalize_variable(value: str) -> str:
    """Permite pasar --variable en cualquier combinacion de mayusculas y
    minusculas (por ejemplo 'ir', 'IR', 'Sandwich') y lo mapea al nombre
    canonico usado internamente (ver config.VARIABLE_CHOICES)."""
    lookup = {choice.lower(): choice for choice in config.VARIABLE_CHOICES}
    try:
        return lookup[value.lower()]
    except KeyError:
        raise argparse.ArgumentTypeError(
            f"Variable '{value}' no reconocida. Opciones: {config.VARIABLE_CHOICES}"
        )


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera el producto satelital sandwich GOES-East (CH02 + CH13).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--datetime",
        dest="target_datetime",
        default=None,
        help="Fecha/hora UTC objetivo, formato ISO 'YYYY-MM-DDTHH:MM'. "
        "Por defecto usa el horario actual (UTC).",
    )
    parser.add_argument(
        "--satellite",
        default=config.SATELLITE,
        choices=["goes16", "goes17", "goes18", "goes19"],
        help="Satelite GOES a usar.",
    )
    parser.add_argument(
        "--cmap",
        dest="cmap_name",
        default=config.DEFAULT_CMAP,
        choices=colormaps.CMAP_CHOICES,
        help="Paleta de colores para la temperatura de tope de nube (IR). "
        "Incluye paletas propias (IR_default, IR_custom) y paletas nativas "
        "de Matplotlib (nipy_spectral). Los niveles de temperatura (-20 C a "
        "-90 C, de 10 en 10) son los mismos para cualquier paleta.",
    )
    parser.add_argument(
        "--invert-cmap",
        dest="invert_cmap",
        action="store_true",
        default=config.DEFAULT_INVERT_CMAP,
        help="Invierte el orden de colores de la paleta elegida con --cmap "
        "(los niveles de temperatura no cambian). Util por ejemplo con "
        "'nipy_spectral', que suele verse mejor invertida.",
    )
    parser.add_argument(
        "--variable",
        dest="variable",
        type=_normalize_variable,
        default=config.DEFAULT_VARIABLE,
        choices=config.VARIABLE_CHOICES,
        help="Producto a graficar: 'sandwich' combina CH02 (visible) + "
        "CH13 (IR); 'IR' grafica unicamente el canal 13 (temperatura de "
        "tope de nube en todo el encuadre, sin descargar el visible). "
        "No distingue mayusculas/minusculas.",
    )
    parser.add_argument(
        "--region",
        choices=sorted(config.REGIONS.keys()),
        default=None,
        help="Region predefinida a graficar (ver config.REGIONS). Si se "
        "especifica junto con --bbox, este ultimo tiene prioridad. "
        "Ademas selecciona automaticamente redes ASOS/METAR sugeridas para "
        "esa region (salvo que se pase --metar-networks explicitamente).",
    )
    parser.add_argument(
        "--bbox",
        nargs=4,
        type=float,
        metavar=("LON_MIN", "LON_MAX", "LAT_MIN", "LAT_MAX"),
        default=None,
        help="Encuadre geografico en grados decimales. Tiene prioridad "
        "sobre --region. Si no se especifica ni --bbox ni --region, se usa "
        "el encuadre por defecto (Argentina + paises limitrofes).",
    )
    parser.add_argument(
        "--metar-networks",
        nargs="*",
        default=None,
        help="Redes ASOS/METAR de IEM a superponer (vacio para omitir "
        "estaciones). Por defecto se eligen segun --region, o el listado "
        "general si no se especifico ninguna region.",
    )
    parser.add_argument(
        "--no-metar",
        action="store_true",
        help="No descargar ni graficar observaciones ASOS/METAR.",
    )
    parser.add_argument(
        "--no-provinces",
        dest="show_provinces",
        action="store_false",
        default=True,
        help="No dibujar los limites provinciales de Argentina.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Ruta del archivo PNG de salida. Por defecto se genera un "
        "nombre automatico dentro de output/.",
    )
    parser.add_argument(
        "--cache-dir",
        default=config.CACHE_DIR,
        help="Directorio de cache para los NetCDF de GOES descargados.",
    )
    return parser.parse_args(argv)


def resolve_target_time(target_datetime: str | None) -> dt.datetime:
    if target_datetime is None:
        now = dt.datetime.now(dt.timezone.utc)
        # Redondeamos al escaneo Full Disk mas cercano (cada 10 min).
        minute = (now.minute // 10) * 10
        return now.replace(minute=minute, second=0, microsecond=0)
    parsed = dt.datetime.fromisoformat(target_datetime)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def resolve_bbox_and_networks(args: argparse.Namespace):
    """Resuelve el encuadre geografico y las redes ASOS/METAR a usar, dando
    prioridad a lo especificado explicitamente por linea de comandos:

        1. --bbox (si se especifico) siempre gana.
        2. --region (si se especifico) define el bbox y sugiere redes METAR.
        3. Si no se especifico ninguno, se usa el encuadre por defecto.

    Devuelve (lon_min, lon_max, lat_min, lat_max, metar_networks, region_name).
    """
    region_name = args.region

    if args.bbox is not None:
        lon_min, lon_max, lat_min, lat_max = args.bbox
    elif region_name is not None:
        lon_min, lon_max, lat_min, lat_max = config.REGIONS[region_name]
    else:
        lon_min, lon_max, lat_min, lat_max = (
            config.DEFAULT_LON_MIN,
            config.DEFAULT_LON_MAX,
            config.DEFAULT_LAT_MIN,
            config.DEFAULT_LAT_MAX,
        )

    if args.metar_networks is not None:
        metar_networks = args.metar_networks
    elif region_name is not None:
        metar_networks = config.REGION_METAR_NETWORKS.get(region_name, config.DEFAULT_METAR_NETWORKS)
    else:
        metar_networks = config.DEFAULT_METAR_NETWORKS

    return lon_min, lon_max, lat_min, lat_max, metar_networks, region_name


def main(argv=None) -> int:
    args = parse_args(argv)
    target_time = resolve_target_time(args.target_datetime)
    lon_min, lon_max, lat_min, lat_max, metar_networks, region_name = resolve_bbox_and_networks(args)

    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)

    print(f"[SatellitePRO] Satelite: {args.satellite}")
    print(f"[SatellitePRO] Variable: {args.variable}")
    print(f"[SatellitePRO] Horario objetivo (UTC): {target_time.isoformat()}")
    if region_name is not None and args.bbox is None:
        print(f"[SatellitePRO] Region: {region_name}")
    print(f"[SatellitePRO] Encuadre: lon[{lon_min}, {lon_max}]  lat[{lat_min}, {lat_max}]")
    print(f"[SatellitePRO] Paleta IR: {args.cmap_name}{' (invertida)' if args.invert_cmap else ''}")

    print("[SatellitePRO] Descargando banda infrarroja (CH13)...")
    ir_file = goes_data.download_band(
        target_time, config.BAND_IR, cache_dir=args.cache_dir, satellite=args.satellite
    )
    print(f"    -> {ir_file.key}  (scan start {ir_file.scan_start.isoformat()})")
    ds_ir = goes_data.open_band_dataset(ir_file)
    proj_params = goes_data.projection_params(ds_ir)

    if args.variable == "IR":
        print("[SatellitePRO] Generando producto IR (solo CH13)...")
        result = sandwich.build_ir_only(
            ds_ir,
            proj_params,
            lon_min,
            lon_max,
            lat_min,
            lat_max,
            cmap_name=args.cmap_name,
            invert_cmap=args.invert_cmap,
        )
    else:
        print("[SatellitePRO] Descargando banda visible (CH02)...")
        vis_file = goes_data.download_band(
            target_time, config.BAND_VISIBLE, cache_dir=args.cache_dir, satellite=args.satellite
        )
        print(f"    -> {vis_file.key}  (scan start {vis_file.scan_start.isoformat()})")
        ds_vis = goes_data.open_band_dataset(vis_file)

        print("[SatellitePRO] Generando composicion sandwich (HSV blend CH02+CH13)...")
        result = sandwich.build_sandwich(
            ds_vis,
            ds_ir,
            proj_params,
            lon_min,
            lon_max,
            lat_min,
            lat_max,
            cmap_name=args.cmap_name,
            invert_cmap=args.invert_cmap,
        )

    metar_obs = []
    if not args.no_metar and metar_networks:
        print(f"[SatellitePRO] Descargando observaciones ASOS/METAR ({', '.join(metar_networks)})...")
        try:
            all_obs = metar_data.fetch_metar_observations(
                ir_file.scan_start, networks=metar_networks
            )
            metar_obs = metar_data.filter_bbox(all_obs, lon_min, lon_max, lat_min, lat_max)
            print(f"    -> {len(metar_obs)} estaciones dentro del encuadre")
        except Exception as exc:  # pragma: no cover - resiliencia en runtime
            print(f"    !! No se pudieron obtener datos ASOS/METAR: {exc}")

    region_suffix = f"_{region_name}" if (region_name is not None and args.bbox is None) else ""
    cmap_suffix = f"_{args.cmap_name}" if args.cmap_name != config.DEFAULT_CMAP else ""
    invert_suffix = "_inv" if args.invert_cmap else ""
    variable_prefix = "sandwich" if args.variable == "sandwich" else "ir"
    output_path = args.output or os.path.join(
        config.OUTPUT_DIR,
        f"{variable_prefix}_{args.satellite}{region_suffix}{cmap_suffix}{invert_suffix}_{ir_file.scan_start.strftime('%Y%m%dT%H%M')}Z.png",
    )

    print("[SatellitePRO] Renderizando figura final...")
    plotting.plot_sandwich(
        result,
        lon_min,
        lon_max,
        lat_min,
        lat_max,
        valid_time_utc=ir_file.scan_start,
        local_tz_name=config.LOCAL_TZ_NAME,
        local_time_abbrev=config.LOCAL_TZ_ABBREV,
        metar_obs=metar_obs,
        satellite_label=config.SATELLITE_LABEL,
        channel_label=config.VARIABLE_CHANNEL_LABEL[args.variable],
        watermark_text=config.WATERMARK_TEXT,
        output_path=output_path,
        show_provinces=args.show_provinces,
    )

    print(f"[SatellitePRO] Listo -> {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
