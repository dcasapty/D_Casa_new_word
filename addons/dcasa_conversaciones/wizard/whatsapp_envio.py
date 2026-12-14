"""«Enviar por WhatsApp» desde la factura y desde la ficha del cliente o socio (pedido de la dueña, 2026-12-02).

La dueña: «¿por qué, si ya hay una conversación por WhatsApp, no se le puede enviar su factura? No hay un botón fácil en
cliente, contacto o socio». Este asistente arma el PDF de la factura (el mismo papel que «Imprimir») y lo manda por el
chat, y deja abierta la conversación para seguir desde Conversaciones.

Por dónde sale (la dueña: «mejor por el WhatsApp QR; por la API oficial, si está disponible, belleza»):
1. el WhatsApp de seguimiento (QR), si está encendido y conectado y se le puede escribir (``seguimiento_qr.py``: nunca a
   quien pidió que no le escribamos, con tope diario y frase de BAJA si es el primer mensaje por ese número);
2. si no, el WhatsApp oficial, solo si el cliente escribió en las últimas 24 horas (fuera de eso Meta lo rechaza);
3. si no hay ninguno, lo dice y propone enviarla por correo. Nunca se manda nada «a ver si pasa».
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models import ritmo_qr as RQ
from ..models.seguimiento_qr import ventana_abierta

TIPOS_DE_FACTURA = ('out_invoice', 'out_refund', 'out_receipt')
CANALES_DE_ENVIO = [('qr', 'WhatsApp de seguimiento (QR)'), ('oficial', 'WhatsApp oficial')]
MAX_TEXTO = 1000


class DcasaWhatsappEnvio(models.TransientModel):
    _name = 'dcasa.whatsapp.envio'
    _description = 'Enviar por WhatsApp'

    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True)
    commercial_partner_id = fields.Many2one(related='partner_id.commercial_partner_id')
    move_id = fields.Many2one(
        'account.move', 'Factura',
        domain="[('commercial_partner_id', '=', commercial_partner_id), ('state', '=', 'posted'),"
               " ('move_type', 'in', ('out_invoice', 'out_refund', 'out_receipt'))]",
        help='Opcional: su PDF va adjunto al mensaje.')
    canal = fields.Selection(CANALES_DE_ENVIO, 'Por dónde sale')
    sale_por = fields.Char('Sale por', compute='_compute_sale_por')
    qr_ok = fields.Boolean(readonly=True)
    qr_motivo = fields.Char(readonly=True)
    oficial_ok = fields.Boolean(readonly=True)
    oficial_motivo = fields.Char(readonly=True)
    oficial_conversacion_id = fields.Many2one('dcasa.conversacion', readonly=True)
    texto = fields.Text('Mensaje')

    # ------------------------------------------------------------------
    # Por dónde puede salir
    # ------------------------------------------------------------------

    @api.depends('canal')
    def _compute_sale_por(self):
        for asistente in self:
            asistente.sale_por = dict(CANALES_DE_ENVIO).get(asistente.canal, '')

    @api.model
    def default_get(self, fields_list):
        # Solo el equipo de ventas (también por RPC): calcular las rutas le pregunta su salud al Worker.
        self.env['dcasa.conversacion']._exigir_vendedora()
        valores = super().default_get(fields_list)
        contexto = self.env.context
        move = self.env['account.move']
        if valores.get('move_id'):
            move = move.browse(valores['move_id'])
        elif contexto.get('active_model') == 'account.move' and contexto.get('active_id'):
            move = move.browse(contexto['active_id'])
        partner = self.env['res.partner']
        if valores.get('partner_id'):
            partner = partner.browse(valores['partner_id'])
        elif move:
            partner = move.partner_id
        elif contexto.get('active_model') == 'res.partner' and contexto.get('active_id'):
            partner = partner.browse(contexto['active_id'])
        if not partner:
            raise UserError(self.env._('Abre esto desde una factura o desde la ficha de un cliente.'))
        valores.update(partner_id=partner.id, move_id=move.id or False)
        valores.update(self._rutas(partner, move))
        if 'texto' in fields_list and not valores.get('texto'):
            valores['texto'] = self._texto_sugerido(partner, move)
        return valores

    @api.model
    def _conversacion_oficial(self, partner):
        return self.env['dcasa.conversacion'].search(
            [('partner_id', '=', partner.id), ('canal', '=', 'whatsapp_cloud')],
            order='ultimo_mensaje_cliente desc nulls last, id desc', limit=1)

    @api.model
    def _rutas(self, partner, move):
        """Qué caminos sirven ahora y por qué no los otros. Le pregunta su salud al Worker UNA vez."""
        Conversacion = self.env['dcasa.conversacion']
        motivo = 'factura' if move else 'manual'
        oficial = self._conversacion_oficial(partner)
        qr_ok, qr_motivo = Conversacion._dcasa_qr_disponible()
        if qr_ok:
            qr_motivo = Conversacion._dcasa_motivo_para_no_escribir(partner, motivo, origen=oficial or None)
            qr_ok = not qr_motivo
        if not oficial:
            oficial_ok, oficial_motivo = False, self.env._('No ha escrito por el WhatsApp oficial.')
        elif not ventana_abierta('whatsapp_cloud', oficial.ultimo_mensaje_cliente, fields.Datetime.now()):
            oficial_ok, oficial_motivo = False, self.env._(
                'Por el WhatsApp oficial no escribe hace más de 24 horas: Meta no deja mandarle nada.')
        else:
            oficial_ok, oficial_motivo = True, ''
        canal = 'qr' if qr_ok else ('oficial' if oficial_ok else False)
        return {'qr_ok': qr_ok, 'qr_motivo': qr_motivo or '', 'oficial_ok': oficial_ok,
                'oficial_motivo': oficial_motivo, 'oficial_conversacion_id': oficial.id or False, 'canal': canal}

    @api.model
    def _texto_sugerido(self, partner, move):
        """Un saludo corto, sin montos (el PDF los trae)."""
        nombre = (partner.name or '').strip().split(' ')[0].title() if partner.name else ''
        saludo = self.env._('¡Hola %s!', nombre) if nombre else self.env._('¡Hola!')
        if not move:
            return ''
        if move.move_type == 'out_refund':
            cuerpo = self.env._('Te comparto tu nota de crédito %s de D\'CASA.', move.name)
        else:
            cuerpo = self.env._('Te comparto tu factura %s de D\'CASA.', move.name)
        texto = f"{saludo} {cuerpo} {self.env._('Cualquier duda, aquí estamos para ayudarte.')}"
        # Reseñas en Google: solo en la factura de venta y si la empresa pegó su enlace (Documentos D'CASA). Sin puntos.
        google = (move.company_id.dcasa_resena_google_url or '').strip() if move.move_type == 'out_invoice' else ''
        if google:
            texto += '\n\n' + self.env._('¿Te gustó tu compra? Déjanos tu opinión en Google: %s', google)
        return texto

    @api.onchange('move_id')
    def _onchange_move_id(self):
        if self.move_id:
            self.texto = self._texto_sugerido(self.partner_id, self.move_id)

    # ------------------------------------------------------------------
    # Enviar
    # ------------------------------------------------------------------

    def _factura_en_pdf(self):
        """El adjunto con el PDF de la factura (de este cliente, publicada y que quien envía puede ver)."""
        self.ensure_one()
        move = self.move_id
        if not move:
            return self.env['ir.attachment']
        move.check_access('read')
        if move.state != 'posted' or move.move_type not in TIPOS_DE_FACTURA:
            raise UserError(self.env._('Solo se envían facturas o notas de crédito de cliente ya publicadas.'))
        if move.commercial_partner_id != self.partner_id.commercial_partner_id:
            raise UserError(self.env._('Esa factura no es de %s.', self.partner_id.display_name))
        pdf, nombre = move.sudo()._dcasa_pdf_factura()
        # Sin dueño todavía: la conversación lo adopta al enviarlo (lo crea quien envía).
        return self.env['ir.attachment'].create({
            'name': nombre, 'raw': pdf, 'mimetype': 'application/pdf', 'public': False})

    def action_enviar(self):
        self.ensure_one()
        self.env['dcasa.conversacion']._exigir_vendedora()
        texto = (self.texto or '').strip()
        if len(texto) > MAX_TEXTO:
            raise UserError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_TEXTO))
        if not texto and not self.move_id:
            raise UserError(self.env._('Escribe un mensaje o escoge una factura.'))
        # Se vuelve a mirar: entre abrir y enviar pudo cambiar (el QR se cayó, la ventana cerró).
        rutas = self._rutas(self.partner_id, self.move_id)
        if not self.canal:
            raise UserError(self.env._(
                'No hay por dónde mandarlo por WhatsApp ahora. %(qr)s %(oficial)s Envíala por correo.',
                qr=rutas['qr_motivo'], oficial=rutas['oficial_motivo']))
        if not rutas[f'{self.canal}_ok']:
            raise UserError(rutas[f'{self.canal}_motivo'])
        adjunto = self._factura_en_pdf()
        Conversacion = self.env['dcasa.conversacion']
        if self.move_id:   # su factura: cuenta para el ritmo del QR, pero en un chat vivo no espera
            Conversacion = Conversacion.with_context(**RQ.con_material())
        oficial = Conversacion.browse(rutas['oficial_conversacion_id'])
        if self.canal == 'qr':
            resultado = Conversacion._dcasa_iniciar_en_qr(
                self.partner_id, texto, 'factura' if self.move_id else 'manual', origen=oficial or None,
                adjuntos=adjunto or None)
            conv = Conversacion.browse(resultado['conversacion_id'])
        else:
            conv = oficial
            if adjunto:
                adjunto.write({'res_model': conv._name, 'res_id': conv.id})
            Conversacion.enviar_respuesta(conv.id, texto, adjunto.ids or None)
        if self.move_id:
            self.move_id.sudo().message_post(
                body=self.env._('Enviada por %(canal)s por %(quien)s.',
                                canal=dict(CANALES_DE_ENVIO)[self.canal], quien=self.env.user.name),
                subtype_xmlid='mail.mt_note')
        return conv._accion_abrir_en_panel()
