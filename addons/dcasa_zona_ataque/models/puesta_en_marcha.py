"""La «puesta en marcha» de la Zona de Ataque: una lista clara de qué falta llenar o encender para que cada cosa
funcione, en palabras sencillas y con el sitio exacto donde se arregla.

Hoy los ajustes son un formulario normal con muchos campos vacíos y es fácil dejar algo sin poner (sin el tope por hora,
por ejemplo, la ráfaga y el lote no funcionan). Esta API es SOLO de lectura: no enciende ni cambia nada, no sugiere
ningún valor de negocio (ni descuento, ni comisión, ni topes) y nunca devuelve un secreto (ni claves, ni números de
cuenta completos). La pantalla (``static/src/pantalla/js/puesta_en_marcha.js``) solo pinta lo que dice y abre las
pantallas de Odoo que ya existen.

``za_puesta_en_marcha()`` (solo Gerencia y administración; ni la persona de la Zona, ni un agente, ni una vendedora)::

    {listo, resumen, faltan, cuidados, conteos: {listo, falta, cuidado, opcional}, generado_en,
     grupos: [{clave, titulo, items: [{clave, titulo, estado, que_es, que_pasa_si_falta, valor, detalle,
                                       accion: {texto, tipo, destino, donde, puede}}]}]}

* ``estado``: ``listo`` (ya está) · ``falta`` (esa función no trabaja hasta que se arregle) · ``cuidado`` (funciona,
  pero conviene mirarlo, o no se pudo comprobar) · ``opcional`` (no hace falta; mejora la Zona).
* ``listo`` (arriba) es verdadero cuando no hay nada en ``falta``.
* ``accion.tipo``: ``accion`` (``destino`` es el id externo de una acción de Odoo que ya existe) · ``registro``
  (``destino`` es ``modelo:id``: la ficha de ese registro) · ``ninguna`` (no hay nada que abrir desde aquí).
  ``accion.puede`` dice si ESTE usuario tiene permiso para abrir ese sitio (si no, la pantalla lo avisa en vez de dar un
  error).

Cada chequeo va aparte y con su propia protección: uno que se rompe sale en «cuidado» con «No pude comprobarlo» y no
tira la pantalla. Lo único que sale a la red es una pregunta al Worker de Juan (``GET /odoo/salud``) con un plazo corto.
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models.cliente_worker_panel import TIMEOUT_RAPIDO
from odoo.exceptions import AccessError

from . import reglas as R
from .ajustes import es_agente

_logger = logging.getLogger(__name__)

LISTO, FALTA, CUIDADO, OPCIONAL = 'listo', 'falta', 'cuidado', 'opcional'
ESTADOS = (LISTO, FALTA, CUIDADO, OPCIONAL)
NO_PUDE = 'No pude comprobarlo'
NOMBRES_A_LA_VISTA = 5           # cuántos nombres de personas se escriben en «Personas de la Zona»
ULTIMOS_DIGITOS = 4              # de una cuenta bancaria solo se dicen los últimos números
# El tope de personas nuevas por día con que viene el puente de WhatsApp (puente-wa/wrangler.jsonc, LIMITE_FRIOS_DIA:
# 15; 0 = sin tope). El servidor no lo puede leer: solo se usa para avisar «confírmalo».
PUENTE_FRIOS_POR_DIA_DE_FABRICA = 15

# Las pantallas de Odoo que ya existen (id externo de su acción). Se resuelven con ``raise_if_not_found=False``: un
# módulo que no está instalado deja el botón sin destino, no rompe la pantalla.
ACCION_AJUSTES_DE_LA_ZONA = 'dcasa_zona_ataque.accion_za_ajustes'
ACCION_AJUSTES_DE_JUAN = 'dcasa_conversaciones.action_dcasa_juan_ajustes'
ACCION_CONEXIONES = 'dcasa_conversaciones.accion_conexiones'
ACCION_USUARIOS = 'base.action_res_users'
ACCION_AGENTES = 'dcasa_brian.accion_agentes_ia'
ACCION_TELEGRAM = 'dcasa_brian.action_brian_telegram_enlace'
ACCION_PROVEEDORES_DE_PAGO = 'payment.action_payment_provider'
ACCION_COMISION = 'dcasa_zona_ataque.accion_za_comision_reglas'
ACCION_LA_ZONA = 'dcasa_zona_ataque.accion_za_pantalla'

# Lo que cada cosa ES y lo que pasa si falta, en palabras sencillas: no depende de los datos (así, un chequeo roto igual
# dice de qué cosa se trata). Orden: grupo → items.
GRUPOS = (
    ('personas', 'Quién trabaja la Zona', (
        ('personas', 'Personas de la Zona',
         'Las personas que trabajan la lista de clientes: les escriben, cierran ventas y mandan los comprobantes a '
         'Caja.',
         'Sin ninguna persona con el rol, Sofía no pasa clientes a la Zona: se quedan con las vendedoras como '
         'siempre.'),
        ('boton_rojo', 'Botón rojo (pausar la Zona)',
         'El freno de emergencia: con la Zona pausada no sale ningún mensaje, ni de las personas, ni de los agentes, '
         'ni de Juan, ni lo que estaba programado.',
         'No es algo que se arregle: solo avisa si la Zona está pausada ahora. Con la Zona pausada nada se envía.'),
        ('agentes', 'Agentes de IA',
         'Asistentes de inteligencia artificial (Claude, Hark…) que ayudan a la persona de la Zona. Pueden consultar y '
         'proponer; el pago nunca lo confirman, y si los pausas solo consultan.',
         'No pasa nada: son opcionales. La Zona funciona igual solo con personas.'),
    )),
    ('qr', 'Escribir por el WhatsApp de seguimiento', (
        ('qr', 'WhatsApp de seguimiento (el del QR)',
         'El número de WhatsApp con el que la Zona le escribe primero a los clientes cuando ya pasaron las 24 horas '
         'del WhatsApp oficial. Tiene que estar encendido en Ajustes de Juan y conectado (escaneado).',
         'La Zona no puede escribir ni programar ningún mensaje.'),
        ('tope_dia', 'Personas nuevas por día',
         'Cuántas personas que nunca le escribieron a ese número se pueden contactar por día desde la Zona.',
         'Sin tope se puede escribir a muchas personas nuevas el mismo día, y escribir de golpe a gente que no te '
         'conoce es lo que hace que WhatsApp bloquee un número.'),
        ('tope_hora', 'Clientes por hora (ráfaga y lote)',
         'Cuántos clientes por hora salen de la ráfaga y del envío masivo (el lote de hoy). Lo que no cabe en la hora '
         'queda programado para la siguiente.',
         'La ráfaga y el lote de hoy quedan apagados: no se puede usar ninguno de los dos.'),
        ('worker', 'Juan en modo Zona (el Worker)',
         'El programa de Juan, en Cloudflare, que revisa cada mensaje antes de salir y sigue a los clientes. Tiene que '
         'estar conectado y ser una versión que ya trae el modo Zona.',
         'La guardia de salida no puede revisar los mensajes y la Zona no escribe (falla cerrado: ante la duda, no '
         'sale nada).'),
        ('vuelta_juan', 'Minutos para que vuelva Juan',
         'Cuánto calla Juan después de que la persona de la Zona le escribe a un cliente (cada mensaje lo renueva).',
         'Nada se rompe: usa la pausa de siempre de Juan.'),
    )),
    ('ventas', 'Cerrar las ventas', (
        ('descuento', 'Descuento máximo de la Zona',
         'Lo máximo que la Zona puede ofrecer de descuento (aparte del tope de las vendedoras). Juan, en modo Zona, '
         'tampoco ofrece más.',
         'La Zona no ofrece ningún descuento: vende al precio de lista.'),
        ('banco', 'Cuenta bancaria para transferencias',
         'La cuenta de la empresa que se le manda al cliente cuando quiere pagar por transferencia. El sistema nunca '
         'inventa datos bancarios: usa la que está en la ficha de la empresa.',
         'El botón de pagar por transferencia da error: la persona tendría que escribirle los datos a mano.'),
        ('pagos', 'Formas de pago que se ofrecen',
         'Cómo puede pagar el cliente desde la Zona: en el sitio web, con tarjeta (Tilopay), con Yappy, por '
         'transferencia o en abonos. Tarjeta y Yappy dependen de lo que ya tiene encendido la tienda.',
         'Solo se ofrece pagar en el sitio, por transferencia o en abonos. No es un problema: es menos comodidad para '
         'el cliente.'),
    )),
    ('sofia', 'A quién le pasa Sofía', (
        ('sofia', 'Sofía: la revisión de cada mañana y el pase',
         'Sofía revisa el CRM cada mañana y pasa SOLA a la Zona a los clientes del WhatsApp oficial que ya pasaron 24 '
         'horas y cumplen la regla (sin mandarles ningún mensaje).',
         'Nadie pasa solo a la Zona: la lista solo crece cuando alguien toca «Revisar ahora».'),
        ('senales', 'Señales de intención de compra',
         'Las palabras que le dicen a Sofía que un cliente quiere comprar (precio, entrega, medidas, fotos, una '
         'fecha). Hay unas de siempre; aquí puedes sumar más.',
         'No pasa nada: se usan las de siempre.'),
    )),
    ('resultados', 'Resultados y avisos', (
        ('comision', 'Comisión de la Zona',
         'Las cifras con las que se calcula lo que gana la Zona por cada venta (las pones tú, con fecha de inicio, y '
         'solo valen hacia adelante).',
         'No se calcula ninguna comisión: las ventas se atribuyen a la Zona igual, pero sin monto para pagar.'),
        ('telegram', 'Telegram de Gerencia',
         'El aviso por Telegram de cada venta de la Zona y el resumen de las 8 p. m. Llega a quien de Gerencia tenga '
         'su Telegram vinculado.',
         'Nadie recibe esos avisos: las ventas se cuentan igual, pero te enteras mirando la pantalla.'),
    )),
)
TEXTOS = {clave: (titulo, que_es, que_pasa) for _g, _t, items in GRUPOS for clave, titulo, que_es, que_pasa in items}


def accion(texto, destino=None, *, tipo='accion', donde='', permiso='write'):
    """El botón de un item. Sin ``destino`` no hay nada que abrir (``tipo`` ``ninguna``). ``permiso``: lo que hace
    falta poder hacer en ese sitio para arreglar lo que pide el item (casi siempre cambiar algo: ``write``)."""
    if not destino:
        return {'texto': texto, 'tipo': 'ninguna', 'destino': '', 'donde': donde, 'puede': True}
    return {'texto': texto, 'tipo': tipo, 'destino': destino, 'donde': donde, 'puede': True, 'permiso': permiso}


def paquete(estado, valor='', detalle='', boton=None):
    return {'estado': estado, 'valor': valor, 'detalle': detalle, 'accion': boton}


def en_plural(n, uno, varios):
    return f'{n} {uno if n == 1 else varios}'


class ZaPuestaEnMarcha(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # La API
    # ------------------------------------------------------------------

    @api.model
    def za_puesta_en_marcha(self):
        """Qué falta llenar o encender para que cada cosa de la Zona funcione (solo lee; ver el módulo)."""
        self._za_exigir_jefe_de_la_zona()
        grupos, conteos = [], dict.fromkeys(ESTADOS, 0)
        for clave_grupo, titulo_grupo, items in GRUPOS:
            lista = []
            for clave, titulo, que_es, que_pasa in items:
                item = self._pm_item(clave, titulo, que_es, que_pasa)
                conteos[item['estado']] += 1
                lista.append(item)
            grupos.append({'clave': clave_grupo, 'titulo': titulo_grupo, 'items': lista})
        faltan, cuidados = conteos[FALTA], conteos[CUIDADO]
        return {'listo': faltan == 0, 'resumen': self._pm_resumen(faltan, cuidados), 'faltan': faltan,
                'cuidados': cuidados, 'conteos': conteos, 'grupos': grupos,
                'generado_en': H.a_iso(fields.Datetime.now())}

    @api.model
    def _za_exigir_jefe_de_la_zona(self):
        """Solo Gerencia y administración (``_za_quien``), y nunca un agente aunque su usuario tenga esos grupos."""
        usuario = self._za_quien(solo_gerencia=True)
        if es_agente(usuario) and not self.env.su:
            raise AccessError(self.env._('Un agente de IA no ve la puesta en marcha: es de Gerencia y administración.'))
        return usuario

    @api.private
    @api.model
    def _pm_resumen(self, faltan, cuidados):
        if faltan:
            return self.env._('Te falta 1 cosa para que todo funcione.') if faltan == 1 else self.env._(
                'Te faltan %s cosas para que todo funcione.', faltan)
        if cuidados:
            return self.env._('Lo necesario está listo. Revisa 1 cosa con cuidado.') if cuidados == 1 else self.env._(
                'Lo necesario está listo. Revisa %s cosas con cuidado.', cuidados)
        return self.env._('Todo listo: la Zona tiene lo necesario para funcionar.')

    @api.private
    @api.model
    def _pm_item(self, clave, titulo, que_es, que_pasa):
        """Un item ya armado. El chequeo corre aparte (``_pm_chequeo_<clave>``) y, pase lo que pase, la pantalla
        recibe un item: si el chequeo se rompe, sale «cuidado» con «No pude comprobarlo»."""
        try:
            with self.env.cr.savepoint():
                datos = getattr(self, f'_pm_chequeo_{clave}')()
        except Exception:   # noqa: BLE001 — un chequeo roto no tira la pantalla
            _logger.warning('Zona de Ataque: no se pudo comprobar «%s» de la puesta en marcha.', clave, exc_info=True)
            datos = paquete(CUIDADO, self.env._(NO_PUDE), self.env._(
                'Algo falló al mirar esto. Pulsa «Comprobar de nuevo»; si sigue igual, avísale a quien instala el '
                'sistema.'))
        boton = self._pm_con_permiso(datos.get('accion'))
        return {'clave': clave, 'titulo': titulo, 'estado': datos['estado'], 'que_es': que_es,
                'que_pasa_si_falta': que_pasa, 'valor': datos.get('valor') or '',
                'detalle': datos.get('detalle') or '', 'accion': boton}

    @api.private
    @api.model
    def _pm_con_permiso(self, boton):
        """Le pone ``puede`` al botón: ¿este usuario tiene permiso para abrir ese sitio? (sin eso, la pantalla dice «lo
        abre un administrador» en vez de soltar un error de acceso). Un destino que ya no existe queda sin botón."""
        if not boton:
            return accion('', None)
        boton = dict(boton)
        permiso = boton.pop('permiso', 'write')
        if boton['tipo'] == 'accion':
            registro = self.env.ref(boton['destino'], raise_if_not_found=False)
            if not registro:
                return accion(boton['texto'], None, donde=boton['donde'])
            registro = registro.sudo()   # las acciones no se leen con el usuario: solo se mira a qué modelo apuntan
            modelo = getattr(registro, 'res_model', None) or getattr(registro, 'model_name', None)
            boton['puede'] = bool(self.env[modelo].has_access(permiso)) if modelo in self.env else True
        elif boton['tipo'] == 'registro':
            modelo = boton['destino'].partition(':')[0]
            boton['puede'] = bool(modelo in self.env and self.env[modelo].has_access(permiso))
        return boton

    # ------------------------------------------------------------------
    # Lo que se lee
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _pm_ajustes(self):
        return self.env['dcasa.za.ajustes'].obtener()

    @api.private
    @api.model
    def _pm_juan(self):
        return self.env['dcasa.juan.ajustes'].obtener()

    @api.private
    @api.model
    def _pm_cron_activo(self, xmlid):
        cron = self.env.ref(xmlid, raise_if_not_found=False)
        return bool(cron and cron.sudo().active)

    # ------------------------------------------------------------------
    # Los chequeos (uno por item; ``_pm_chequeo_<clave>``)
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _pm_chequeo_personas(self):
        personas = self.env['res.users']._za_personas()
        boton = accion(self.env._('Dar el rol a una persona'), ACCION_USUARIOS,
                       donde=self.env._('Usuarios › la persona › Zona de Ataque'))
        if not personas:
            return paquete(FALTA, self.env._('Ninguna persona todavía'), boton=boton)
        nombres = ', '.join(personas.sorted('name')[:NOMBRES_A_LA_VISTA].mapped('name'))
        mas = len(personas) - NOMBRES_A_LA_VISTA
        valor = nombres + (self.env._(' y %s más', mas) if mas > 0 else '')
        return paquete(LISTO, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_boton_rojo(self):
        ajustes = self._pm_ajustes()
        boton = accion(self.env._('Abrir la Zona para reanudarla'), ACCION_LA_ZONA,
                       donde=self.env._('Zona de Ataque › el aviso rojo de arriba'), permiso='read')
        if not ajustes.pausada:
            return paquete(LISTO, self.env._('La Zona está activa'))
        horario = self._pm_juan().horario()
        quien = ajustes.pausada_por.name or self.env._('alguien')
        cuando = H.texto_fecha_hora(ajustes.pausada_en, horario) if ajustes.pausada_en else ''
        valor = self.env._('Pausada por %s', quien) + (f' ({cuando})' if cuando else '')
        return paquete(CUIDADO, valor, self.env._('Nada de la Zona se envía hasta que Gerencia la reanude.'), boton)

    @api.private
    @api.model
    def _pm_chequeo_agentes(self):
        boton = accion(self.env._('Ver los agentes de IA'), ACCION_AGENTES, donde=self.env._('Brian › Agentes de IA'),
                       permiso='read')
        activos = len(self.env['brian.agente.ia'].sudo()._activos()) if 'brian.agente.ia' in self.env else 0
        pausados = self.env['brian.agentes'].pausados() if 'brian.agentes' in self.env else False
        if not activos:
            return paquete(OPCIONAL, self.env._('Ninguno activo'), boton=boton)
        valor = self.env._('%s activos', activos) if activos != 1 else self.env._('1 activo')
        if pausados:
            return paquete(CUIDADO, valor + self.env._(' · pausados'), self.env._(
                'Los agentes están pausados: solo pueden consultar. Gerencia los reanuda desde esa pantalla.'), boton)
        return paquete(LISTO, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_qr(self):
        juan = self._pm_juan()
        disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible(juan)
        if disponible:
            return paquete(LISTO, self.env._('Encendido y conectado'))
        if not juan.qr_seguimiento_activo:
            return paquete(FALTA, self.env._('Apagado'), por_que, accion(
                self.env._('Encenderlo en Ajustes de Juan'), ACCION_AJUSTES_DE_JUAN,
                donde=self.env._('Ajustes de Juan › WhatsApp de seguimiento encendido')))
        return paquete(FALTA, self.env._('Encendido, pero sin conexión'), por_que, accion(
            self.env._('Conectar el WhatsApp'), ACCION_CONEXIONES,
            donde=self.env._('Conexiones › escanear el código QR')))

    @api.private
    @api.model
    def _pm_chequeo_tope_dia(self):
        ajustes = self._pm_ajustes()
        boton = accion(self.env._('Poner o cambiar el tope'), ACCION_AJUSTES_DE_LA_ZONA,
                       donde=self.env._('Ajustes de la Zona › Escribir por el QR › Personas nuevas por día'))
        n = ajustes.primeros_por_dia
        confirmalo = self.env._(
            'Confírmalo: el puente de WhatsApp tiene su propio tope de personas nuevas por día (15 de fábrica) y solo '
            'se quita si, al desplegar el puente, LIMITE_FRIOS_DIA está en 0. Si no está así, el puente sigue frenando '
            'en 15 aunque aquí no pongas tope. Desde aquí no se puede saber.')
        if not n:
            return paquete(CUIDADO, self.env._('Sin tope'), confirmalo, boton)
        if n > PUENTE_FRIOS_POR_DIA_DE_FABRICA:
            return paquete(CUIDADO, self.env._('%s personas nuevas por día', n), confirmalo, boton)
        valor = self.env._('1 persona nueva por día') if n == 1 else self.env._('%s personas nuevas por día', n)
        return paquete(LISTO, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_tope_hora(self):
        n = self._pm_ajustes().rafaga_por_hora
        boton = accion(self.env._('Poner el tope por hora'), ACCION_AJUSTES_DE_LA_ZONA,
                       donde=self.env._('Ajustes de la Zona › Escribir por el QR › Clientes por hora'))
        if not n:
            return paquete(FALTA, self.env._('Vacío: ráfaga y lote apagados'), boton=boton)
        return paquete(LISTO, self.env._('%s clientes por hora', n) if n != 1 else self.env._('1 cliente por hora'),
                       boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_descuento(self):
        tope = self._pm_ajustes().descuento_maximo()
        boton = accion(self.env._('Poner el descuento máximo'), ACCION_AJUSTES_DE_LA_ZONA,
                       donde=self.env._('Ajustes de la Zona › Escribir por el QR › Descuento máximo de la Zona'))
        if tope is None:
            return paquete(OPCIONAL, self.env._('Ninguno autorizado'), boton=boton)
        return paquete(LISTO, self.env._('Hasta %s %%', f'{tope:g}'), boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_vuelta_juan(self):
        minutos = self._pm_ajustes().minutos_vuelta_juan
        boton = accion(self.env._('Cambiar los minutos'), ACCION_AJUSTES_DE_LA_ZONA,
                       donde=self.env._('Ajustes de la Zona › Juan en modo Zona › Minutos para que vuelva Juan'))
        if minutos:
            return paquete(LISTO, self.env._('%s minutos', minutos), boton=boton)
        pausa = self._pm_juan().pausa_por_defecto_minutos
        valor = (self.env._('Usa la pausa de Juan: %s minutos', pausa) if pausa
                 else self.env._('Usa la pausa de Juan: hasta que la devuelvan'))
        return paquete(OPCIONAL, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_worker(self):
        Cliente = self.env['dcasa.juan.cliente']
        respuesta = Cliente._pedir('GET', '/odoo/salud', timeout=TIMEOUT_RAPIDO)
        # La dirección y la clave del Worker no se editan en Odoo: están en el despliegue.
        ninguna = accion(self.env._('Se arregla en el despliegue de Juan'), None,
                         donde=self.env._('Cloudflare › el Worker de Juan (JUAN_URL y JUAN_WORKER_TOKEN)'))
        conexiones = accion(self.env._('Ver las conexiones de Juan'), ACCION_CONEXIONES, donde=self.env._('Conexiones'),
                            permiso='read')
        if respuesta['sin_configurar']:
            return paquete(FALTA, self.env._('Sin conectar'), self.env._(
                'Falta la dirección o la clave del Worker de Juan en el servidor.'), ninguna)
        if not respuesta['conectado']:
            return paquete(CUIDADO, self.env._('No responde ahora'), self.env._(
                'No pude hablar con el Worker de Juan. Puede ser algo del momento: pulsa «Comprobar de nuevo» en un '
                'ratito.'), conexiones)
        if respuesta['estado_http'] in (401, 403):
            return paquete(CUIDADO, self.env._('No aceptó la clave'), self.env._(
                'El Worker contestó que la clave no vale. Revisa que JUAN_WORKER_TOKEN sea el mismo en los dos lados.'),
                ninguna)
        cuerpo = respuesta['cuerpo']
        version = str(cuerpo.get('version') or '')[:7]
        valor = self.env._('Responde · versión %s', version) if version else self.env._('Responde')
        canales = cuerpo.get('canales')
        # El informe de salud todavía no dice «traigo el modo Zona»: la señal que hay es el canal del WhatsApp de
        # seguimiento (QR), que el Worker solo reporta en las versiones que ya traen ese puente. Si algún día trae una
        # marca propia (``modo_zona`` o ``capacidades``), se usa esa.
        trae_zona = cuerpo.get('modo_zona')
        if trae_zona is None and isinstance(cuerpo.get('capacidades'), list):
            trae_zona = 'zona' in cuerpo['capacidades']
        if trae_zona is None:
            trae_zona = isinstance(canales, dict) and 'whatsapp_qr' in canales
        if not trae_zona:
            return paquete(CUIDADO, valor, self.env._(
                'El Worker responde, pero parece una versión anterior al modo Zona. Despliega la última versión de '
                'Juan.'), ninguna)
        return paquete(LISTO, valor, self.env._(
            'Responde y trae el WhatsApp de seguimiento. Confirma que sea la última versión después de cada cambio de '
            'Juan.'), conexiones)

    @api.private
    @api.model
    def _pm_chequeo_banco(self):
        empresa = self.env.company.sudo()
        cuentas = empresa.partner_id.bank_ids.filtered(lambda c: c.active and c.acc_number)
        boton = accion(self.env._('Agregar la cuenta de la empresa'), f'res.partner:{empresa.partner_id.id}',
                       tipo='registro', donde=self.env._('Ficha de la empresa › Contabilidad › Cuentas bancarias'))
        if not cuentas:
            return paquete(FALTA, self.env._('Ninguna cuenta'), boton=boton)
        cuenta = cuentas[0]
        numero = ''.join(c for c in cuenta.acc_number if c.isalnum())
        valor = self.env._('Cuenta terminada en %s', numero[-ULTIMOS_DIGITOS:])
        if cuenta.bank_id:
            valor = f'{cuenta.bank_id.name} · {valor}'
        return paquete(LISTO, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_pagos(self):
        Caso = self.env['dcasa.za.caso']
        tilopay = bool(Caso._za_proveedor_en_linea('tilopay'))
        yappy = bool(Caso._za_proveedor_en_linea('yappy'))
        cuentas = self.env.company.sudo().partner_id.bank_ids.filtered(lambda c: c.active and c.acc_number)
        ofrecidas = [self.env._('Sitio web')]
        if tilopay:
            ofrecidas.append(self.env._('Tarjeta'))
        if yappy:
            ofrecidas.append('Yappy')
        if cuentas:
            ofrecidas.append(self.env._('Transferencia'))
        ofrecidas.append(self.env._('Abonos'))
        boton = accion(self.env._('Ver los proveedores de pago'), ACCION_PROVEEDORES_DE_PAGO,
                       donde=self.env._('Facturación › Configuración › Proveedores de pago'))
        valor = ', '.join(ofrecidas)
        if tilopay or yappy:
            return paquete(LISTO, valor, boton=boton)
        return paquete(OPCIONAL, valor, self.env._(
            'Ni la tarjeta (Tilopay) ni Yappy están encendidas en la tienda todavía.'), boton)

    @api.private
    @api.model
    def _pm_chequeo_sofia(self):
        juan = self._pm_juan()
        boton = accion(self.env._('Revisar en Ajustes de Juan'), ACCION_AJUSTES_DE_JUAN,
                       donde=self.env._('Ajustes de Juan › Sofía revisa el CRM cada mañana'))
        if not juan.sofia_manana:
            return paquete(FALTA, self.env._('Apagada'), self.env._(
                'Sofía no revisa el CRM cada mañana: solo pasa clientes a la Zona cuando alguien toca «Revisar '
                'ahora».'), boton)
        if not self._pm_cron_activo('dcasa_sofia.ir_cron_sofia_manana'):
            return paquete(FALTA, self.env._('El reloj de la revisión está apagado'), self.env._(
                'La revisión de la mañana está encendida, pero la tarea automática de Odoo que la corre está '
                'desactivada (Ajustes › Técnico › Acciones planificadas).'), boton)
        ultima = self.env['dcasa.sofia.corrida'].sudo().search([('origen', '=', 'manana')], order='dia desc', limit=1)
        valor = self.env._('Revisa cada mañana')
        if ultima:
            valor += self.env._(' · última: %s', fields.Date.to_string(ultima.dia))
        return paquete(LISTO, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_senales(self):
        ajustes = self._pm_ajustes()
        propias = [linea for linea in (ajustes.senales_extra or '').splitlines() if linea.strip()]
        de_siempre = len(R.cargar_za()['senales_de_intencion'])
        boton = accion(self.env._('Sumar más señales'), ACCION_AJUSTES_DE_LA_ZONA,
                       donde=self.env._('Ajustes de la Zona › Más señales de intención de compra'))
        valor = self.env._('%(de_siempre)s de siempre', de_siempre=de_siempre)
        if propias:
            return paquete(LISTO, valor + self.env._(' + %s tuyas', len(propias)), boton=boton)
        return paquete(OPCIONAL, valor, boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_comision(self):
        reglas = self.env['dcasa.za.comision.reglas']._reglas_de()
        boton = accion(self.env._('Poner las cifras de la comisión'), ACCION_COMISION,
                       donde=self.env._('Zona de Ataque › Configuración › Cifras de la comisión'))
        if reglas['hay_cifras']:
            desde = reglas['vigente_desde']
            desde = H.texto_fecha_hora(desde, self._pm_juan().horario()) if desde else ''
            valor = self.env._('Versión %s', reglas['numero']) + (self.env._(', rige desde %s', desde) if desde else '')
            return paquete(LISTO, valor, boton=boton)
        sin_calcular = self.env['dcasa.za.atribucion'].sudo().search_count([
            ('estado', '=', 'activa'), ('comision_estado', '=', 'sin-reglas')])
        if sin_calcular:
            return paquete(CUIDADO, self.env._('Sin cifras'), self.env._(
                'Ya hay %s venta(s) de la Zona sin comisión calculada porque no hay cifras. Cuando las pongas valen '
                'hacia adelante: lo ya vendido no se recalcula solo.', sin_calcular), boton)
        return paquete(OPCIONAL, self.env._('Sin cifras todavía'), boton=boton)

    @api.private
    @api.model
    def _pm_chequeo_telegram(self):
        Enlace = self.env['brian.telegram.enlace'].sudo()
        boton = accion(self.env._('Vincular un Telegram'), ACCION_TELEGRAM, donde=self.env._('Brian › Telegram'),
                       permiso='read')
        if not Enlace._token():
            return paquete(FALTA, self.env._('El bot de Telegram no está conectado'), self.env._(
                'Falta la clave del bot de Telegram en el servidor. Se pone en el despliegue, no en esta pantalla.'),
                accion(self.env._('Se arregla en el despliegue'), None,
                       donde=self.env._('Servidor › TELEGRAM_BOT_TOKEN')))
        gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
        enlaces = Enlace.search_count([('activo', '=', True), ('user_id', 'in', gerencia.ids)])
        if not enlaces:
            return paquete(FALTA, self.env._('Nadie de Gerencia lo tiene vinculado'), boton=boton)
        valor = (self.env._('%s persona de Gerencia con Telegram', enlaces) if enlaces == 1
                 else self.env._('%s personas de Gerencia con Telegram', enlaces))
        if not self._pm_cron_activo('dcasa_zona_ataque.ir_cron_za_resumen_nocturno'):
            return paquete(CUIDADO, valor, self.env._(
                'El resumen de las 8 p. m. está apagado (tarea automática desactivada). Los avisos de cada venta sí '
                'llegan.'), boton)
        return paquete(LISTO, valor, boton=boton)
