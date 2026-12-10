"""«Previsualiza tu cuarto»: el cliente sube la foto de su cuarto, elige una cama publicada y ve cómo quedaría.

El recorrido (``dcasa.cuarto._dcasa_generar``), todo en el servidor:

1. **Encendido.** Apagado de fábrica. ``apagado`` | ``admins`` (solo administradores y Gerencia) | ``publico``.
2. **Producto.** Solo uno publicado en este sitio, de una categoría habilitada y marcado como apto
   (``dcasa_cuarto_apto``). El cliente manda un número; nunca un texto ni un producto que no se vea en la tienda.
3. **Foto.** Base64 válido de 1,5 MB como mucho, JPEG/PNG/WebP de verdad (por los bytes), que Pillow pueda abrir, de al
   menos 320 px. Se vuelve a guardar SIN metadatos (EXIF: ubicación, cámara) y a 1280 px.
4. **Topes**, en una transacción corta aparte y ya confirmada antes de gastar nada: por persona (sin cuenta / con
   cuenta), por conexión, total del día y gasto del mes. Al llegar al gasto del mes la función se APAGA sola y avisa.
5. **IA** en el Worker de Juan (``POST /odoo/cuarto``): las instrucciones son fijas y viven allá; el cliente no
   escribe ni una palabra que llegue a la IA. Allá también se rechaza lo que no es un cuarto (con gente, sin piso…).
6. **Revisión liviana** del resultado (models/guardia.py). Si no pasa se pide UN segundo intento (otra petición del
   navegador, para no pasar del minuto por llamada); si tampoco pasa, nunca se muestra: sale un mensaje.
7. **Guardado temporal** de la foto y el resultado (models/almacen.py) y borrado a las 24 horas.

Las fotos nunca van a los registros (log), a ``ir.attachment`` ni a las copias de seguridad de la base.
"""
import base64
import logging
import secrets
import threading
from datetime import datetime, timedelta

import pytz

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_base.red import llave_ip
from odoo.addons.dcasa_buscar_foto.models.buscar_foto import CERROJO_TOPES as CERROJO_SALES
from odoo.addons.dcasa_buscar_foto.models.buscar_foto import decodificar_foto, huella
from odoo.sql_db import Cursor

from . import guardia

_logger = logging.getLogger(__name__)

# El nombre que ve el cliente (menú, botón, página): un solo lugar para cambiarlo.
NOMBRE = 'Previsualiza tu cuarto'
ZONA = 'America/Panama'
PARAM = 'dcasa_cuarto.'
MODOS = ('apagado', 'admins', 'publico')
GRUPOS = ('dcasa_base.group_gerencia', 'base.group_system')
FABRICA = {'sin_cuenta': 5, 'con_cuenta': 15, 'conexion': 30, 'total_dia': 300}
TOPE_MES_DE_FABRICA = 10.0
MAX_TOPE_MES = 1000.0
MAX_TOPE = 100000
# Lo que Meta publica para Muse Image (2026-08): 0,01 USD por imagen. Se ajusta en Sitio web › Previsualiza tu cuarto.
COSTO_POR_LLAMADA_DE_FABRICA = 0.01
RETENCION_HORAS_DE_FABRICA = 24
MAX_RETENCION_HORAS = 72
PROVEEDORES = ('muse',)
PROVEEDOR_DE_FABRICA = 'muse'
# Odoo espera más que el Worker (juan/src/odoo-panel-cuarto.ts, PLAZO_CUARTO_MS = 45 s; una prueba lo exige).
TIMEOUT_CUARTO = (3.05, 55)
# La imagen del resultado viaja en base64 dentro de la respuesta (más que los 256 KB de las demás rutas del panel).
MAX_RESPUESTA_CUARTO = 8 * 1024 * 1024
# Cuántas vistas a la vez por proceso (en producción hay uno solo: workers = 0). Casi todo el tiempo de una vista es
# esperar al Worker; lo que cuida es la memoria (cada foto abierta) y las conexiones a la base (el pool es de 16 para
# toda la tienda). Quien llega con los cupos llenos ESPERA su turno un rato corto, y solo unos pocos a la vez: la prueba
# de carga del 2026-12-10 mostró que con «rechazo al instante» la tercera persona que tocaba recibía «Ahora no podemos».
MAX_A_LA_VEZ = 3
MAX_EN_ESPERA = 3
ESPERA_TURNO_S = 15
_SEMAFORO = threading.BoundedSemaphore(MAX_A_LA_VEZ)
_EN_ESPERA = threading.BoundedSemaphore(MAX_EN_ESPERA)


