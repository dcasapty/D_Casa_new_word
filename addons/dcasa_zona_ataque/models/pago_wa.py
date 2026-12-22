"""Validar pagos por WhatsApp (docs/WHATSAPP_INTERNO.md, decisión de la dueña del 2026-12-22). APAGADO de fábrica.

Cuando un comprobante se manda a Caja, a quien «Valida pagos» en el WhatsApp interno le llega con su imagen y contesta
«1» (entró), «2» (no entró) o «3» (entró otro monto). Lo que hace que un «1» nunca sea de otro cliente:

* una persona tiene UNA pregunta abierta (índice único). La siguiente sale después de su respuesta;
* si una pregunta se cierra SIN que conteste (se pagó por otro lado, pasó al suplente) y ya le había llegado, no recibe
  otra hasta que escriba algo (``por_consumir``). Su «1» atrasado se gasta ahí, no en el cliente siguiente. Hace falta
  porque un teléfono sin señal entrega tarde lo que se escribió antes, con hora de ahora;
* una respuesta que llegó antes de la pregunta, o en sus primeros segundos, no vale (dos «1» seguidos);
* el porqué de un «2» se contesta con letras (A, B, C): los mensajes pueden llegar en desorden y el «1» de un motivo se
  leería como «sí entró». Hasta que llegue la letra no se rechaza nada, y «0» vuelve a la pregunta;
* cada mensaje de WhatsApp se atiende una sola vez, y la pregunta y el comprobante se bloquean y se vuelven a mirar.

Solo vale un texto que sea exactamente 1, 2 o 3, escrito desde el número de esa persona, que todavía puede cobrar, que
no es quien mandó el comprobante y que no es el cliente de ese pedido. Un reenvío, una foto, una nota de
voz o un grupo no validan nada.

El reparto, los recordatorios y el suplente corren en un cron de un minuto, en el horario laboral de Ajustes de Juan.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.exceptions import ConcurrencyError, RedirectWarning, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .comprobante import FORMAS, MAX_MOTIVO
from .pago_cobro import dinero

_logger = logging.getLogger(__name__)

CHOQUES = (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY)
ESPERA = timedelta(minutes=30)
# Nadie abre la foto, mira Yappy y contesta en menos de esto: es la respuesta a la pregunta de antes.
DEMASIADO_PRONTO = timedelta(seconds=5)
RESULTADOS = [
    ('validado', 'Entró'), ('rechazado', 'No entró'), ('frenada', 'Una regla lo frenó'),
    ('a_mano', 'Se resuelve en Odoo'), ('otro_monto', 'Entró otro monto'),
    ('resuelto_aparte', 'Se resolvió en Odoo'), ('pasada', 'Pasó al suplente'),
    ('no_salio', 'No le llegó'), ('sin_permiso', 'Ya no valida pagos'), ('apagado', 'Se apagó'),
]
# Con estos, a esa persona no se le vuelve a preguntar por el mismo comprobante.
YA_LE_TOCO = ('pasada', 'no_salio', 'sin_permiso', 'frenada')


class ZaComprobanteWa(models.Model):
    _inherit = 'dcasa.za.comprobante'

    wa_freno = fields.Char('Por qué no se registró por WhatsApp', readonly=True)


class ZaPagoPregunta(models.Model):
    _name = 'dcasa.za.pago.pregunta'
    _description = 'Pregunta de un pago por WhatsApp'
    _order = 'id desc'
    _rec_name = 'comprobante_id'

    comprobante_id = fields.Many2one('dcasa.za.comprobante', required=True, readonly=True, index=True,
                                     ondelete='restrict')
    usuario_id = fields.Many2one('res.users', 'A quién', required=True, readonly=True, index=True, ondelete='restrict')
    currency_id = fields.Many2one(related='comprobante_id.currency_id')
    monto = fields.Monetary('Monto que se le dijo', readonly=True)
    estado = fields.Selection([('abierta', 'Espera 1, 2 o 3'), ('motivo', 'Espera el motivo'),
                               ('escribe', 'Espera que escriba el motivo'), ('cerrada', 'Cerrada')],
                              required=True, default='abierta', readonly=True)
    resultado = fields.Selection(RESULTADOS, readonly=True)
    mensaje_id = fields.Many2one('dcasa.wa.interno.mensaje', readonly=True, ondelete='restrict')
    motivo_mensaje_id = fields.Many2one('dcasa.wa.interno.mensaje', readonly=True, ondelete='restrict')
    recordatorio_id = fields.Many2one('dcasa.wa.interno.mensaje', readonly=True, ondelete='restrict')
    respuesta_id = fields.Many2one('dcasa.wa.interno.mensaje', 'Lo que contestó', readonly=True, ondelete='restrict')
    cerrada_en = fields.Datetime(readonly=True)
    por_consumir = fields.Boolean(readonly=True, help='Se cerró sin su respuesta: hasta que escriba no recibe otra.')
    empujada = fields.Boolean(readonly=True)

    _una_por_persona = models.UniqueIndex("(usuario_id) WHERE estado <> 'cerrada'",
                                          'Esa persona ya tiene un pago por contestar.')
    _una_por_comprobante = models.UniqueIndex("(comprobante_id) WHERE estado <> 'cerrada'",
                                              'Ese comprobante ya se le preguntó a alguien.')

    # ------------------------------------------------------------------
    # Textos
    # ------------------------------------------------------------------

    @api.model
    def _de_quien(self, comprobante):
        comprobante = comprobante.sudo()
        return self.env._('%(cliente)s, pedido %(orden)s', cliente=comprobante.partner_id.display_name,
                          orden=comprobante.orden_id.name)

    @api.model
    def _texto(self, comprobante, monto):
        comprobante = comprobante.sudo()
        return self.env._(
            '💵 ¿Entró este pago?\nCliente: %(cliente)s\nPedido: %(orden)s\nMonto: %(monto)s\nCómo pagó: %(forma)s\n\n'
            'Responde 1 si entró, 2 si no entró o 3 si entró otro monto.',
            cliente=comprobante.partner_id.display_name, orden=comprobante.orden_id.name, monto=dinero(monto),
            forma=dict(FORMAS).get(comprobante.forma) or self.env._('no lo dijo'))

    @api.model
    def _texto_motivo(self):
        return self.env._('¿Por qué no entró? Responde con la letra:\nA no aparece en Yappy\nB la foto no se lee\n'
                          'C otro motivo\n\n0 para volver a la pregunta.')

    @api.model
    def _texto_escribe(self):
        return self.env._('Escribe el motivo, o 0 para volver a la pregunta.')

    def _que_se_le_pregunto(self):
        """Lo que hay que recordarle mientras dice por qué no entró."""
        return self._texto_escribe() if self.estado == 'escribe' else self._texto_motivo()

    @api.model
    def _motivos(self):
        return {'A': self.env._('No aparece en Yappy'), 'B': self.env._('La foto no se lee')}

    @api.model
    def _decir(self, usuario, texto, clase='aviso', adjuntos=None):
        return self.env['dcasa.wa.interno.mensaje']._poner(usuario, texto, adjuntos=adjuntos, clase=clase)

    # ------------------------------------------------------------------
    # Abrir y cerrar
    # ------------------------------------------------------------------

    @api.model
    def _preguntar(self, comprobante, usuario):
        """Le pregunta a ``usuario`` por el monto que falta AHORA. Vacío si ya no hay nada que preguntar."""
        comprobante = comprobante.sudo()
        monto = comprobante._por_cobrar()
        if comprobante.currency_id.compare_amounts(monto, 0) <= 0:
            return self.browse()
        mensaje = self._decir(usuario, self._texto(comprobante, monto), adjuntos=comprobante.adjunto_ids)
        if not mensaje:
            return self.browse()
        return self.sudo().create({'comprobante_id': comprobante.id, 'usuario_id': usuario.id, 'monto': monto,
                                   'mensaje_id': mensaje.id})

    def _cerrar(self, resultado, respuesta=None):
        """La cierra. Sin ``respuesta`` y si ya le había llegado, lo próximo que escriba no puede ser para otra."""
        self.ensure_one()
        mensajes = self.mensaje_id | self.motivo_mensaje_id | self.recordatorio_id
        le_llego = any(m._pudo_salir() for m in mensajes)
        mensajes._cancelar()
        self.write({'estado': 'cerrada', 'resultado': resultado, 'cerrada_en': fields.Datetime.now(),
                    'respuesta_id': respuesta.id if respuesta else False,
                    'por_consumir': not respuesta and le_llego})
        self.flush_recordset()   # los índices «una por persona» y «una por comprobante» lo ven antes de abrir otra

    @api.model
    def _apagar(self):
        for pregunta in self.sudo().search([('estado', '!=', 'cerrada')]):
            pregunta._cerrar('apagado')

    # ------------------------------------------------------------------
    # La respuesta
    # ------------------------------------------------------------------

    @api.model
    def _de_la_persona(self, usuario):
        """Sus preguntas vivas o por consumir, BLOQUEADAS (el cron pudo cambiarlas mientras tanto: entonces choca y la
        petición se repite)."""
        self.env['dcasa.za.pago.pregunta'].flush_model()
        self.env.cr.execute("""SELECT id FROM dcasa_za_pago_pregunta
                                WHERE usuario_id = %s AND (estado <> 'cerrada' OR por_consumir)
                                ORDER BY id FOR UPDATE""", [usuario.id])
        preguntas = self.sudo().browse([fila[0] for fila in self.env.cr.fetchall()])
        preguntas.invalidate_recordset()
        return preguntas

    @api.model
    def _responder(self, fila, mensaje, datos):
        """Lo que contestó ``fila.usuario_id``. Devuelve qué se hizo, o ``None`` si no tenía nada pendiente."""
        usuario = fila.usuario_id
        preguntas = self._de_la_persona(usuario)
        viva = preguntas.filtered(lambda p: p.estado != 'cerrada')
        if not viva:
            if not preguntas:
                return None
            preguntas.write({'por_consumir': False})
            self.env['dcasa.za.comprobante']._despertar_pagos()
            fila._ayudar(self.env._(
                'No registré nada: el pago de %s ya no estaba esperando tu respuesta. Si hay otro, te llega enseguida.',
                self._de_quien(preguntas[-1].comprobante_id)))
            return 'consumida'
        texto = (datos.get('texto') or '').strip()
        es_texto = datos.get('tipo') == 'texto' and not datos.get('reenviado')
        en_el_motivo = viva.estado != 'abierta'
        ultimo = viva.motivo_mensaje_id if en_el_motivo else viva.mensaje_id
        margen = timedelta(0) if en_el_motivo else DEMASIADO_PRONTO
        if not ultimo.enviado_en or datos['ts'] < ultimo.enviado_en + margen:
            fila._ayudar(viva._que_se_le_pregunto() if en_el_motivo else self.env._(
                'Por seguridad no tomé esa respuesta: llegó antes de que vieras el pago de %s. Míralo y contesta otra '
                'vez.', self._de_quien(viva.comprobante_id)))
            return 'demasiado_pronto'
        if not self.env['dcasa.za.comprobante']._puede_validar(usuario):
            viva._cerrar('sin_permiso', mensaje)
            self.env['dcasa.za.comprobante']._despertar_pagos()
            fila._responder(self.env._('No registré nada: tu usuario ya no puede validar pagos.'))
            return 'sin_permiso'
        if en_el_motivo:
            return viva._con_el_motivo(fila, mensaje, texto if es_texto else '')
        if es_texto and texto == '1':
            return viva._si_entro(fila, mensaje)
        if es_texto and texto == '2':
            return viva._no_entro(fila)
        if es_texto and texto == '3':
            return viva._entro_otro_monto(fila, mensaje)
        fila._ayudar(self.env._(
            'No cambié nada. ¿Entró el pago de %(quien)s por %(monto)s? Responde solo 1 si entró, 2 si no entró o 3 si '
            'entró otro monto.',
            quien=self._de_quien(viva.comprobante_id), monto=dinero(viva.monto)))
        return 'ayuda'

    def _sigue_pendiente(self, fila, mensaje):
        """Bloquea el comprobante y mira si todavía espera; si no, cierra la pregunta y se lo dice."""
        comprobante = self.comprobante_id
        comprobante._bloquear()
        a_mano = comprobante.estado == 'pendiente' and comprobante.a_mano
        if comprobante.estado == 'pendiente' and not a_mano and not comprobante._ya_pagado():
            return True
        self._cerrar('a_mano' if a_mano else 'resuelto_aparte', mensaje)
        fila._responder(self.env._('No hice nada: el pago de %(quien)s se resuelve en Odoo (%(porque)s)',
                                   quien=self._de_quien(comprobante), porque=comprobante.wa_freno or '')
                        if a_mano else self.env._('No registré nada: el pago de %s ya se resolvió por otro lado.',
                                                  self._de_quien(comprobante)))
        self.env['dcasa.za.comprobante']._despertar_pagos()
        return False

    def _como_la_persona(self, usuario):
        """El comprobante visto por esa persona, sin sudo: sus permisos y sus reglas de dinero."""
        empresa = self.comprobante_id.orden_id.company_id
        return self.comprobante_id.with_user(usuario).with_context(
            lang=usuario.lang, tz=usuario.tz, allowed_company_ids=empresa.ids)

    def _si_entro(self, fila, mensaje):
        self.ensure_one()
        if not self._sigue_pendiente(fila, mensaje):
            return self.resultado
        comprobante, usuario = self.comprobante_id, fila.usuario_id
        porque = comprobante._por_que_a_mano()
        if porque:
            comprobante._dejar_a_mano(porque)
            return self._frenada(fila, mensaje, porque, 'a_mano')
        try:
            self._como_la_persona(usuario)._cobrar_completo(self.monto, 'whatsapp')
        except CHOQUES:
            raise   # Odoo repite la petición con una foto nueva
        except (UserError, RedirectWarning) as error:
            return self._frenada(fila, mensaje, str(error.args[0]))
        except Exception:   # noqa: BLE001 — nada quedó registrado: se dice y se resuelve en Odoo
            _logger.exception('Pagos por WhatsApp: no se pudo registrar el comprobante %s', comprobante.id)
            return self._frenada(fila, mensaje, self.env._('hubo un error del sistema.'))
        self._cerrar('validado', mensaje)
        fila._responder(self.env._(
            '✅ Registré %(monto)s del pedido %(orden)s (%(cliente)s). Si fue un error, se corrige en Odoo.',
            monto=dinero(self.monto), orden=comprobante.orden_id.name, cliente=comprobante.partner_id.display_name))
        return 'validado'

    def _entro_otro_monto(self, fila, mensaje):
        self.ensure_one()
        if not self._sigue_pendiente(fila, mensaje):
            return self.resultado
        comprobante = self.comprobante_id
        try:
            self._como_la_persona(fila.usuario_id)._entro_otro_monto('whatsapp')
        except UserError as error:
            return self._frenada(fila, mensaje, str(error))
        self._cerrar('otro_monto', mensaje)
        fila._responder(self.env._(
            'Listo: no registré nada. El pago de %(quien)s queda para resolver en Odoo con «Validar», donde se pone lo '
            'que entró. Ya le avisé a %(persona)s.', quien=self._de_quien(comprobante),
            persona=comprobante.enviado_por.name or self.env._('la Zona')))
        return 'otro_monto'

    def _frenada(self, fila, mensaje, porque, resultado='frenada'):
        """Una regla de siempre no lo dejó: no quedó nada, sigue por validar y se resuelve en Odoo."""
        comprobante = self.comprobante_id
        porque = ' '.join(porque.split())[:MAX_MOTIVO]
        self._cerrar(resultado, mensaje)
        comprobante.write({'wa_freno': porque})
        comprobante.orden_id.message_post(body=self.env._(
            '%(quien)s contestó por WhatsApp que el pago entró, pero no se registró: %(porque)s',
            quien=fila.usuario_id.name, porque=porque), subtype_xmlid='mail.mt_note')
        fila._responder(self.env._(
            '⚠️ No registré el pago de %(quien)s: %(porque)s\nSigue por validar: resuélvelo en Odoo.',
            quien=self._de_quien(comprobante), porque=porque))
        self.env['dcasa.za.comprobante']._despertar_pagos()
        return resultado

    def _no_entro(self, fila):
        self.ensure_one()
        self.recordatorio_id._cancelar()
        self.write({'estado': 'motivo', 'recordatorio_id': False,
                    'motivo_mensaje_id': fila._responder(self._texto_motivo()).id})
        return 'motivo'

    def _volver_a_preguntar(self, fila):
        """«0»: no se rechaza. La pregunta sale otra vez y lo que cuenta es lo que conteste después de verla."""
        self.ensure_one()
        (self.motivo_mensaje_id | self.recordatorio_id)._cancelar()
        self.write({'estado': 'abierta', 'recordatorio_id': False, 'motivo_mensaje_id': False,
                    'mensaje_id': fila._responder(self._texto(self.comprobante_id, self.monto)).id})
        return 'volver'

    def _con_el_motivo(self, fila, mensaje, texto):
        """La letra del motivo o, después de la C, lo que escriba. Mientras no sea eso, no se rechaza nada."""
        self.ensure_one()
        if texto == '0':
            return self._volver_a_preguntar(fila)
        if self.estado == 'escribe':
            motivo = texto if len(texto) >= 3 and any(c.isalpha() for c in texto) else ''
        elif texto.upper() == 'C':
            self.recordatorio_id._cancelar()
            self.write({'estado': 'escribe', 'recordatorio_id': False,
                        'motivo_mensaje_id': fila._responder(self._texto_escribe()).id})
            return 'motivo'
        else:
            motivo = self._motivos().get(texto.upper(), '')
        if not motivo:
            fila._ayudar(self._que_se_le_pregunto())
            return 'ayuda'
        if not self._sigue_pendiente(fila, mensaje):
            return self.resultado
        comprobante = self.comprobante_id
        como = self._como_la_persona(fila.usuario_id)
        try:
            como._exigir_caja()
        except UserError as error:
            return self._frenada(fila, mensaje, str(error))
        como._rechazar(motivo, 'whatsapp')
        self._cerrar('rechazado', mensaje)
        fila._responder(self.env._(
            'Listo: el pago de %(quien)s quedó rechazado (%(motivo)s). Ya le avisé a %(persona)s.',
            quien=self._de_quien(comprobante), motivo=motivo[:MAX_MOTIVO],
            persona=comprobante.enviado_por.name or self.env._('la Zona')))
        return 'rechazado'

    # ------------------------------------------------------------------
    # El cron: cerrar, recordar, pasar y repartir
    # ------------------------------------------------------------------

    @api.model
    def _cron_pagos(self):
        """Cada minuto y en cuanto algo cambia. Cada paso se confirma aparte; un choque se deja para la vuelta
        siguiente."""
        por_whatsapp, en_inicio = self.env['dcasa.za.comprobante']._pagos_encendidos()
        if not por_whatsapp and not en_inicio:
            return
        pasos = [self.env['dcasa.za.comprobante']._cerrar_los_ya_pagados]
        if por_whatsapp:
            ajustes = self.env['dcasa.juan.ajustes'].obtener()
            pasos.append(self._revisar_las_abiertas)
            if H.dentro_de_horario(fields.Datetime.now(), ajustes.horario()):
                pasos += [self._recordar_y_pasar, self._repartir]
        else:
            pasos.append(self.env['dcasa.za.comprobante']._apartar_los_de_a_mano)
        for paso in pasos:
            try:
                paso()
                self.env.flush_all()
            except CHOQUES:
                transaccion.deshacer(self.env)
                self.env.invalidate_all()
                continue
            transaccion.confirmar(self.env)

    @api.model
    def _vivas(self):
        return self.sudo().search([('estado', '!=', 'cerrada')], order='id')

    @api.model
    def _candidatos(self, comprobante):
        """Quién puede validar ESTE comprobante, en orden: del directorio, con permiso, que no lo haya mandado y al que
        no se le haya preguntado ya, ni sea su propia compra."""
        ya = self.sudo().search([('comprobante_id', '=', comprobante.id),
                                 ('resultado', 'in', YA_LE_TOCO)]).usuario_id
        filas = self.env['dcasa.wa.interno'].sudo().search([('valida_pagos', '=', True)])
        return [f.usuario_id for f in filas if f._vigente() and f.usuario_id not in ya | comprobante.enviado_por
                and comprobante._puede_validar(f.usuario_id) and not comprobante._es_su_compra(f.usuario_id)]

    @api.model
    def _revisar_las_abiertas(self):
        """Lo que ya no hay que preguntar: se resolvió en Odoo, la persona ya no valida o el mensaje no salió."""
        for pregunta in self._vivas():
            comprobante, usuario = pregunta.comprobante_id, pregunta.usuario_id
            fila = self.env['dcasa.wa.interno']._de_usuario(usuario)
            if comprobante.estado != 'pendiente' or comprobante.a_mano:
                a_mano = comprobante.estado == 'pendiente'
                pregunta._cerrar('a_mano' if a_mano else 'resuelto_aparte')
                if a_mano and pregunta.por_consumir:
                    self._decir(usuario, self.env._(
                        'El pago de %s se resuelve en Odoo. No contestes por ese. Escríbeme OK y te mando el siguiente '
                        'cuando haya.', self._de_quien(comprobante)))
                elif pregunta.por_consumir:
                    self._decir(usuario, self.env._(
                        'El pago de %(quien)s ya se resolvió por otro lado (%(como)s). No contestes por ese. Escríbeme '
                        'OK y te mando el siguiente cuando haya.', quien=self._de_quien(comprobante),
                        como=dict(comprobante._fields['estado'].selection)[comprobante.estado].lower()))
            elif not fila.valida_pagos or not comprobante._puede_validar(usuario):
                pregunta._cerrar('sin_permiso')
            elif pregunta.mensaje_id.estado in ('fallido', 'cancelado'):
                pregunta._cerrar('no_salio')

    @api.model
    def _recordar_y_pasar(self):
        """A los 30 minutos sin respuesta, un recordatorio; 30 minutos después, al suplente si hay."""
        ahora = fields.Datetime.now()
        for pregunta in self._vivas():
            comprobante, usuario = pregunta.comprobante_id, pregunta.usuario_id
            ultimo = pregunta.motivo_mensaje_id if pregunta.estado != 'abierta' else pregunta.mensaje_id
            recordado = pregunta.recordatorio_id
            if not recordado:
                if ultimo.enviado_en and ahora - ultimo.enviado_en >= ESPERA:
                    pregunta.recordatorio_id = self._decir(usuario, pregunta._que_se_le_pregunto()
                                                           if pregunta.estado != 'abierta' else self.env._(
                        '⏰ Todavía espera el pago de %(quien)s por %(monto)s. Responde 1 si entró, 2 si no entró o 3 '
                        'si entró otro monto.',
                        quien=self._de_quien(comprobante), monto=dinero(pregunta.monto)))
                continue
            if not recordado.enviado_en or ahora - recordado.enviado_en < ESPERA:
                continue
            otros = [u for u in self._candidatos(comprobante) if u != usuario]
            if not otros:
                continue
            pregunta._cerrar('pasada')
            self._decir(usuario, self.env._(
                'Le paso el pago de %(quien)s a %(otro)s. Ya no contestes por ese. Cuando estés disponible, escríbeme '
                'OK.',
                quien=self._de_quien(comprobante), otro=otros[0].name))

    @api.model
    def _repartir(self):
        """Cada comprobante que espera, a la primera persona que pueda. Si está contestando otro, espera su turno."""
        ocupados = self._vivas()
        frenados = self.sudo().search([('por_consumir', '=', True)], order='id')
        preguntados = ocupados.comprobante_id
        for comprobante in self.env['dcasa.za.comprobante'].sudo().search(
                [('estado', '=', 'pendiente'), ('wa_freno', '=', False)], order='id'):
            if comprobante in preguntados or comprobante._pago_en_linea_en_curso():
                continue
            personas = self._candidatos(comprobante)
            a_mano = comprobante._por_que_a_mano()
            if personas and a_mano:
                self._a_mano(comprobante, personas[0], a_mano)
                comprobante._dejar_a_mano(a_mano)
                continue
            if personas and not comprobante._diario_para_cobrar():
                self._a_mano(comprobante, personas[0], self.env._(
                    'no dice cómo pagó o falta escoger su cuenta en Ajustes de la Zona.'))
                continue
            for usuario in personas:
                if usuario in frenados.usuario_id:
                    continue
                if usuario not in ocupados.usuario_id:
                    ocupados |= self._preguntar(comprobante, usuario)
                break
            else:
                self._empujar(frenados.filtered(lambda p, u=personas: p.usuario_id in u and not p.empujada)[:1])

    @api.model
    def _empujar(self, pregunta):
        """No hay a quién preguntarle: a quien dejó una sin contestar se le avisa una vez que hay otro esperando."""
        if pregunta:
            pregunta.empujada = True
            self._decir(pregunta.usuario_id, self.env._('Hay un pago por validar. Escríbeme OK y te lo mando.'))

    @api.model
    def _a_mano(self, comprobante, usuario, porque):
        """Un «1» no se podría registrar (no se sabe en qué cuenta entró, o puede ser un pago que ya está): ni se
        pregunta."""
        comprobante.write({'wa_freno': porque})
        self._decir(usuario, self.env._('💵 El pago de %(quien)s hay que validarlo en Odoo: %(porque)s',
                                        quien=self._de_quien(comprobante), porque=porque))


class WaInternoPagos(models.Model):
    _inherit = 'dcasa.wa.interno'

    def _atender(self, mensaje, datos):
        self.ensure_one()
        if self.env['dcasa.za.comprobante']._pagos_encendidos()[0]:
            accion = self.env['dcasa.za.pago.pregunta']._responder(self, mensaje, datos)
            if accion:
                return accion
        return super()._atender(mensaje, datos)


class JuanAjustesPagos(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    def write(self, vals):
        resultado = super().write(vals)
        if vals.get('qr_interno_activo') is False:
            self.env['dcasa.za.pago.pregunta']._apagar()
        return resultado
