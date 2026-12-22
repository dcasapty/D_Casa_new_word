"""Cerrar ventas desde la Zona: mandar la cotización, el pago, las fotos y la factura por el QR; el comprobante a Caja
y «devolver la venta» al panel de ventas. Lo de cotizar está en ``cotizacion_api.py``.

CONTRATO PARA QUIEN HAGA LA PANTALLA O LAS HERRAMIENTAS
-------------------------------------------------------
Todos estos métodos exigen el rol EN EL SERVIDOR (la persona de la Zona, un agente o Gerencia; el comprobante a Caja,
solo la persona o Gerencia), trabajan con casos ABIERTOS de la cola, respetan el botón rojo, el candado de turno y
TODOS los frenos del QR, pasan lo que lee el cliente por la guardia de salida de Juan (si no se puede revisar, NO
sale) y dejan cada cosa en el libro de la Zona. Devuelven lo mismo que ``za_enviar`` (``{enviado, programado,
programado_para, mensaje, conversacion_id, ya_estaba, caso}``) más lo propio de cada uno. Un envío repetido (doble
clic, reintento del MCP) no sale dos veces. Los errores son ``UserError`` o ``AccessError`` en español.

* ``za_enviar_cotizacion(caso_id, orden_id=None, texto=None)`` — el PDF de la cotización (la del caso, o la
  ``orden_id`` del cliente) por el QR. Sin ``texto``, un saludo corto. Marca la venta como de la Zona.
* ``za_enviar_foto_catalogo(caso_id, producto_id, fotos=None, texto=None)`` — fotos de un producto publicado, con su
  pie (nombre, precio «+ ITBMS», medidas y enlace).
* ``za_enviar_pago(caso_id, orden_id, como)`` — cómo pagar, con lo que YA existe: ``web`` (el enlace del pedido en el
  sitio), ``tarjeta`` (Tilopay) o ``yappy`` (Yappy directo), solo si esa forma está habilitada para el público, y
  ``abono`` (la regla del primer abono que ya rige). No inventa montos: si una forma no está habilitada en esta
  instalación, el error lo dice. D'CASA ya no recibe transferencias (decisión del 2026-12-09): ``transferencia`` se
  rechaza con ese motivo y nunca salen datos bancarios.
* ``za_enlace_de_pago(caso_id, orden_id, entrega=None, enviar=False)`` (en ``enlace_pago.py``) — el enlace para que
  el cliente pague el TOTAL en línea sin iniciar sesión, solo con sus datos completos (nombre y apellidos, cédula,
  correo, dirección exacta y celular); si falta algo, la lista de lo que falta y no sale nada. No depende del envío:
  solo pregunta si es envío o retiro (``entrega``). ``enviar=True`` lo manda de una vez. ``web``, ``tarjeta`` y
  ``yappy`` mandan ese mismo enlace; ``abono`` es otra cosa (un texto, nunca por descarte).
* ``za_enviar_factura(caso_id, factura_id)`` — la factura publicada del cliente en PDF por el QR (la misma puerta que
  ya usan las vendedoras).
* ``za_enviar_comprobante_a_caja(caso_id, mensaje_id, orden_id, forma=None)`` — el comprobante que mandó el cliente a
  Caja (solo la persona o Gerencia). Marca el pedido como «pago de la Zona».
* ``za_proponer_comprobante(comprobante_id, cuadra, nota=None)`` — la propuesta del agente (no valida nada).
* ``za_comprobantes(estado='pendiente', limite=50, caso_id=None)`` — la lista, SIN imagen (``caso_id``: solo los de ese
  cliente). Solo Caja valida o rechaza (la bandeja
  del menú).
* ``za_cerrar_venta(caso_id, orden_id)`` — devuelve a mano la venta al panel de ventas cuando ya tiene un pago
  confirmado que no pasó por el flujo de la Zona.

Los métodos ``_za_*`` los usan las herramientas del MCP con su acción de Brian (``brian_accion``): quien llama ya
comprobó el rol y el método vuelve a mirar todo lo demás.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import adjuntos as A
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import ritmo_qr as RQ
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import MAX_RESPUESTA
from odoo.addons.dcasa_conversaciones.models.conversacion_panel_catalogo import nombre_de_foto, pie_de_foto
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.addons.dcasa_invoice.models.account_move import ANTICIPO_MINIMO
from odoo.exceptions import UserError

from .caso_api import _entero, _iso
from .comprobante import ESTADOS as ESTADOS_DE_COMPROBANTE
from .comprobante import FORMAS as FORMAS_DE_COMPROBANTE
from .comprobante import MAX_NOTA
from .conversacion import CLAVE_AVISOS_GUARDIA, CLAVE_PERMISO, MOTIVO_ZONA, PERMISO_DE_LA_ZONA, AvisosDeLaGuardia
from .evento import CLAVE_ACCION_DE_BRIAN

_logger = logging.getLogger(__name__)

FORMAS_DE_PAGO = ('web', 'tarjeta', 'yappy', 'abono')
# D'CASA ya no recibe transferencias (decisión del 2026-12-09, «quitarla de todo»): quien la pida recibe este motivo, no
# la lista de formas. El comprobante sí conserva «Transferencia» (``comprobante.FORMAS``): un cliente pudo haber pagado
# así antes del cambio y Caja tiene que reconocerlo.
FORMA_RETIRADA = 'transferencia'
ESTADOS_PARA_COBRAR = ('draft', 'sent', 'sale')
# Dos pulsaciones de «Mandar la factura» en este rato mandan un solo PDF.
MINUTOS_FACTURA_REPETIDA = 10
MAX_COMPROBANTES = 100
MAX_FACTURA_TEXTO = 1000
AVISO_COMPROBANTE = ("Cuando pagues, mándame aquí el comprobante y yo se lo paso a Caja para confirmarlo.")


class ZaCasoCierre(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Mandar algo por el QR (lo común de la cotización, las fotos, el pago y la factura)
    # ------------------------------------------------------------------

    def _za_saludo(self, usuario=None):
        """«¡Hola Marta! Soy Hillary de D'CASA.» (el primer mensaje por el QR): con el nombre de quien atiende el caso
        (el usuario de la Zona; ver ``_za_firma_de``); sin nadie que firme, «Te escribimos de D'CASA»."""
        self.ensure_one()
        nombre = (self.partner_id.sudo().name or '').strip().split(' ')[0].title()
        hola = self.env._('¡Hola %s!', nombre) if nombre else self.env._('¡Hola!')
        firma, de_alguien = self._za_firma_de(para=usuario)
        if de_alguien:
            return f"{hola} {self.env._('Soy %s de D\'CASA.', firma)}"
        return f"{hola} {self.env._('Te escribimos de D\'CASA.')}"

    @api.private
    @api.model
    def _za_exigir_que_siga(self, texto, esencial):
        """La guardia de salida le puede quitar cosas al texto: si le quitó lo que el mensaje no vale sin (el enlace, la
        cuenta), no se manda a medias."""
        faltan = [pieza for pieza in esencial if pieza and pieza not in texto]
        if faltan:
            raise UserError(self.env._(
                'La guardia de salida le quitó al mensaje algo que no puede salir sin eso (el enlace o los datos de '
                'pago): no se envió nada. Mándalo tú, escrito a tu manera.'))

    @api.private
    @api.model
    def _za_mandar(self, caso_id, texto, usuario, preparar=None, brian_accion=None, esencial=(), motivo=MOTIVO_ZONA,
                   material=True):
        """Manda ``texto`` (y los adjuntos que arme ``preparar(caso, chat)``) por el QR (o por el WhatsApp oficial si
        el cliente contestó por ahí y la ventana de 24 horas está abierta), con todos los frenos: botón
        rojo, candado de turno, «No contactar», «volvió por el oficial», guardia de salida (si falla, no sale), un
        solo intento. ``texto`` puede ser una función ``(caso, sigue) -> texto``
        (el saludo del primer mensaje depende de eso). Corre con ``sudo``; quien llama ya comprobó el rol.
        ``material``: la cotización, el pago o la factura que pidió el cliente (cuenta para el ritmo del QR, pero en un
        chat vivo no espera; ver ``dcasa_conversaciones/models/ritmo_qr.py``). Las fotos del catálogo, no."""
        caso = self._za_caso_para(caso_id, bloquear=True)
        # Lo que la guardia avise o quite se le dice a quien envió (``aviso_guardia``).
        avisos_guardia = AvisosDeLaGuardia()
        caso = self._za_como(caso, usuario, brian_accion).with_context(**{CLAVE_AVISOS_GUARDIA: avisos_guardia})
        env = caso.env
        Conversacion = env['dcasa.conversacion']
        if env['dcasa.za.ajustes'].obtener().pausada:
            raise UserError(env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia la '
                                  'reanude.'))
        caso._za_exigir_turno(usuario)
        # Contestó por el WhatsApp oficial y la ventana de 24 horas está abierta: el material sale por ahí, con el
        # permiso de la Zona (2026-12-17); el chat sigue congelado para ventas.
        oficial = caso._za_oficial_para_escribir()
        chat = oficial.with_env(env).with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA}) if oficial \
            else caso.conversacion_id
        # Sigue la conversación si el cliente ya escribió por el QR o la Zona ya le escribió primero (una factura sola
        # no cuenta: el primer mensaje de la Zona pasa por todos los frenos).
        sigue = bool(oficial) or (bool(chat) and bool(chat.ultimo_mensaje_cliente or caso.contactado_en))
        # Un texto que depende de si es el primer mensaje (el saludo) se compara en sus dos formas para saber si ya
        # salió.
        formas = [texto(caso, True), texto(caso, False)] if callable(texto) else [texto]
        texto = texto(caso, sigue) if callable(texto) else texto
        if not isinstance(texto, str) or not texto.strip():
            raise UserError(env._('Escribe el mensaje antes de enviarlo.'))
        texto = texto.strip()
        if len(texto) > MAX_RESPUESTA:
            raise UserError(env._('El mensaje es muy largo (máximo %s letras).', MAX_RESPUESTA))
        if sigue:
            repetido = next((r for r in (self._za_ya_salio(chat, forma.strip(), usuario) for forma in formas
                                         if isinstance(forma, str) and forma.strip()) if r), None)
            if repetido:
                return {'enviado': repetido.estado_envio == 'enviado',
                        'programado': repetido.estado_envio == 'programado',
                        'programado_para': _iso(repetido.programado_para), 'mensaje': repetido._como_dict(),
                        'conversacion_id': chat.id, 'ya_estaba': True,
                        'caso': caso._za_fila(self._za_contacto_de(caso), usuario)}
            if caso.partner_id.sudo().dcasa_no_contactar:
                raise UserError(env._('%s pidió que no le escribamos.', caso.partner_id.display_name))
            if not oficial and caso._volvio_por_el_oficial() and not chat.ultimo_mensaje_cliente:
                raise UserError(env._('El cliente volvió a escribir por el WhatsApp oficial: contéstale por ahí desde '
                                      'la Zona mientras la ventana de 24 horas esté abierta.'))
        # (por el oficial no hace falta el QR, y «volvió por el oficial» solo frena lo que saldría por el QR)
        texto = Conversacion._za_revisar_texto(caso, texto, canal=oficial.canal or Q.CANAL_QR, usuario=usuario,
                                               con_qr=not oficial, volvio=not oficial)
        self._za_exigir_que_siga(texto, esencial)
        adjuntos = preparar(caso, chat) if preparar else env['ir.attachment']
        if material and not oficial:   # el ritmo es del QR
            chat = chat.with_context(**RQ.con_material())
            Conversacion = Conversacion.with_context(**RQ.con_material())
        if sigue:
            mensaje = chat._crear_mensaje_de_odoo(texto, adjuntos or None, usuario=usuario)
            mensaje._enviar()
            if not mensaje.exists():   # el Worker ya había registrado su eco y se fusionaron
                mensaje = env['dcasa.mensaje'].search([
                    ('conversacion_id', '=', chat.id), ('usuario_id', '=', usuario.id), ('origen', '=', 'odoo'),
                    ('tipo', '=', 'mensaje')], order='id desc', limit=1)
            resultado = {'mensaje': mensaje._como_dict(), 'enviado': mensaje.estado_envio == 'enviado',
                         'programado': False, 'programado_para': None, 'conversacion_id': chat.id}
        else:
            enviado = Conversacion._dcasa_iniciar_en_qr(caso.partner_id, texto, motivo,
                                                         origen=caso.conversacion_oficial_id or None,
                                                         adjuntos=adjuntos or None)
            resultado = {'mensaje': enviado.get('mensaje'), 'enviado': bool(enviado.get('enviado')),
                         'programado': bool(enviado.get('programado')),
                         'programado_para': enviado.get('programado_para'),
                         'conversacion_id': enviado.get('conversacion_id')}
        caso.invalidate_recordset()
        resultado.update({'ya_estaba': False, 'caso': caso._za_fila(self._za_contacto_de(caso), usuario),
                          'aviso_guardia': avisos_guardia[0] if avisos_guardia else None})
        return resultado

    @api.private
    @api.model
    def _za_exigir_que_no_sea_ajena(self, caso, orden):
        """Revisión de dinero M6: la Zona no se queda con una venta que YA estaba pagada antes de tocarla (de otra
        vendedora, de la tienda o de antes de la Zona): ni la manda a cobrar ni le manda un comprobante a Caja. Una
        cotización abierta del cliente sí se puede revivir (sin cambiarle la vendedora)."""
        orden = orden.sudo()
        if orden.dcasa_za_caso_id == caso:
            return
        if self._za_pago_confirmado(orden):
            raise UserError(self.env._(
                'La venta %s ya estaba pagada y es de otra vendedora (o de antes de la Zona): la Zona no la toma. '
                'Para una compra nueva, arma una cotización nueva.', orden.name))

    @api.private
    @api.model
    def _za_marcar_venta(self, caso, orden):
        """La venta que la Zona manda, cobra o cierra queda atribuida a su caso («pago de la Zona»), y a su oportunidad
        si todavía no la tenía. Una venta de otro caso no se toca."""
        orden = orden.sudo()
        if orden.dcasa_za_caso_id and orden.dcasa_za_caso_id != caso:
            raise UserError(self.env._('Esa venta es de otro caso de la Zona.'))
        # Revisión de dinero A1: solo ventas del cliente del caso (su ficha o su empresa) o de su oportunidad.
        de_la_oportunidad = bool(caso.sudo().lead_id) and orden.opportunity_id == caso.sudo().lead_id
        if not caso._za_es_del_cliente(orden) and not de_la_oportunidad:
            raise UserError(self.env._('La venta %(orden)s no es de %(cliente)s.', orden=orden.name,
                                       cliente=caso.sudo().partner_id.display_name))
        valores = {}
        if not orden.dcasa_za_caso_id:
            valores['dcasa_za_caso_id'] = caso.id
        if caso.lead_id and not orden.opportunity_id:
            valores['opportunity_id'] = caso.lead_id.id
        if valores:
            orden.write(valores)

    # ------------------------------------------------------------------
    # La cotización por el QR
    # ------------------------------------------------------------------

    @api.model
    def za_enviar_cotizacion(self, caso_id, orden_id=None, texto=None):
        """Manda la cotización en PDF por el QR, con todos los frenos (ver el contrato arriba)."""
        usuario = self._za_quien(escribe=True)
        return self._za_escrito_a_mano(texto)._za_enviar_cotizacion(caso_id, orden_id, texto, usuario)

    @api.private
    @api.model
    def _za_enviar_cotizacion(self, caso_id, orden_id, texto, usuario, brian_accion=None):
        if texto is not None and not isinstance(texto, str):
            raise UserError(self.env._('El texto tiene que ser texto.'))
        caso = self._za_caso_para(caso_id)
        if orden_id is None:
            orden = caso.sudo()._cotizaciones_abiertas().get(caso.id)
            if not orden:
                raise UserError(self.env._('Este cliente no tiene una cotización abierta: arma una con productos del '
                                           'catálogo.'))
        else:
            orden = self._za_orden_del_caso(caso, orden_id, estados=('draft', 'sent'))
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(self.env._('La cotización %s no tiene nada que cobrar: agrégale productos.', orden.name))
        herramientas = self.env['brian.herramientas']

        def armar_texto(caso_, sigue):
            # El texto que escribió quien manda (el selector de cotizaciones lo deja cambiar) también lleva el saludo
            # con la firma si es el primer mensaje por el QR: el cliente tiene que saber quién le escribe.
            cuerpo = texto.strip() if texto and texto.strip() else self._za_texto_de_la_cotizacion(orden)
            return cuerpo if sigue else f'{caso_._za_saludo(usuario)} {cuerpo}'

        def preparar(caso_, _chat):
            pdf = herramientas._j_pdf_de_cotizacion(orden)
            if not pdf:
                raise UserError(self.env._('No pude armar el PDF de la cotización. Ábrela en Odoo y mándala a mano.'))
            return caso_.env['ir.attachment'].create({
                'name': A.nombre_seguro(f'Cotizacion-{orden.name}.pdf'), 'raw': pdf, 'mimetype': 'application/pdf',
                'public': False})

        self._za_marcar_venta(caso, orden)
        resultado = self._za_mandar(caso_id, armar_texto, usuario, preparar, brian_accion)
        if resultado['ya_estaba']:
            return {**resultado, 'orden': self._za_orden_como_dict(orden, lineas=True)}
        caso = self._za_como(self._za_caso_para(caso_id), usuario, brian_accion)
        orden = orden.with_env(caso.env)
        if orden.state == 'draft':
            orden.action_quotation_sent()
        self.env['dcasa.envio.reglas']._ya_se_mando(orden)
        orden.message_post(body=self.env._('Enviada en PDF por la Zona (%(quien)s) por el WhatsApp de seguimiento.',
                                           quien=usuario.name), subtype_xmlid='mail.mt_note')
        if orden.opportunity_id:
            orden.opportunity_id._dcasa_al_cotizar(orden)
        canal = caso.env['dcasa.conversacion']._za_canal_de(usuario)
        caso._subir_a('cotizado', canal, usuario)
        caso.env['dcasa.za.evento']._anotar(
            caso, 'nota', canal, self.env._('Mandó la cotización %s por el QR.', orden.name), usuario,
            datos={'orden_id': orden.id})
        return {**resultado, 'orden': self._za_orden_como_dict(orden, lineas=True)}

    # ------------------------------------------------------------------
    # Fotos del catálogo por el QR
    # ------------------------------------------------------------------

    @api.model
    def za_enviar_foto_catalogo(self, caso_id, producto_id, fotos=None, texto=None):
        """Manda las fotos de un producto publicado, con su pie (nombre, precio + ITBMS, medidas y enlace)."""
        usuario = self._za_quien(escribe=True)
        return self._za_escrito_a_mano(texto)._za_enviar_foto_catalogo(caso_id, producto_id, fotos, texto, usuario)

    @api.private
    @api.model
    def _za_enviar_foto_catalogo(self, caso_id, producto_id, fotos, texto, usuario, brian_accion=None):
        if texto is not None and not isinstance(texto, str):
            raise UserError(self.env._('El texto del pie tiene que ser texto.'))
        fotos = ['principal'] if not fotos else fotos
        if not isinstance(fotos, (list, tuple)) or not all(isinstance(f, str) for f in fotos) \
                or not 0 < len(set(fotos)) <= A.MAX_ADJUNTOS:
            raise UserError(self.env._('Elige de 1 a %s fotos.', A.MAX_ADJUNTOS))
        self._za_caso_para(caso_id)
        Conversacion = self.env['dcasa.conversacion']
        plantilla = Conversacion._plantilla_publicada(producto_id)
        ficha = Conversacion._ficha_de_catalogo(plantilla, self.env['brian.herramientas']._j_base_url())
        pie = texto if texto and texto.strip() else pie_de_foto(
            plantilla._dcasa_nombre_cliente(), ficha['precio_texto'], ficha['medidas'], ficha['url'])

        def preparar(caso_, _chat):
            adjuntos = caso_.env['ir.attachment']
            for numero, ref in enumerate(dict.fromkeys(fotos), start=1):
                adjuntos |= caso_.env['ir.attachment'].create({
                    'name': nombre_de_foto(plantilla.name, numero), 'mimetype': 'image/jpeg', 'public': False,
                    'raw': caso_.env['dcasa.conversacion']._bytes_de_la_foto(plantilla, ref)})
            return adjuntos

        resultado = self._za_mandar(caso_id, pie, usuario, preparar, brian_accion, material=False)
        if not resultado['ya_estaba']:
            caso = self._za_como(self._za_caso_para(caso_id), usuario, brian_accion)
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Mandó la foto de «%s» por el QR.', plantilla.name), usuario,
                datos={'plantilla_id': plantilla.id})
        return resultado

    # ------------------------------------------------------------------
    # Cómo pagar
    # ------------------------------------------------------------------

    @api.model
    def _za_proveedor_en_linea(self, codigo):
        """El proveedor de pago en línea (``tilopay`` o ``yappy``) que hoy se le ofrece al PÚBLICO, o uno vacío: está
        encendido, sus claves están cargadas, coincide con el entorno y no es solo para el equipo. Si el módulo del
        proveedor no está instalado, tampoco hay."""
        Proveedor = self.env['payment.provider'].sudo()
        if codigo not in dict(Proveedor._fields['code'].selection):
            return Proveedor.browse()
        for proveedor in Proveedor.search([('code', '=', codigo), ('state', 'in', ('enabled', 'test'))]):
            ofrecible = getattr(proveedor, f'_dcasa_{codigo}_ofrecible', None)
            solo_equipo = getattr(proveedor, f'_dcasa_{codigo}_solo_para_el_equipo', None)
            if ofrecible and ofrecible() and not (solo_equipo and solo_equipo()):
                return proveedor
        return Proveedor.browse()

    @api.model
    def _za_texto_de_pago(self, orden, como):
        """``(texto, esencial)`` de la forma de pago ``como``: solo con lo que ya existe en el sistema y sin inventar
        nada. Si esa forma no está habilitada, un error claro."""
        orden = orden.sudo()
        numero = orden.name
        # El sitio, la tarjeta y Yappy usan el MISMO enlace de pago (enlace_pago.py): solo con los datos completos del
        # cliente, y el cliente paga el total sin iniciar sesión ni firmar.
        if como == 'web':
            enlace = self._za_enlace_listo(orden)
            return self.env._('Puedes ver tu pedido %(numero)s y pagarlo directo en nuestro sitio, sin crear cuenta: '
                              '%(enlace)s', numero=numero, enlace=enlace), [enlace]
        if como == 'tarjeta':
            if not self._za_proveedor_en_linea('tilopay'):
                raise UserError(self.env._(
                    'El pago con tarjeta por enlace (Tilopay) no está habilitado todavía en esta instalación. No se '
                    'mandó nada: usa «Enlace de pago» (cobra el total con lo que esté encendido) o pídele a Gerencia '
                    'que lo encienda.'))
            enlace = self._za_enlace_listo(orden)
            return self.env._('Para pagar con tarjeta entra aquí, es seguro: %(enlace)s', enlace=enlace), [enlace]
        if como == 'yappy':
            if not self._za_proveedor_en_linea('yappy'):
                raise UserError(self.env._(
                    'El pago con Yappy por enlace no está habilitado todavía en esta instalación (el número de Yappy '
                    'de la tienda no está guardado en el sistema). No se mandó nada: usa «Enlace de pago» (cobra el '
                    'total con lo que esté encendido) o pídele a Gerencia que lo encienda.'))
            enlace = self._za_enlace_listo(orden)
            return self.env._('Para pagar con Yappy entra aquí: %(enlace)s', enlace=enlace), [enlace]
        if como != 'abono':   # nada cae en el abono por descarte (p. ej. la transferencia, que ya no se ofrece)
            raise UserError(self.env._('«como» es una de estas formas de pago: %s.', ', '.join(FORMAS_DE_PAGO)))
        # abono: la regla del primer abono que ya rige (la mitad del total, ver dcasa_invoice). Es un TEXTO, sin
        # enlace, y solo sale si la persona lo pidió con «abono»: ninguna otra forma cae aquí cuando le falta algo.
        minimo = orden.currency_id.round(orden.amount_total * ANTICIPO_MINIMO)
        return self.env._(
            'Si prefieres, puedes pagar tu pedido %(numero)s en abonos: el primer abono es de al menos la mitad del '
            'total ($%(minimo)s) y lo que falta lo vas completando. %(aviso)s',
            numero=numero, minimo=f'{minimo:,.2f}', aviso=AVISO_COMPROBANTE), [f'${minimo:,.2f}']

    @api.model
    def za_enviar_pago(self, caso_id, orden_id, como, confirmado=False):
        """Le dice al cliente cómo pagar (``como``: web · tarjeta · yappy · abono), por el QR. Si va a una zona sin
        tarifa no sale nada: ``confirmar`` trae el aviso y se vuelve a llamar con ``confirmado=True``."""
        usuario = self._za_quien(escribe=True)
        if como in FORMAS_DE_PAGO:
            orden = self._za_orden_del_caso(self._za_caso_para(caso_id), orden_id, estados=ESTADOS_PARA_COBRAR)
            if confirmado is True:
                self.env['dcasa.envio.reglas']._confirmar_aparte(orden, usuario)
            sin_tarifa = '' if confirmado is True else self.env['dcasa.enlace.pago']._aviso_sin_tarifa(orden)
            if sin_tarifa:
                return {'enviado': False, 'ya_estaba': False, 'confirmar': sin_tarifa}
        return self._za_enviar_pago(caso_id, orden_id, como, usuario)

    @api.private
    @api.model
    def _za_enviar_pago(self, caso_id, orden_id, como, usuario, brian_accion=None):
        if como == FORMA_RETIRADA:
            raise UserError(self.env._(
                "D'CASA ya no recibe transferencias: usa el sitio web, tarjeta, Yappy o abonos."))
        if como not in FORMAS_DE_PAGO:
            raise UserError(self.env._('«como» es una de estas formas de pago: %s.', ', '.join(FORMAS_DE_PAGO)))
        caso = self._za_caso_para(caso_id)
        orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_PARA_COBRAR)
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(self.env._('La venta %s no tiene nada que cobrar.', orden.name))
        self._za_exigir_que_no_sea_ajena(caso, orden)
        if orden._dcasa_uno_express_por_confirmar():
            raise UserError(self.env._('%s va por Uno Express y todavía no tiene precio: pónselo en «🚚 ¿Cómo se '
                                       'entrega?» antes de decirle al cliente cómo pagar.', orden.name))
        if orden._dcasa_aparte_por_confirmar():
            raise UserError(self.env._('%s Una persona tiene que confirmarlo antes: no se mandó nada.',
                                       self.env['dcasa.enlace.pago']._aviso_sin_tarifa(orden)))
        cuerpo, esencial = self._za_texto_de_pago(orden, como)

        def armar_texto(caso_, sigue):
            return cuerpo if sigue else f'{caso_._za_saludo(usuario)} {cuerpo}'

        self._za_marcar_venta(caso, orden)
        resultado = self._za_mandar(caso_id, armar_texto, usuario, None, brian_accion, esencial)
        if como != 'abono':
            self.env['dcasa.envio.reglas']._tiene_el_enlace(orden)
        if not resultado['ya_estaba']:
            caso = self._za_como(self._za_caso_para(caso_id), usuario, brian_accion)
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Le mandó cómo pagar %(orden)s (%(como)s) por el QR.', orden=orden.name, como=como), usuario,
                datos={'orden_id': orden.id, 'como': como})
        # ``tipo`` dice qué salió de verdad, para que la pantalla no llame «enlace» a la regla de los abonos.
        es_abono = como == 'abono'
        return {**resultado, 'orden': self._za_orden_como_dict(orden), 'como': como,
                'tipo': 'abono' if es_abono else 'enlace_total', 'enlace': None if es_abono else esencial[0],
                'total': round(orden.amount_total, 2)}

    # ------------------------------------------------------------------
    # La factura por el QR
    # ------------------------------------------------------------------

    @api.model
    def za_enviar_factura(self, caso_id, factura_id, texto=None):
        """Manda la factura publicada del cliente en PDF por el QR (la misma puerta de siempre)."""
        usuario = self._za_quien(escribe=True)
        return self._za_escrito_a_mano(texto)._za_enviar_factura(caso_id, factura_id, texto, usuario)

    @api.private
    @api.model
    def _za_enviar_factura(self, caso_id, factura_id, texto, usuario, brian_accion=None):
        factura_id = _entero(factura_id, 'factura_id', minimo=1)
        if texto is not None and (not isinstance(texto, str) or len(texto) > MAX_FACTURA_TEXTO):
            raise UserError(self.env._('El texto tiene que ser texto (máximo %s letras).', MAX_FACTURA_TEXTO))
        caso = self._za_caso_para(caso_id)
        factura = self.env['account.move'].sudo().browse(factura_id).exists()
        if not factura or factura.move_type != 'out_invoice':
            raise UserError(self.env._('Esa factura ya no existe.'))
        if factura.commercial_partner_id != caso.partner_id.commercial_partner_id:
            raise UserError(self.env._('Esa factura no es de %s.', caso.partner_id.display_name))
        if factura.state != 'posted':
            raise UserError(self.env._('Solo se manda una factura ya publicada.'))
        repetida = self._za_factura_que_ya_salio(caso, factura, usuario)
        if repetida:
            caso_ = self._za_como(caso, usuario, brian_accion)
            return {'mensaje': repetida._como_dict(), 'enviado': repetida.estado_envio == 'enviado',
                    'programado': repetida.estado_envio == 'programado',
                    'programado_para': _iso(repetida.programado_para), 'conversacion_id': repetida.conversacion_id.id,
                    'ya_estaba': True, 'caso': caso_._za_fila(self._za_contacto_de(caso_), usuario),
                    'factura': {'id': factura.id, 'numero': factura.name}}
        sugerido = self.env['dcasa.whatsapp.envio']._texto_sugerido(caso.partner_id, factura)

        def preparar(caso_, _chat):
            pdf, nombre = factura.sudo()._dcasa_pdf_factura()
            return caso_.env['ir.attachment'].create({'name': nombre, 'raw': pdf, 'mimetype': 'application/pdf',
                                                      'public': False})

        resultado = self._za_mandar(caso_id, texto if texto and texto.strip() else sugerido, usuario, preparar,
                                    brian_accion, motivo='factura')
        if not resultado['ya_estaba']:
            caso = self._za_como(self._za_caso_para(caso_id), usuario, brian_accion)
            factura.with_env(caso.env).message_post(
                body=self.env._('Enviada por el WhatsApp de seguimiento (QR) por %s, desde la Zona de Ataque.',
                                usuario.name), subtype_xmlid='mail.mt_note')
        return {**resultado, 'factura': {'id': factura.id, 'numero': factura.name}}

    @api.private
    @api.model
    def _za_factura_que_ya_salio(self, caso, factura, usuario):
        """El PDF de esta factura que la misma persona mandó por el QR hace un momento (dos pulsaciones seguidas): no
        sale otra vez. El texto de una factura no sirve para saberlo (la primera sale con saludo), el PDF sí."""
        desde = fields.Datetime.now() - timedelta(minutes=MINUTOS_FACTURA_REPETIDA)
        socio = caso.partner_id.sudo().commercial_partner_id
        chats = caso.conversacion_id | self.env['dcasa.conversacion'].sudo().search([
            ('partner_id', 'child_of', socio.id), ('canal', '=', 'whatsapp_qr')])
        if not chats:
            return self.env['dcasa.mensaje']
        nombre = (factura.name or '').replace('/', '_')
        return self.env['dcasa.mensaje'].sudo().search([
            ('conversacion_id', 'in', chats.ids), ('usuario_id', '=', usuario.id), ('ts', '>=', desde),
            ('estado_envio', '!=', 'fallido'), ('adjunto_ids.name', 'ilike', nombre)], order='id desc', limit=1)

    # ------------------------------------------------------------------
    # El comprobante a Caja
    # ------------------------------------------------------------------

    @api.model
    def za_enviar_comprobante_a_caja(self, caso_id, mensaje_id, orden_id, forma=None):
        """La persona manda a Caja el comprobante que mandó el cliente y marca el pedido como «pago de la Zona». Caja lo
        valida o lo rechaza; la Zona nunca confirma un pago."""
        usuario = self._za_quien(permitir_agente=False)
        return self._za_enviar_comprobante_a_caja(caso_id, mensaje_id, orden_id, forma, usuario)

    @api.private
    @api.model
    def _za_enviar_comprobante_a_caja(self, caso_id, mensaje_id, orden_id, forma, usuario, brian_accion=None):
        mensaje_id = _entero(mensaje_id, 'mensaje_id', minimo=1)
        if forma is not None and forma not in dict(FORMAS_DE_COMPROBANTE):
            raise UserError(self.env._('«forma» es una de estas: %s.', ', '.join(dict(FORMAS_DE_COMPROBANTE))))
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario, brian_accion)
        caso._za_exigir_turno(usuario)
        env = caso.env
        mensaje = env['dcasa.mensaje'].browse(mensaje_id).exists()
        chats = caso.conversacion_id | caso.conversacion_oficial_id
        if not mensaje or mensaje.conversacion_id not in chats or mensaje.autor != 'cliente' \
                or mensaje.tipo != 'mensaje' or not mensaje.adjunto_ids:
            raise UserError(env._('Ese no es un mensaje del cliente con un comprobante (una foto o un archivo).'))
        orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_PARA_COBRAR)
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(env._('La venta %s no tiene nada que cobrar.', orden.name))
        self._za_exigir_que_no_sea_ajena(caso, orden)
        Comprobante = env['dcasa.za.comprobante']
        existente = Comprobante.search([('mensaje_id', '=', mensaje.id), ('estado', '!=', 'rechazado')], limit=1)
        if existente:
            return {'comprobante': existente._como_dict(), 'ya_estaba': True}
        falta = self._za_lo_que_falta_para_entregar(orden)
        if falta:
            # Plan pago → chofer (2026-12-18): sin esto Bodega la deja en «Sin definir» y no le cae a ningún chofer.
            # Desde el 2026-12-19, a domicilio también hace falta la ubicación exacta (``entrega_obligatoria.py``).
            raise UserError(env._('Antes de mandar el comprobante a Caja, %s', falta))
        self._za_marcar_venta(caso, orden)
        # El comprobante es sensible desde que se manda a Caja: ningún agente lo ve (ni su texto).
        mensaje.adjunto_ids.write({'dcasa_sensible': True})
        mensaje.with_context(**{CLAVE_SISTEMA: True}).write({'tiene_sensible': True})
        comprobante = Comprobante.create({
            'caso_id': caso.id, 'orden_id': orden.id, 'mensaje_id': mensaje.id, 'forma': forma or False,
            'adjunto_ids': [(6, 0, mensaje.adjunto_ids.ids)], 'enviado_por': usuario.id})
        factura = comprobante._factura_para_cobrar()
        comprobante.write({
            'factura_id': factura.id or False,
            'monto_esperado': factura.amount_residual if factura else orden.amount_total})
        caso._za_avisar_a_caja(comprobante)
        env['dcasa.za.evento']._anotar(
            caso, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Mandó a Caja el comprobante de %s.', orden.name), usuario,
            datos={'comprobante_id': comprobante.id, 'orden_id': orden.id})
        return {'comprobante': comprobante._como_dict(), 'ya_estaba': False}

    def _za_avisar_a_caja(self, comprobante):
        """Avisa a Caja, con lo mínimo (quién, qué pedido y cuánto; nada del comprobante): por Telegram y, si a nadie le
        llegó, con una tarea en el pedido. Nunca falla."""
        self.ensure_one()
        grupo = self.env.ref('dcasa_base.group_caja')
        # Texto ⚠6: solo personas reales de Caja (ni agentes de IA ni el usuario técnico).
        cajas = self.env['res.users'].sudo().search([('all_group_ids', 'in', grupo.ids), ('share', '=', False)])
        cajas = cajas.filtered(lambda u: not u._is_superuser() and not u._brian_es_agente())
        orden = comprobante.sudo().orden_id
        texto = self.env._(
            '💵 Comprobante por validar: %(cliente)s, pedido %(orden)s, esperado $%(monto)s. Ábrelo en Facturación › '
            'Clientes › Comprobantes de la Zona.', cliente=self.partner_id.display_name, orden=orden.name,
            monto=f'{comprobante.sudo().monto_esperado:,.2f}')
        enviados = self._za_avisar_a(cajas, texto)
        if enviados:
            return enviados
        try:
            with self.env.cr.savepoint():
                for caja in cajas[:3]:
                    # Texto ⚠7: sin el correo automático «le acaba de asignar la siguiente actividad».
                    orden.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                        'mail.mail_activity_data_todo', user_id=caja.id, summary=self.env._(
                            'Validar el comprobante de %s', self.partner_id.display_name)[:200],
                        note=self.env._('La Zona mandó un comprobante de pago: míralo en Facturación › Clientes › '
                                        'Comprobantes de la Zona.'))
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo dejar la tarea para Caja.', exc_info=True)
        return 0

    @api.model
    def za_proponer_comprobante(self, comprobante_id, cuadra, nota=None):
        """La propuesta de un agente (o de la persona): «cuadra» o «no cuadra», con una nota. No valida ni registra
        ningún pago: lo decide Caja."""
        usuario = self._za_quien(escribe=True)
        return self._za_proponer_comprobante(comprobante_id, cuadra, nota, usuario)

    @api.private
    @api.model
    def _za_proponer_comprobante(self, comprobante_id, cuadra, nota, usuario, brian_accion=None):
        comprobante_id = _entero(comprobante_id, 'comprobante_id', minimo=1)
        if not isinstance(cuadra, bool):
            raise UserError(self.env._('«cuadra» es verdadero o falso.'))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        comprobante = self.env['dcasa.za.comprobante'].sudo().browse(comprobante_id).exists()
        if not comprobante:
            raise UserError(self.env._('Ese comprobante ya no existe.'))
        nota = ' '.join((nota or '').split())[:MAX_NOTA]
        comprobante = comprobante.with_user(usuario).sudo().with_context(
            **({CLAVE_ACCION_DE_BRIAN: brian_accion} if brian_accion else {}))
        comprobante._proponer(cuadra, nota, usuario)
        env = comprobante.env
        dice = env._('cuadra') if cuadra else env._('no cuadra')
        env['dcasa.za.evento']._anotar(
            comprobante.caso_id, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Propuso que el comprobante de %(orden)s %(dice)s.', orden=comprobante.orden_id.name, dice=dice),
            usuario, datos={'comprobante_id': comprobante.id, 'cuadra': cuadra})
        return {'comprobante': comprobante._como_dict()}

    @api.model
    def za_comprobantes(self, estado='pendiente', limite=50, caso_id=None):
        """Los comprobantes mandados a Caja (sin imagen ni texto del cliente): cuáles esperan y qué dijo Caja.
        ``caso_id`` (la ficha de un cliente, 2026-12-19): solo los de ESE caso, con el mismo permiso de verlo que el
        resto de la ficha. Antes la pantalla pedía los últimos 100 de todo el sistema y filtraba en el navegador: con
        más de 100, los de un caso viejo dejaban de verse y volvía a salir «Mandar a Caja» (bug E6)."""
        self._za_quien()
        if estado != 'todos' and estado not in dict(ESTADOS_DE_COMPROBANTE):
            raise UserError(self.env._('«estado» es uno de estos: todos, %s.', ', '.join(dict(ESTADOS_DE_COMPROBANTE))))
        limite = _entero(limite, 'limite', minimo=1, maximo=MAX_COMPROBANTES)
        dominio = [] if estado == 'todos' else [('estado', '=', estado)]
        if caso_id is not None:
            dominio.append(('caso_id', '=', self._za_caso_para(caso_id, abierto=False).id))
        filas = self.env['dcasa.za.comprobante'].sudo().search(dominio, limit=limite)
        return {'comprobantes': [fila._como_dict() for fila in filas], 'estado': estado}

    @api.private
    @api.model
    def _za_pagada_despues_del_pase(self, caso, orden):
        """¿Algún pago REAL de la venta se concilió después de que el cliente pasó a la Zona? (M6: cerrar a mano una
        venta que el cliente ya había pagado antes no es mérito de la Zona.) Un pago en línea cuenta por su fecha."""
        orden = orden.sudo()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        # El día de Panamá, no el de UTC: Caja anota el cobro con el día de Panamá y, de 7 p. m. a medianoche, en UTC ya
        # es el día siguiente (antes, un cobro de esa misma noche después del pase se tomaba como «de antes»).
        dia_del_pase = H.a_local(caso.sudo().pasado_en, horario).date()
        for factura in orden.invoice_ids.filtered(
                lambda f: f.move_type == 'out_invoice' and f.state == 'posted' and self._za_factura_con_pago_real(f)):
            lineas = factura.line_ids.filtered(lambda lin: lin.account_type == 'asset_receivable')
            # La fecha contable del pago (el día del cobro): el mismo día del pase cuenta como después.
            if any(p.credit_move_id.date and p.credit_move_id.date >= dia_del_pase for p in lineas.matched_credit_ids):
                return True
        return any(t.state == 'done' and H.a_local(t.last_state_change or t.create_date, horario).date() >= dia_del_pase
                   for t in orden.transaction_ids)

    # ------------------------------------------------------------------
    # Devolver la venta al panel de ventas (a mano)
    # ------------------------------------------------------------------

    @api.model
    def za_cerrar_venta(self, caso_id, orden_id):
        """Devuelve la venta al panel de ventas cuando YA tiene un pago confirmado (por Caja o por la pasarela de la
        tienda) que no pasó por el flujo de la Zona. No confirma ningún pago: lo dice el dinero."""
        usuario = self._za_quien(escribe=True)
        return self._za_cerrar_venta(caso_id, orden_id, usuario)

    @api.private
    @api.model
    def _za_cerrar_venta(self, caso_id, orden_id, usuario, brian_accion=None):
        caso = self._za_caso_para(caso_id, abierto=False, bloquear=True)
        if caso.etapa == 'perdido':
            raise UserError(self.env._('Ese caso se descartó: no se le puede cerrar una venta.'))
        caso = self._za_como(caso, usuario, brian_accion)
        if caso.abierto:
            caso._za_exigir_turno(usuario)
        env = caso.env
        orden = self._za_orden_del_caso(caso, orden_id)
        if orden.state not in ('sale', 'done'):
            raise UserError(env._('La venta %s todavía no está confirmada: primero se confirma y Caja registra el '
                                  'pago.', orden.name))
        if not self._za_pago_confirmado(orden):
            raise UserError(env._(
                'La venta %s todavía no tiene un pago confirmado: solo Caja lo confirma. Cuando Caja lo registre, la '
                'venta se devuelve sola al panel de ventas.', orden.name))
        if orden.dcasa_za_caso_id != caso and not self._za_pagada_despues_del_pase(caso, orden):
            raise UserError(env._(
                'La venta %s se pagó antes de que el cliente pasara a la Zona: no es una venta de la Zona.',
                orden.name))
        resultado = caso._al_cerrarse_la_venta(orden)
        entrega = resultado['entrega']
        caso.invalidate_recordset()
        return {'ya_estaba': resultado['ya_estaba'], 'cerrado': resultado['cerrado'],
                'orden': self._za_orden_como_dict(orden),
                'entrega': {'id': entrega.id, 'nombre': entrega.name} if entrega else None,
                'caso': caso._za_fila(self._za_contacto_de(caso), usuario)}
