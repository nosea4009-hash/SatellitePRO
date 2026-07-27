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

Ver todas las opciones:

    python goes_sandwich.py --help
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

import config
from satellitepro import goes_data, metar_data, plotting, sandwich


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
        "--bbox",
        nargs=4,
        type=float,
        metavar=("LON_MIN", "LON_MAX", "LAT_MIN", "LAT_MAX"),
        default=[config.DEFAULT_LON_MIN, config.DEFAULT_LON_MAX, config.DEFAULT_LAT_MIN, config.DEFAULT_LAT_MAX],
        help="Encuadre geografico en grados decimales.",
    )
    parser.add_argument(
        "--metar-networks",
        nargs="*",
        default=config.DEFAULT_METAR_NETWORKS,
        help="Redes ASOS/METAR de IEM a superponer (vacio para omitir estaciones).",
    )
    parser.add_argument(
        "--no-metar",
        action="store_true",
        help="No descargar ni graficar observaciones ASOS/METAR.",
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


def main(argv=None) -> int:
    args = parse_args(argv)
    target_time = resolve_target_time(args.target_datetime)
    lon_min, lon_max, lat_min, lat_max = args.bbox

    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)

    print(f"[SatellitePRO] Satelite: {args.satellite}")
    print(f"[SatellitePRO] Horario objetivo (UTC): {target_time.isoformat()}")
    print(f"[SatellitePRO] Encuadre: lon[{lon_min}, {lon_max}]  lat[{lat_min}, {lat_max}]")

    print("[SatellitePRO] Descargando banda visible (CH02)...")
    vis_file = goes_data.download_band(
        target_time, config.BAND_VISIBLE, cache_dir=args.cache_dir, satellite=args.satellite
    )
    print(f"    -> {vis_file.key}  (scan start {vis_file.scan_start.isoformat()})")

    print("[SatellitePRO] Descargando banda infrarroja (CH13)...")
    ir_file = goes_data.download_band(
        target_time, config.BAND_IR, cache_dir=args.cache_dir, satellite=args.satellite
    )
    print(f"    -> {ir_file.key}  (scan start {ir_file.scan_start.isoformat()})")

    ds_vis = goes_data.open_band_dataset(vis_file)
    ds_ir = goes_data.open_band_dataset(ir_file)
    proj_params = goes_data.projection_params(ds_ir)

    print("[SatellitePRO] Generando composicion sandwich (HSV blend CH02+CH13)...")
    result = sandwich.build_sandwich(
        ds_vis, ds_ir, proj_params, lon_min, lon_max, lat_min, lat_max
    )

    metar_obs = []
    if not args.no_metar and args.metar_networks:
        print(f"[SatellitePRO] Descargando observaciones ASOS/METAR ({', '.join(args.metar_networks)})...")
        try:
            all_obs = metar_data.fetch_metar_observations(
                ir_file.scan_start, networks=args.metar_networks
            )
            metar_obs = metar_data.filter_bbox(all_obs, lon_min, lon_max, lat_min, lat_max)
            print(f"    -> {len(metar_obs)} estaciones dentro del encuadre")
        except Exception as exc:  # pragma: no cover - resiliencia en runtime
            print(f"    !! No se pudieron obtener datos ASOS/METAR: {exc}")

    output_path = args.output or os.path.join(
        config.OUTPUT_DIR,
        f"sandwich_{args.satellite}_{ir_file.scan_start.strftime('%Y%m%dT%H%M')}Z.png",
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
        channel_label=config.CHANNEL_LABEL,
        watermark_text=config.WATERMARK_TEXT,
        output_path=output_path,
    )

    print(f"[SatellitePRO] Listo -> {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
