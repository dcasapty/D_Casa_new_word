"""El cliente propio de la Zona: el que la persona consigue por su cuenta (docs/ZONA_DE_ATAQUE.md).

La persona de la Zona registra con su celular al cliente que consiguió ella (``za_registrar_cliente``): se crea (o se
reutiliza, por su celular) la ficha, se marca «Cliente de la Zona» (un campo que ven solo la Zona y Gerencia: las
vendedoras no), se abre su caso con origen «lo consiguió por su cuenta» y en la ruta del cliente queda ese hito,
distinto de «hizo todo el recorrido» (llegó por Juan, pasó a una vendedora, se venció la ventana). De ahí en adelante
es un caso como los demás: el primer mensaje sale por ``_za_enviar`` con todos los frenos.

Lo que NO se registra (y dice por qué): un celular que no es un celular, el de alguien del equipo, el de quien pidió
que no le escribamos, el de una ficha archivada, el de quien ya está en la cola, y el de quien ahora mismo está
hablando con Juan o con una vendedora por el WhatsApp oficial (la ventana de 24 horas está abierta): ese cliente ya
tiene quien lo atienda. Un agente de IA no registra clientes: lo hace la persona (así la Zona nunca le escribe a un
número que nadie respalda).

Tampoco se registra a quien YA es de otra vendedora o ya es cliente (``_za_historial_de_la_ficha``): con una cotización
o un pedido abierto, una factura por cobrar, una compra anterior (el mismo criterio de «ya compró» de los
seguimientos de Juan) o un chat activo con una vendedora. Si se registrara, su venta (que ya venía en camino) se le
atribuiría a la Zona y le daría comisión de más. Solo Gerencia puede hacerlo, escribiendo el motivo: queda en el
libro del caso.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.addons.dcasa_conversaciones.models import celulares
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.exceptions import UserError
from odoo.fields import Domain

from . import reglas as R
from .ajustes import es_gerencia, es_persona
from .caso_api import MAX_NOTA
from .conversacion import MOTIVO_ZONA

MAX_NOMBRE = 100
MAX_CELULAR = 40


class ResPartnerZona(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner', 'dcasa.za.protegido']
    _za_protegidos = ('dcasa_za_cliente_propio',)

    dcasa_za_cliente_propio = fields.Boolean(
        'Cliente de la Zona', copy=False, readonly=True, groups=R.GRUPOS_DE_LA_ZONA,
        help='Lo registró la persona de la Zona: es un cliente que consiguió ella por su cuenta. Solo lo ven la Zona y '
             'Gerencia; las vendedoras no.')


class ZaCasoClientePropio(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def za_registrar_cliente(self, celular, nombre=None, nota=None, motivo=None):
        """Registra con su celular a un cliente que la persona consiguió por su cuenta y lo deja en la cola.

        Crea la ficha (o reutiliza la que ya tiene ese celular: nunca la duplica), la marca «Cliente de la Zona»,
        abre el caso con origen «lo consiguió por su cuenta» y deja el hito en la ruta del cliente. Devuelve
        ``{ok, ficha_nueva, caso_id, caso}`` con la tarjeta del caso. Solo la persona de la Zona y Gerencia.

        No registra a quien ya tiene una cotización o un pedido abierto, una factura por cobrar, una compra o un chat
        activo con una vendedora (la venta no sería de la Zona). Gerencia puede hacerlo con un ``motivo`` escrito, que
        queda en el libro."""
        usuario = self._za_quien(permitir_agente=False)
        if not isinstance(celular, str) or not celular.strip() or len(celular) > MAX_CELULAR:
            raise UserError(self.env._('Escribe el celular del cliente.'))
        for texto, etiqueta in ((nombre, 'nombre'), (nota, 'nota'), (motivo, 'motivo')):
            if texto is not None and not isinstance(texto, str):
                raise UserError(self.env._('El %s tiene que ser texto.', etiqueta))
        nombre = ' '.join((nombre or '').split())[:MAX_NOMBRE]
        nota = ' '.join((nota or '').split())[:MAX_NOTA]
        motivo = ' '.join((motivo or '').split())[:MAX_NOTA]
        llave = claves.llave_telefono(celular)   # «pa:60261919» (Panamá, escrito como sea) o «intl:13055551234»
        if not llave:
            raise UserError(self.env._('Ese celular no está bien escrito. Escríbelo como 6026-1919 o +507 6026-1919.'))
        tipo, _separador, valor = llave.partition(':')
        celular = celulares.para_mostrar(tipo, valor)   # «+507 6026-1919»
        Partner = self.env['res.partner'].sudo()
        ficha = Partner._dcasa_conv_buscar(celular)
        excepciones = self._za_validar_ficha_propia(ficha, usuario, motivo) if ficha else []
        # (una sola transacción: si algo de aquí abajo falla, no queda ni la ficha ni el caso)
        nueva = not ficha
        if nueva:
            ficha = Partner.with_context(mail_create_nolog=True, mail_create_nosubscribe=True,
                                         tracking_disable=True).create({
                'name': nombre or Partner._dcasa_conv_nombre_provisional(Q.CANAL_QR, Q.celular_e164(celular), celular),
                'phone': celular, 'dcasa_creado_por': 'zona'})
        ficha.write({'dcasa_za_cliente_propio': True})
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        caso = self.env['dcasa.za.caso']._abrir(
            ficha, 'propio', texto=nota or self.env._('La persona de la Zona lo consiguió por su cuenta.'),
            ingreso_por='persona' if es_persona(usuario) else 'gerencia', origen='propio', usuario=usuario,
            canal=canal, persona=usuario if es_persona(usuario) else None)
        self.env['dcasa.za.ruta']._anotar(ficha, 'consiguio_propio', fields.Datetime.now(), caso, usuario,
                                          detalle=nota or None)
        if excepciones:   # Gerencia lo registró aunque ya tenía historial: queda dicho por qué
            self.env['dcasa.za.evento']._anotar(
                caso, 'nota', canal, self.env._('Gerencia lo registró como cliente propio aunque %(razones)s. Motivo: '
                                                '%(motivo)s', razones='; '.join(excepciones), motivo=motivo),
                usuario, datos={'excepcion': excepciones, 'motivo': motivo})
        return {'ok': True, 'ficha_nueva': nueva, 'caso_id': caso.id, 'caso': self.za_tarjeta(caso.id)}

    @api.model
    def _za_validar_ficha_propia(self, ficha, usuario=None, motivo=None):
        """Por qué NO se puede registrar a esta ficha como cliente propio (``UserError`` claro). Devuelve las razones de
        su historial que Gerencia pasó por alto con su ``motivo`` (vacío si no había ninguna)."""
        ficha = ficha.sudo()
        nombre = ficha.display_name
        if ficha in ficha._dcasa_contactos_del_equipo():
            raise UserError(self.env._('Ese celular es de alguien del equipo de D\'CASA: no se registra como cliente.'))
        if not ficha.active:
            raise UserError(self.env._('La ficha de %s está archivada: pídele a Gerencia que la reactive.', nombre))
        if ficha.dcasa_no_contactar:
            raise UserError(self.env._('%s pidió que no le escribamos.', nombre))
        Conversacion = self.env['dcasa.conversacion']
        abierto = Conversacion._za_caso_del_cliente(ficha)
        if abierto:
            raise UserError(self.env._('%(nombre)s ya está en la cola de la Zona (lo atiende %(persona)s).',
                                       nombre=nombre, persona=abierto.persona_id.name or self.env._('nadie todavía')))
        ahora = fields.Datetime.now()
        activos = Conversacion.sudo().search([('partner_id', 'in', (ficha | ficha.commercial_partner_id).ids),
                                              ('canal', 'in', sorted(Q.CANALES_CON_VENTANA))])
        if any(Q.ventana_abierta(c.canal, c.ultimo_mensaje_cliente, ahora) for c in activos):
            raise UserError(self.env._(
                '%s está hablando ahora con Juan o con una vendedora por el WhatsApp oficial: ya tiene quien lo '
                'atienda. Si no te contesta en un día, Sofía lo pasa sola a la Zona.', nombre))
        razones = self._za_historial_de_la_ficha(ficha)
        if not razones:
            return []
        usuario = usuario or self.env.user
        if es_gerencia(usuario) and motivo:
            return razones
        if es_gerencia(usuario):
            raise UserError(self.env._(
                '%(nombre)s %(razones)s. Si lo registras, su venta se le atribuiría a la Zona sin ser suya. Si de '
                'verdad es un cliente de la Zona, escribe el motivo y se registra.', nombre=nombre,
                razones='; '.join(razones)))
        raise UserError(self.env._(
            '%(nombre)s %(razones)s: no se registra como cliente propio, porque su venta no sería de la Zona. Si de '
            'verdad lo consiguió la Zona, pídele a Gerencia que lo registre con su motivo.', nombre=nombre,
            razones='; '.join(razones)))

    @api.model
    def _za_historial_de_la_ficha(self, ficha):
        """Lo que ya hace de esta ficha el cliente de otra vendedora o un cliente que ya compró, en frases cortas:
        una cotización o un pedido abierto, una factura por cobrar, una compra anterior (el criterio de «ya compró» de
        los seguimientos de Juan: una factura pagada, ``_dcasa_conv_ya_compro``) y un chat activo con una vendedora.
        Vacío si la ficha no tiene nada de eso."""
        ficha = ficha.sudo()
        raiz = ficha.commercial_partner_id
        familia = ficha | raiz
        razones = []
        Orden = self.env['sale.order'].sudo()
        hoy = self.env['dcasa.reparto']._hoy()
        suyas = Domain('partner_id', 'child_of', raiz.ids)
        abiertas = Orden.search(suyas & (
            (Domain('state', 'in', ('draft', 'sent')) & Domain('locked', '=', False) & Domain('amount_total', '>', 0)
             & (Domain('validity_date', '=', False) | Domain('validity_date', '>=', hoy)))
            | (Domain('state', '=', 'sale') & Domain('invoice_status', '=', 'to invoice'))), limit=3)
        if abiertas:
            razones.append(self.env._('tiene una cotización o un pedido abierto (%s)',
                                      ', '.join(abiertas.mapped('name'))))
        por_cobrar = self.env['account.move'].sudo().search_count([
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')), ('commercial_partner_id', '=', raiz.id)], limit=1)
        if por_cobrar:
            razones.append(self.env._('tiene una factura por cobrar'))
        if ficha._dcasa_conv_ya_compro():
            razones.append(self.env._('ya compró en D\'CASA'))
        ahora = fields.Datetime.now()
        chats = self.env['dcasa.conversacion'].sudo().search(
            [('partner_id', 'in', familia.ids), ('estado', '=', 'humano')])
        if any(not chat._controla_bot(ahora) for chat in chats):
            razones.append(self.env._('tiene un chat activo con una vendedora'))
        return razones


class DcasaConversacionClientePropio(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def _dcasa_base_legal(self, partner, origen, motivo):
        """Por qué se le pudo escribir (queda en el libro de primeros mensajes): para un cliente propio, quién lo
        registró; para uno de la web sin chat, que dejó su teléfono en el sitio."""
        if motivo == MOTIVO_ZONA and not (origen and origen.ultimo_mensaje_cliente):
            caso = self._za_caso_del_cliente(partner)
            if caso and caso.origen == 'propio':
                return self.env._('La persona de la Zona lo registró como cliente propio: %(persona)s, el %(fecha)s.',
                                  persona=caso.persona_id.name or self.env._('la Zona'),
                                  fecha=fields.Date.to_string(caso.pasado_en.date()))
            if caso and not caso.conversacion_oficial_id:
                return self.env._('Dejó su teléfono en el sitio web de D\'CASA (formulario, carrito o apartado).')
        return super()._dcasa_base_legal(partner, origen, motivo)

