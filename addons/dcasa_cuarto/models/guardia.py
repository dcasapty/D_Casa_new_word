"""La revisión «liviana» del resultado antes de mostrárselo al cliente (sin numpy: solo Pillow).

La IA no es determinista y Muse Image no tiene máscara: no se le puede garantizar al píxel que la cama sea la nuestra.
Lo que SÍ se puede es atrapar los errores grandes. Se compara el resultado con la foto del cuarto del cliente y con la
foto de nuestro producto, en una cuadrícula chica, y se rechaza si:

* ``no_se_ve_la_cama``: casi nada cambió respecto al cuarto original (la cama no se puso);
* ``cambio_el_cuarto``: cambió una parte enorme del cuarto (la IA redibujó la habitación) o cambió el encuadre;
* ``varias_camas``: aparecen dos manchas de cambio de tamaño parecido (dos camas, o una cama y otro mueble);
* ``otro_color``: el color de lo que se puso está lejos del color de nuestro producto.

Los umbrales (``UMBRALES``) son de fábrica y se afinan con la prueba de fotos reales (docs/PREVISUALIZAR_CUARTO.md):
son una salvaguarda contra lo grosero, no una medida de fidelidad al píxel. Nada de esto toca la imagen: solo la mide.
"""
import io
import math

from PIL import Image, ImageOps

CUADRICULA = 24            # celdas por lado para ver «qué cambió»
MUESTRA = 96               # lado de la miniatura para medir el color
UMBRALES = {
    'celda_cambiada': 38.0,      # diferencia media de canales (0-255) para decir que una celda cambió
    'min_cambio': 0.03,          # menos de esto de la imagen cambiada: la cama no se puso
    'max_cambio': 0.62,          # más de esto: la IA redibujó el cuarto
    'celdas_minimas': 3,         # una mancha de menos celdas es ruido (una sombra suelta)
    'segunda_mancha': 0.35,      # una segunda mancha de al menos este tamaño (frente a la mayor) = otra cama
    'delta_color': 42.0,         # distancia de color (Lab, aprox.) entre la cama puesta y nuestro producto
    'encuadre': 0.12,            # cuánto puede cambiar la proporción ancho/alto
}


class ImagenNoValida(ValueError):
    """Los bytes no son una imagen que se pueda abrir."""


# El navegador ya manda la foto achicada (1024 px); el servidor no abre nada que en memoria pase de unos cientos de
# MB. Una imagen chica en bytes y enorme en píxeles (75000×319) llenaba la memoria del Odoo de un solo proceso
# (auditoría 4).
MAX_PIXELES = 16_000_000
MAX_LADO = 8000


def _revisar_tamano(imagen, minimo=0):
    """Con lo que dice la cabecera, ANTES de abrirla: ni gigante ni diminuta (no se gasta memoria en lo rechazado)."""
    if imagen.width * imagen.height > MAX_PIXELES or max(imagen.size) > MAX_LADO:
        raise ImagenNoValida('muy_grande')
    if min(imagen.size) < minimo:
        raise ImagenNoValida('muy_chica')


def abrir(datos, minimo=0, lado_max=None):
    """La imagen en RGB, girada como se ve. Todo lo raro (también un EXIF corrupto) es ``ImagenNoValida``."""
    try:
        imagen = Image.open(io.BytesIO(datos))
        _revisar_tamano(imagen, minimo)   # antes de cargarla: un PNG liso de 280 KB puede pesar 1 GB abierto
        if lado_max and imagen.format == 'JPEG':
            imagen.draft('RGB', (lado_max * 2, lado_max * 2))   # el JPEG se decodifica ya achicado: menos memoria
        imagen.load()
        return ImageOps.exif_transpose(imagen).convert('RGB')
    except ImagenNoValida:
        raise
    except Exception as error:  # noqa: BLE001 — cualquier cosa rara de Pillow es «no es una imagen válida»
        raise ImagenNoValida(str(type(error).__name__)) from error


