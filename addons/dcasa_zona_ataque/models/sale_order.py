"""La venta atribuida a la Zona de Ataque (la medición, después, lee de aquí), el origen «Zona de Ataque» de las
cotizaciones que arma su agente y el freno de cancelar con un comprobante de pago por validar."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from .reglas import GRUPOS_DE_LA_ZONA

# El texto que ``cotizar`` pone en «Documento de origen» al armar la cotización (antes de que existiera la marca).
ORIGEN_DE_LA_COTIZACION = 'Zona de Ataque'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA,
        help='La venta que la Zona de Ataque cerró o en la que intervino. Lo marca el sistema, nunca a mano.')
    # Aparte del caso, porque el caso también se anota en pedidos que ya existían (la tienda los armó y la Zona los
    # cerró): esos conservan su origen. Esta marca la pone solo ``cotizar`` al CREAR la cotización.
    dcasa_za_armada = fields.Boolean(
        'La armó la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        help='La cotización la armó el agente de la Zona de Ataque con «cotizar». Por eso su origen es «Zona de '
             'Ataque» y no sale en las cotizaciones de la tienda. Lo marca el sistema, nunca a mano. Duplicarla no '
             'copia la marca.')

    @api.depends('dcasa_za_armada')
    def _compute_dcasa_origen(self):
        """«Zona de Ataque» para lo que armó su agente, salvo que sea del chatbot o de la web (esos orígenes mandan).
        Quien la cotiza sigue siendo la vendedora de la Zona (``user_id``): solo cambia de dónde salió."""
        super()._compute_dcasa_origen()
        for orden in self:
            if orden.dcasa_origen == 'vendedora' and orden.dcasa_za_armada:
                orden.dcasa_origen = 'zona'

    @api.model
    def _dcasa_marcar_origen_zona(self):
        """Al instalar o actualizar: las cotizaciones que la Zona armó antes de que existiera este origen (salían con
        «Vendedora» y caían en el panel de la tienda) pasan a «Zona de Ataque», y sus facturas con ellas.

        Se reconocen por el caso de la Zona y por el texto que ``cotizar`` les puso en «Documento de origen». Un pedido
        de la tienda que la Zona solo cerró lleva el caso pero otro origen: no se toca."""
        ordenes = self.sudo().with_context(active_test=False).search([
            ('dcasa_za_caso_id', '!=', False), ('origin', '=', ORIGEN_DE_LA_COTIZACION),
            ('dcasa_za_armada', '=', False)])
        if ordenes:
            # El origen y el de sus facturas se recalculan solos al cambiar la marca.
            ordenes.write({'dcasa_za_armada': True})

    # ------------------------------------------------------------------
    # Un pedido con un comprobante por validar no se cancela (auditoría Baby Caleb, 2026-12-10, punto 2)
    # ------------------------------------------------------------------

    def _dcasa_comprobantes_por_validar(self):
        """Los comprobantes de pago que el cliente mandó a Caja y que Caja todavía no valida ni rechaza, de estos
        pedidos. Con sudo: solo se lee si existen, nada de su contenido."""
        return self.env['dcasa.za.comprobante'].sudo().search([
            ('orden_id', 'in', self.ids), ('estado', '=', 'pendiente')])

    def _action_cancel(self):
        """Cancelar un pedido deja el comprobante pegado a un pedido cancelado: Caja ya no puede validarlo («todavía no
        tiene factura») y el pago del cliente queda sin dueño. Por eso no se cancela hasta que Caja lo valida o lo
        rechaza. Es el paso común de todos los caminos (el botón, Brian, el portal y los cron), así que ninguno lo
        salta; el comprobante nunca se borra."""
        pendientes = self._dcasa_comprobantes_por_validar()
        if pendientes:
            raise UserError(self.env._(
                'No se puede cancelar %(pedidos)s: el cliente mandó un comprobante de pago y todavía está por validar '
                'en Caja. Primero que Caja lo valide o lo rechace (Facturación › Clientes › Comprobantes de la '
                'Zona); el comprobante no se pierde. Después ya se puede cancelar.',
                pedidos=', '.join(pendientes.orden_id.mapped('name'))))
        return super()._action_cancel()

    @api.model
    def _dcasa_dominio_vencidas(self):
        """Las cotizaciones del chatbot y de la web que vencen solas no incluyen las que tienen un comprobante por
        validar: ni se intentan (así el registro no se llena de un error cada vez que corre el cron)."""
        dominio = super()._dcasa_dominio_vencidas()
        con_comprobante = self.env['dcasa.za.comprobante'].sudo().search([('estado', '=', 'pendiente')]).orden_id
        if con_comprobante:
            dominio.append(('id', 'not in', con_comprobante.ids))
        return dominio

    def _dcasa_apartado_en_pausa(self):
        """Un comprobante por validar pone el apartado en pausa: el barrido de la noche no lo anula, y conserva su fecha
        (si Caja lo rechaza, el apartado vuelve a vencer en su día)."""
        if super()._dcasa_apartado_en_pausa():
            return True
        return bool(self._dcasa_comprobantes_por_validar())

    # ------------------------------------------------------------------
    # «Web: pago pendiente»: la Zona también se entera (pedido de la dueña, 2026-12-11)
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_destinatarios_pago_web(self):
        """Cuando la tienda confirma sola una compra web sin pago (``website_dcasa``), el aviso va a Caja y Gerencia y
        también a las personas de la Zona de Ataque (no a los agentes de IA): ellas son quienes le escriben al cliente
        para que pague. Solo se suma gente al aviso; no se cobra ni se valida nada."""
        personas = super()._dcasa_destinatarios_pago_web()
        grupo = self.env.ref('dcasa_zona_ataque.group_za_persona', raise_if_not_found=False)
        if grupo:
            zona = self.env['res.users'].sudo().search([
                ('share', '=', False), ('active', '=', True), ('all_group_ids', 'in', grupo.ids)])
            personas |= zona.filtered(lambda u: not u._is_superuser() and not u._brian_es_agente())
        return personas