def _tomar_turno():
    """``True`` si tomó un cupo (al instante o tras esperar hasta ``ESPERA_TURNO_S``); ``False`` si está lleno."""
    if _SEMAFORO.acquire(blocking=False):
        return True
    if not _EN_ESPERA.acquire(blocking=False):
        return False
    try:
        return _SEMAFORO.acquire(timeout=ESPERA_TURNO_S)
    finally:
        _EN_ESPERA.release()
CERROJO_TOPES = 0x0DCA5F071
INTENTOS_MAXIMOS = 2
# Lo que el Worker puede contestar cuando no hace la imagen (lista cerrada; lo demás se cuenta como «no_ahora»).
CAUSAS_DEL_CUARTO = ('no_interior', 'hay_gente', 'sin_piso', 'muy_oscura', 'de_lado')
CAUSAS_DE_FALLA = ('tope', 'proveedor_apagado', 'no_disponible', 'tardo', 'error', 'sin_clave')
CONCEPTO_DEL_GASTO = 'en-tu-cuarto'


class DcasaCuarto(models.AbstractModel):
    _name = 'dcasa.cuarto'
    _description = 'Previsualiza tu cuarto (la lógica de la tienda)'

    # ------------------------------------------------------------------
    # Ajustes (ir.config_parameter; se cambian en Sitio web › Previsualiza tu cuarto)
    # ------------------------------------------------------------------

    @api.model
    def _param(self, clave, defecto=None):
        return self.env['ir.config_parameter'].sudo().get_param(PARAM + clave, defecto)

    @api.model
    def _numero(self, clave, defecto, tipo=int, minimo=0, maximo=None):
        try:
            valor = tipo(self._param(clave) or defecto)
        except (TypeError, ValueError):
            valor = defecto
        valor = max(valor, minimo)
        return min(valor, maximo) if maximo is not None else valor

    @api.model
    def _modo(self):
        valor = str(self._param('modo', 'apagado') or 'apagado').strip().lower()
        return valor if valor in MODOS else 'apagado'

    @api.model
    def _es_equipo(self, usuario):
        return bool(usuario) and not usuario._is_public() and any(usuario.has_group(g) for g in GRUPOS)

    @api.model
    def _activa_para(self, usuario):
        """¿Puede ESTA persona usar el visualizador ahora? ``apagado``: nadie; ``admins``: solo el equipo."""
        modo = self._modo()
        return modo == 'publico' or (modo == 'admins' and self._es_equipo(usuario))

    @api.model
    def _publica(self):
        """¿Se dibujan la opción del menú y los botones de las fichas? Solo con el modo ``publico``: en ``admins`` se
        entra por la dirección (las páginas se guardan en el borde y no saben quién mira)."""
        return self._modo() == 'publico'

    @api.model
    def _topes(self):
        return {c: self._numero(c, v, minimo=0, maximo=MAX_TOPE) for c, v in FABRICA.items()}

    @api.model
    def _tope_mes(self):
        return self._numero('tope_mes_usd', TOPE_MES_DE_FABRICA, float, 0.0, MAX_TOPE_MES)

    @api.model
    def _costo_por_llamada(self):
        return self._numero('costo_por_llamada_usd', COSTO_POR_LLAMADA_DE_FABRICA, float, 0.0, 10.0)

    @api.model
    def _retencion_horas(self):
        return self._numero('retencion_horas', RETENCION_HORAS_DE_FABRICA, int, 1, MAX_RETENCION_HORAS)

    @api.model
    def _turnstile_clave_publica(self):
        """La clave pública de Turnstile si el sitio lo tiene (las dos claves y el módulo de Odoo); si no, ``''``."""
        Parametro = self.env['ir.config_parameter'].sudo()
        publica = (Parametro.get_param('cf.turnstile_site_key') or '').strip()
        secreta = (Parametro.get_param('cf.turnstile_secret_key') or '').strip()
        if not (publica and secreta) or not hasattr(self.env['ir.http'], '_verify_turnstile_token'):
            return ''
        return publica

    @api.model
    def _proveedor(self):
        valor = str(self._param('proveedor', PROVEEDOR_DE_FABRICA) or '').strip().lower()
        return valor if valor in PROVEEDORES else PROVEEDOR_DE_FABRICA

    @api.model
    def _categorias(self):
        """Las categorías públicas habilitadas (de fábrica, Recámaras; más en Sitio web › Previsualiza tu cuarto)."""
        ids = [int(i) for i in str(self._param('categorias', '') or '').split(',') if i.strip().isdigit()]
        Categoria = self.env['product.public.category'].sudo()
        if ids:
            return Categoria.browse(ids).exists()
        recamaras = self.env.ref('website_dcasa.public_category_recamaras', False)
        return recamaras or Categoria.browse()

    # ------------------------------------------------------------------
    # Fechas
    # ------------------------------------------------------------------

    @api.model
    def _ahora_local(self, ahora=None):
        return pytz.utc.localize(ahora or fields.Datetime.now()).astimezone(pytz.timezone(ZONA))

    @api.model
    def _inicio_del_dia(self, ahora=None):
        local = self._ahora_local(ahora)
        inicio = pytz.timezone(ZONA).localize(datetime(local.year, local.month, local.day))
        return inicio.astimezone(pytz.utc).replace(tzinfo=None)

    @api.model
    def _inicio_del_mes(self, ahora=None):
        local = self._ahora_local(ahora)
        inicio = pytz.timezone(ZONA).localize(datetime(local.year, local.month, 1))
        return inicio.astimezone(pytz.utc).replace(tzinfo=None)

    # ------------------------------------------------------------------
    # El producto: solo lo publicado, habilitado y marcado como apto
    # ------------------------------------------------------------------

    @api.model
    def _dominio_elegible(self, website):
        return [('is_published', '=', True), ('dcasa_cuarto_apto', '=', True),
                ('public_categ_ids', 'child_of', self._categorias().ids)] + website._dcasa_dominio_publicado()

    @api.model
    def _producto_elegible(self, website, producto_id):
        """La plantilla si es un entero positivo de un producto elegible; si no, vacío. Se valida SIEMPRE aquí."""
        Plantilla = self.env['product.template']
        if isinstance(producto_id, bool) or not isinstance(producto_id, int) or producto_id <= 0:
            return Plantilla.browse()
        if not self._categorias():
            return Plantilla.browse()
        return Plantilla.sudo().search(self._dominio_elegible(website) + [('id', '=', producto_id)], limit=1)

    # ------------------------------------------------------------------
    # Gasto del mes y apagado automático
    # ------------------------------------------------------------------

    @api.model
    def _gasto_mes(self, ahora=None):
        """Lo gastado en el mes (Panamá) más lo que está en curso (cada vista en curso puede costar una llamada)."""
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        ahora = ahora or fields.Datetime.now()
        filas = Uso._read_group([('fecha', '>=', self._inicio_del_mes(ahora))], [], ['costo_usd:sum'])
        gastado = filas[0][0] if filas and filas[0][0] else 0.0
        en_curso = Uso.search_count([('resultado', '=', 'reservado'), ('fecha', '>=', ahora - timedelta(minutes=5))])
        return gastado + en_curso * self._costo_por_llamada()

    @api.model
    def _hay_presupuesto(self, extra=0.0):
        return self._gasto_mes() + extra <= self._tope_mes() + 1e-9

    @api.model
    def _apagar_por_tope(self):
        """Llegó al gasto del mes: se apaga sola, queda en el registro y se avisa (en transacción propia)."""
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            if env['dcasa.cuarto']._modo() == 'apagado':
                return
            env['ir.config_parameter'].set_param(PARAM + 'modo', 'apagado')
            if 'dcasa.tienda.pendiente' in env:
                env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'previsualiza tu cuarto')
        _logger.warning('Previsualiza tu cuarto: se apagó solo, llegó al gasto del mes.')
        if 'dcasa.mantenimiento' in self.env:
            self.env['dcasa.mantenimiento'].sudo()._alertar(
                'cuarto_tope',
                "«Previsualiza tu cuarto» se apagó solo: llegó al tope de gasto del mes. Para volver a encenderlo, "
                'sube el tope en Sitio web › Previsualiza tu cuarto.', 'dcasa.cuarto')

    # ------------------------------------------------------------------
    # La reserva del cupo (transacción corta aparte)
    # ------------------------------------------------------------------

    @api.model
    def _reservar(self, usuario_id, sesion, conexion, producto_id):
        """Cuenta y, si hay cupo, anota la vista en una transacción PROPIA que se confirma al salir (antes de gastar).
        Devuelve ``(id, token, None)`` o ``(None, None, motivo)``: ``dia`` | ``persona`` | ``conexion`` | ``mes``."""
        con_cuenta = bool(usuario_id) and not self.env['res.users'].sudo().browse(usuario_id)._is_public()
        with self.env.registry.cursor() as cr:
            if isinstance(cr, Cursor):
                cr.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED')
            cr.execute('SELECT pg_advisory_xact_lock(%s)', [CERROJO_TOPES])
            # La sal del día la comparte «Busca con una foto»: se crea con SU cerrojo tomado (dos primeras peticiones
            # del día, una de cada función, no chocan al crearla). Siempre en este orden: primero el nuestro.
            cr.execute('SELECT pg_advisory_xact_lock(%s)', [CERROJO_SALES])
            env = api.Environment(cr, SUPERUSER_ID, {})
            Cuarto, Uso = env['dcasa.cuarto'], env['dcasa.cuarto.uso']
            topes = Cuarto._topes()
            ahora = fields.Datetime.now()
            hoy = [('fecha', '>=', Cuarto._inicio_del_dia(ahora))]
            sal_hoy, _sal_ayer = env['dcasa.buscar.foto']._dcasa_sales(ahora)
            h_visitante = huella(sal_hoy, 'cv', sesion)
            h_conexion = huella(sal_hoy, 'cc', llave_ip(conexion) if conexion else None)
            h_usuario = huella(sal_hoy, 'cu', str(usuario_id)) if con_cuenta else False
            if not Cuarto._hay_presupuesto(Cuarto._costo_por_llamada()):
                return None, None, 'mes'
            if Uso.search_count(hoy) >= topes['total_dia']:
                return None, None, 'dia'
            if con_cuenta:
                if Uso.search_count(hoy + [('huella_usuario', '=', h_usuario)]) >= topes['con_cuenta']:
                    return None, None, 'persona'
            elif h_visitante and Uso.search_count(
                    hoy + [('huella_visitante', '=', h_visitante)]) >= topes['sin_cuenta']:
                return None, None, 'persona'
            if h_conexion and Uso.search_count(hoy + [('huella_conexion', '=', h_conexion)]) >= topes['conexion']:
                return None, None, 'conexion'
            token = secrets.token_urlsafe(24)
            uso = Uso.create({'producto_id': producto_id, 'token': token, 'proveedor': Cuarto._proveedor(),
                              'huella_visitante': h_visitante or False, 'huella_conexion': h_conexion or False,
                              'huella_usuario': h_usuario or False})
            return uso.id, token, None

    @api.model
    def _anotar(self, uso_id, **valores):
        """El resultado, en otra transacción corta. ``costo_usd`` y ``intentos`` se SUMAN a lo anotado."""
        sumar = {c: valores.pop(c) for c in ('costo_usd', 'intentos') if c in valores}
        asignaciones = [f'{c} = %s' for c in valores] + [f'{c} = COALESCE({c}, 0) + %s' for c in sumar]
        if not asignaciones:
            return
        try:
            with self.env.registry.cursor() as cr:
                cr.execute(f'UPDATE dcasa_cuarto_uso SET {", ".join(asignaciones)} WHERE id = %s',  # noqa: S608 — nombres fijos
                           [*valores.values(), *sumar.values(), uso_id])
        except Exception:  # noqa: BLE001 — las cifras nunca le cambian la página al cliente
            _logger.warning('Previsualiza tu cuarto: no se pudo anotar el resultado de una vista.', exc_info=True)

    # ------------------------------------------------------------------
    # La IA (Worker de Juan)
    # ------------------------------------------------------------------

    @api.model
    def _llamar_proveedor(self, cuarto, producto, intento):
        """``{ok, causa, imagen_base64, costo_usd}`` con todo ya validado. ``ok`` falso: ``causa`` de lista cerrada."""
        respuesta = self.env['dcasa.juan.cliente'].sudo()._pedir(
            'POST', '/odoo/cuarto',
            {'proveedor': self._proveedor(), 'intento': intento, 'costo_por_llamada_usd': self._costo_por_llamada(),
             'cuarto': {'mime': 'image/jpeg', 'base64': base64.b64encode(cuarto).decode()},
             'producto': {'mime': 'image/jpeg', 'base64': base64.b64encode(producto).decode()}},
            timeout=TIMEOUT_CUARTO, max_respuesta=MAX_RESPUESTA_CUARTO)
        cuerpo = respuesta.get('cuerpo') if isinstance(respuesta.get('cuerpo'), dict) else {}
        if respuesta.get('error') or not respuesta.get('conectado') or cuerpo.get('ok') is not True:
            causa = cuerpo.get('causa') if isinstance(cuerpo.get('causa'), str) else None
            if causa not in CAUSAS_DEL_CUARTO + CAUSAS_DE_FALLA:
                causa = respuesta.get('causa') if respuesta.get('causa') in ('tardo',) else 'error'
            _logger.info('Previsualiza tu cuarto: el Worker no hizo la imagen (%s).', causa)
            costo = cuerpo.get('costo_usd')
            valido = isinstance(costo, (int, float)) and not isinstance(costo, bool) and costo >= 0
            costo = float(costo) if valido else 0.0
            vacio_con_200 = respuesta.get('estado_http') == 200 and not cuerpo   # no se pudo leer: pudo cobrarse
            if (causa == 'tardo' or vacio_con_200) and not costo:
                costo = self._costo_por_llamada()   # no sabemos si Meta alcanzó a cobrarla: se cuenta (más seguro)
            return {'ok': False, 'causa': causa, 'imagen_base64': None, 'costo_usd': costo}
        imagen, costo = cuerpo.get('imagen_base64'), cuerpo.get('costo_usd')
        if not isinstance(imagen, str) or not imagen:
            return {'ok': False, 'causa': 'error', 'imagen_base64': None, 'costo_usd': self._costo_por_llamada()}
        if isinstance(costo, bool) or not isinstance(costo, (int, float)) or costo < 0:
            costo = self._costo_por_llamada()
        return {'ok': True, 'causa': None, 'imagen_base64': imagen, 'costo_usd': float(costo)}

    # ------------------------------------------------------------------
    # El recorrido
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_generar(self, website, usuario, sesion, conexion, producto_id, foto_base64):
        """``{estado, token?, tope?, causa?}``. Estados: ``listo`` | ``reintentar`` | ``apagado`` | ``producto`` |
        ``formato`` | ``limite`` | ``no_sirve`` | ``no_fiel`` | ``no_ahora`` |
        ``ocupado`` (los cupos a la vez, llenos). Nunca lanza por culpa del Worker."""
        if not self._activa_para(usuario):
            return {'estado': 'apagado'}
        producto = self._producto_elegible(website, producto_id)
        if not producto:
            return {'estado': 'producto'}
        foto = decodificar_foto(foto_base64)
        if not foto:
            return {'estado': 'formato'}
        # El semáforo cubre también la decodificación de la imagen (es lo que más memoria usa).
        if not _tomar_turno():
            _logger.info('Previsualiza tu cuarto: ya hay %s vistas a la vez en este proceso.', MAX_A_LA_VEZ)
            return {'estado': 'ocupado'}
        try:
            try:
                cuarto, _mime = guardia.preparar_cuarto(foto[0])
                nuestro, _mime = guardia.preparar_producto(base64.b64decode(producto.image_1024 or b''))
            except guardia.ImagenNoValida:
                return {'estado': 'formato'}
            except Exception:  # noqa: BLE001 — la foto del producto falta o no se abre: no es culpa del cliente
                _logger.warning('Previsualiza tu cuarto: no se pudo abrir la foto del producto %s.', producto.id,
                                exc_info=True)
                return {'estado': 'producto'}
            del foto
            uso_id, token, tope = self._reservar(usuario.id, sesion, conexion, producto.id)
            if tope:
                if tope == 'mes':
                    self._apagar_por_tope()
                    return {'estado': 'apagado'}
                return {'estado': 'limite', 'tope': tope}
            try:
                self.env['dcasa.cuarto.imagen']._dcasa_guardar(
                    uso_id, token, 'antes', cuarto, 'image/jpeg', self._retencion_horas())
            except Exception:  # noqa: BLE001 — sin dónde guardar no se sigue (y no se gasta)
                _logger.warning('Previsualiza tu cuarto: no se pudo guardar la foto del cuarto.', exc_info=True)
                self._anotar(uso_id, resultado='falla', motivo='sin_almacen')
                return {'estado': 'no_ahora'}
            return self._intento(uso_id, token, cuarto, nuestro, 1)
        finally:
            _SEMAFORO.release()

    @api.model
    def _es_de(self, uso, usuario, sesion):
        """¿Esa vista es de esta persona (misma sesión, o misma cuenta)? Con la sal de hoy o la de ayer: una vista
        de las 11:59 p. m. se reconoce después de la medianoche. Solo lee las sales (nunca las crea)."""
        if not uso:
            return False
        hoy = self.env['dcasa.buscar.foto']._dcasa_ahora_local().date()
        sales = self.env['dcasa.buscar.foto.sal'].sudo().search(
            [('fecha', 'in', [hoy, hoy - timedelta(days=1)])]).mapped('valor')
        con_cuenta = usuario and not usuario._is_public()
        for sal in sales:
            if sesion and uso.huella_visitante and uso.huella_visitante == huella(sal, 'cv', sesion):
                return True
            if con_cuenta and uso.huella_usuario and uso.huella_usuario == huella(sal, 'cu', str(usuario.id)):
                return True
        return False

    @api.model
    def _puede_reusar(self, token, usuario, sesion):
        """¿Hay foto vigente de esa vista y es de esta persona? Sin bajar la foto (para pintar la página)."""
        if not isinstance(token, str) or not token:
            return False
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', token)], limit=1)
        return self._es_de(uso, usuario, sesion) and bool(self.env['dcasa.cuarto.imagen'].sudo().search_count(
            [('uso_id', '=', uso.id), ('tipo', '=', 'antes'), ('vence_en', '>', fields.Datetime.now())]))

    @api.model
    def _foto_de(self, token, usuario, sesion):
        """La foto del cuarto (base64) de una vista anterior de esta misma persona, para «Probar otra cama» sin
        subirla otra vez; ``None`` si no es suya, ya venció o no existe."""
        if not isinstance(token, str) or not token:
            return None
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', token)], limit=1)
        if not self._es_de(uso, usuario, sesion):
            return None
        antes = self.env['dcasa.cuarto.imagen']._dcasa_leer(token, 'antes')
        return base64.b64encode(antes[0]).decode() if antes else None

    @api.model
    def _dcasa_reintentar(self, website, usuario, sesion, token):
        """El segundo intento de una vista que no pasó la revisión: misma persona y misma foto, sin subirla otra vez.

        Se puede pedir más de una vez sin gastar de más (el navegador lo repite si se cortó la red o si la persona
        canceló): el intento se TOMA en la base antes de llamar a la IA, así que dos pedidos a la vez no llaman dos
        veces; si el intento ya terminó, contesta lo que salió (si salió bien, el resultado ya pagado no se pierde).
        Auditoría final, 2026-12-10."""
        if not self._activa_para(usuario) or not isinstance(token, str):
            return {'estado': 'apagado'}
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', token)], limit=1)
        uso.invalidate_recordset()   # el resultado lo anota otra transacción: se lee de la base, no de la memoria
        if not self._es_de(uso, usuario, sesion):
            return {'estado': 'formato'}   # no es de esta persona: se empieza de nuevo
        if uso.resultado == 'listo':
            return {'estado': 'listo', 'token': token}
        if uso.resultado == 'no_fiel':
            return {'estado': 'no_fiel'}
        if uso.resultado == 'rechazada':
            return {'estado': 'no_sirve', 'causa': uso.motivo}
        if uso.resultado != 'reservado':
            return {'estado': 'no_ahora'}
        producto = self._producto_elegible(website, uso.producto_id.id)
        cuarto = self.env['dcasa.cuarto.imagen']._dcasa_leer(token, 'antes')
        if not producto or not cuarto:
            return {'estado': 'producto' if not producto else 'formato'}
        try:
            nuestro, _mime = guardia.preparar_producto(base64.b64decode(producto.image_1024 or b''))
        except Exception:  # noqa: BLE001
            return {'estado': 'producto'}
        if not _tomar_turno():
            return {'estado': 'ocupado'}
        try:
            if not self._tomar_segundo_intento(uso.id):
                return {'estado': 'en_curso'}   # el primero todavía no termina, o el segundo ya está corriendo
            return self._intento(uso.id, token, cuarto[0], nuestro, 2, contar=False)
        finally:
            _SEMAFORO.release()

    @api.model
    def _tomar_segundo_intento(self, uso_id):
        """Marca el segundo intento como tomado, en una transacción propia y de una sola vez (``UPDATE … RETURNING``):
        de dos pedidos a la vez, solo uno lo consigue."""
        with self.env.registry.cursor() as cr:
            cr.execute("UPDATE dcasa_cuarto_uso SET intentos = 2 "
                       "WHERE id = %s AND resultado = 'reservado' AND intentos = 1 RETURNING id", [uso_id])
            return bool(cr.fetchone())

    @api.model
    def _intento(self, uso_id, token, cuarto, nuestro, intento, contar=True):
        # La vista ya está reservada (``_gasto_mes`` cuenta una llamada por cada vista en curso): no se suma otra.
        if not self._hay_presupuesto():
            self._anotar(uso_id, resultado='falla', motivo='tope_mes')
            self._apagar_por_tope()
            return {'estado': 'apagado'}
        respuesta = self._llamar_proveedor(cuarto, nuestro, intento)
        self._anotar(uso_id, costo_usd=respuesta['costo_usd'], intentos=1 if contar else 0)
        if not respuesta['ok']:
            causa = respuesta['causa']
            if causa in CAUSAS_DEL_CUARTO:
                self._anotar(uso_id, resultado='rechazada', motivo=causa)
                return {'estado': 'no_sirve', 'causa': causa}
            self._anotar(uso_id, resultado='falla', motivo=causa)
            return {'estado': 'no_ahora'}
        try:
            imagen = base64.b64decode(respuesta['imagen_base64'], validate=True)
        except (ValueError, TypeError):
            self._anotar(uso_id, resultado='falla', motivo='imagen_rota')
            return {'estado': 'no_ahora'}
        try:
            imagen, _mime = guardia.preparar_resultado(imagen)
        except guardia.ImagenNoValida:
            self._anotar(uso_id, resultado='falla', motivo='imagen_rota')
            return {'estado': 'no_ahora'}
        ok, motivo, detalle = guardia.revisar(cuarto, imagen, nuestro)
        _logger.info('Previsualiza tu cuarto: revisión %s %s', motivo or 'ok', detalle)
        if ok:
            _mime = 'image/jpeg'
            try:
                self.env['dcasa.cuarto.imagen']._dcasa_guardar(
                    uso_id, token, 'despues', imagen, _mime, self._retencion_horas())
            except Exception:  # noqa: BLE001
                _logger.warning('Previsualiza tu cuarto: no se pudo guardar el resultado.', exc_info=True)
                self._anotar(uso_id, resultado='falla', motivo='sin_almacen')
                return {'estado': 'no_ahora'}
            self._anotar(uso_id, resultado='listo', motivo='')
            return {'estado': 'listo', 'token': token}
        if intento < INTENTOS_MAXIMOS:
            self._anotar(uso_id, motivo=motivo)
            return {'estado': 'reintentar', 'token': token}
        self._anotar(uso_id, resultado='no_fiel', motivo=motivo)
        return {'estado': 'no_fiel'}