def _lab(rgb):
    """RGB (0-255) a Lab aproximado (D65); suficiente para comparar colores, no para colorimetría."""
    def lineal(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lineal(c) for c in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def distancia_color(a, b):
    la, lb = _lab(a), _lab(b)
    return math.dist(la, lb)


def _miniatura(imagen, lado):
    return imagen.resize((lado, lado), Image.Resampling.BOX)


def _promedio(pixeles):
    pixeles = list(pixeles)
    if not pixeles:
        return None
    n = len(pixeles)
    return tuple(sum(p[i] for p in pixeles) / n for i in range(3))


def color_del_producto(producto):
    """El color de nuestra cama: el centro de la foto, sin el fondo (el color de los bordes, si es parejo)."""
    mini = _miniatura(producto, MUESTRA)
    ancho = mini.width
    borde = [mini.getpixel((x, y)) for x in range(ancho) for y in (0, 1, ancho - 2, ancho - 1)] + \
            [mini.getpixel((x, y)) for y in range(ancho) for x in (0, 1, ancho - 2, ancho - 1)]
    fondo = _promedio(borde)
    dispersion = max(distancia_color(p, fondo) for p in borde) if fondo else 999
    cuarto = ancho // 4
    centro = [mini.getpixel((x, y)) for x in range(cuarto, ancho - cuarto) for y in range(cuarto, ancho - cuarto)]
    if fondo and dispersion < 30:   # fondo liso (blanco u otro color): lo que se parezca a él no es la cama
        propios = [p for p in centro if distancia_color(p, fondo) > 14]
        if len(propios) >= len(centro) * 0.08:
            centro = propios
    return _promedio(centro)


def _manchas(cambiadas, n):
    """Las manchas de celdas vecinas (4 vecinos) como listas de celdas, de la mayor a la menor."""
    pendientes = set(cambiadas)
    manchas = []
    while pendientes:
        pila = [pendientes.pop()]
        mancha = []
        while pila:
            x, y = pila.pop()
            mancha.append((x, y))
            for vecino in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if vecino in pendientes:
                    pendientes.remove(vecino)
                    pila.append(vecino)
        manchas.append(mancha)
    return sorted(manchas, key=len, reverse=True)


def _celdas_cambiadas(cuarto, resultado, umbral):
    """Las celdas de la cuadrícula donde el resultado se ve distinto de la foto del cuarto."""
    n = CUADRICULA
    a, b = _miniatura(cuarto, n), _miniatura(resultado, n)
    cambiadas = []
    for y in range(n):
        for x in range(n):
            pa, pb = a.getpixel((x, y)), b.getpixel((x, y))
            if sum(abs(pa[i] - pb[i]) for i in range(3)) / 3 > umbral:
                cambiadas.append((x, y))
    return cambiadas


def revisar(cuarto_bytes, resultado_bytes, producto_bytes, umbrales=None):
    """``(ok, motivo, detalle)``: ``motivo`` es ``None`` si pasa o una de las causas de arriba.

    ``detalle`` solo lleva números (para el registro del administrador y la prueba): nunca la imagen."""
    u = {**UMBRALES, **(umbrales or {})}
    try:
        cuarto, resultado, producto = abrir(cuarto_bytes), abrir(resultado_bytes), abrir(producto_bytes)
    except ImagenNoValida:
        return False, 'imagen_no_valida', {}
    proporcion_cuarto = cuarto.width / cuarto.height
    proporcion_resultado = resultado.width / resultado.height
    if abs(proporcion_resultado / proporcion_cuarto - 1) > u['encuadre']:
        return False, 'cambio_el_cuarto', {'encuadre': round(proporcion_resultado / proporcion_cuarto, 3)}
    n = CUADRICULA
    cambiadas = _celdas_cambiadas(cuarto, resultado, u['celda_cambiada'])
    fraccion = len(cambiadas) / (n * n)
    detalle = {'cambio': round(fraccion, 3)}
    if fraccion < u['min_cambio']:
        return False, 'no_se_ve_la_cama', detalle
    if fraccion > u['max_cambio']:
        return False, 'cambio_el_cuarto', detalle
    manchas = [m for m in _manchas(cambiadas, n) if len(m) >= u['celdas_minimas']]
    if not manchas:
        return False, 'no_se_ve_la_cama', detalle
    detalle['manchas'] = len(manchas)
    if len(manchas) > 1 and len(manchas[1]) >= len(manchas[0]) * u['segunda_mancha']:
        return False, 'varias_camas', detalle
    # El color de lo que se puso (la mancha mayor) contra el de nuestro producto.
    grande = _miniatura(resultado, MUESTRA)
    paso = MUESTRA / n
    pixeles = [grande.getpixel((min(int(x * paso) + dx, MUESTRA - 1), min(int(y * paso) + dy, MUESTRA - 1)))
               for x, y in manchas[0] for dx in range(int(paso)) for dy in range(int(paso))]
    puesto, nuestro = _promedio(pixeles), color_del_producto(producto)
    delta = distancia_color(puesto, nuestro)
    detalle['delta_color'] = round(delta, 1)
    if delta > u['delta_color']:
        return False, 'otro_color', detalle
    return True, None, detalle


def preparar_cuarto(datos, lado_max=1280):
    """La foto del cuarto, lista para mandar: sin EXIF (ni ubicación ni cámara), girada como se ve, de a lo más
    ``lado_max`` px y en JPEG. Lanza ``ImagenNoValida`` si no se puede abrir."""
    imagen = abrir(datos, minimo=320, lado_max=lado_max)
    if min(imagen.size) < 320:   # tras girarla y con draft, se revisa otra vez
        raise ImagenNoValida('muy_chica')
    imagen.thumbnail((lado_max, lado_max), Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=88, optimize=True)   # sin exif=: no se copia nada de los metadatos
    return salida.getvalue(), 'image/jpeg'


def preparar_resultado(datos, lado_max=1600):
    """El resultado de la IA, listo para guardar y mostrar: JPEG sin metadatos de a lo más ``lado_max`` px.
    Lanza ``ImagenNoValida`` si no se puede abrir."""
    imagen = abrir(datos, lado_max=lado_max)
    imagen.thumbnail((lado_max, lado_max), Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=90, optimize=True)
    return salida.getvalue(), 'image/jpeg'


def preparar_producto(datos, lado_max=1024):
    """La foto de nuestro producto, en JPEG de a lo más ``lado_max`` px (fondo blanco si traía transparencia)."""
    imagen = Image.open(io.BytesIO(datos))
    _revisar_tamano(imagen)
    imagen.load()
    if imagen.mode in ('RGBA', 'LA', 'P'):
        imagen = imagen.convert('RGBA')
        fondo = Image.new('RGB', imagen.size, (255, 255, 255))
        fondo.paste(imagen, mask=imagen.getchannel('A'))
        imagen = fondo
    imagen = imagen.convert('RGB')
    imagen.thumbnail((lado_max, lado_max), Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=90, optimize=True)
    return salida.getvalue(), 'image/jpeg'
