"""SatellitePRO - Producto satelital 'sandwich' GOES-East (CH02 Visible + CH13 IR).

Paquete con las utilidades necesarias para descargar datos GOES-R (AWS S3),
generar la combinacion tipo sandwich (blend HSV entre el visible CH02 y el
infrarrojo CH13 coloreado), superponer observaciones ASOS/METAR y producir
una figura con el estilo GeoColor solicitado.
"""

__version__ = "1.0.0"
