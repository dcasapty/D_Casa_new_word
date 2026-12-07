"""Lo que Sofía propone y una persona aprueba (o descarta). Un libro: lo resuelto no se borra ni se edita por RPC.

* Cada propuesta tiene una ``clave`` («escribir:lead:12»): mientras está pendiente no se repite, y una nueva revisión la
  pone al día en vez de crear otra. Lo que alguien descartó no vuelve en unos días (Ajustes de Juan › Sofía).
* ``usuario_id`` es para quién es: cada vendedora ve SOLO las suyas (regla de registro); Gerencia las ve todas, y las
  de repartir (``solo_gerencia``) solo Gerencia.
* Nadie la escribe por RPC (el ACL es de solo lectura): la crean y la resuelven los métodos de ``dcasa.sofia``, que
  comprueban el grupo y el permiso ANTES de tocar nada.
"""
from odoo import fields, models
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM

from . import reglas as R

TIPOS = [
    ('contestar', 'Contestarle'),
    ('vence', 'Su cotización vence'),
    ('escribir', 'Escribirle'),
    ('llamar', 'Llamarlo'),
    ('seguir_qr', 'Seguir por WhatsApp de seguimiento'),   # pasadas las 24 horas de Meta (decisión del 2026-12-02)
    ('pedir_datos', 'Pedir sus datos'),
    ('guardar_correo', 'Guardar su correo'),   # ya no se propone (lo reemplazó «Guardar sus datos»): historial
    ('guardar_datos', 'Guardar sus datos'),
    ('asignar', 'Darle una vendedora'),
    ('sincronizar', 'Poner a su vendedora en la oportunidad'),
    # La Zona de Ataque (2026-12-06): el pase al caso lo hace Sofía sola y queda ya aplicado en su historial.
    ('pasar_za', 'Pasar a la Zona de Ataque'),
]
NOMBRE_TIPO = dict(TIPOS)
# Cómo se agrupan en la pantalla.
GRUPO_DEL_TIPO = {
    'contestar': 'escribir', 'escribir': 'escribir', 'vence': 'mantener', 'llamar': 'mantener', 'seguir_qr': 'mantener',
    'pedir_datos': 'datos', 'guardar_datos': 'datos',
    'asignar': 'repartir', 'sincronizar': 'repartir', 'pasar_za': 'mantener',
}
SOLO_GERENCIA = frozenset({'asignar', 'sincronizar'})
CON_MENSAJE = frozenset({'vence', 'escribir', 'pedir_datos', 'seguir_qr'})
# Los que redacta la IA (``redaccion_propuesta.py``): «pedir datos» se queda con su plantilla, que pide campos exactos.
TIPOS_CON_IA = CON_MENSAJE - {'pedir_datos'}
# Lo que se puede hacer con cada tipo (además de descartar). Un tipo que ya no se propone («guardar_correo») no
# tiene acciones: si quedó alguna pendiente, solo se descarta, y la próxima revisión la deja «ya no hacía falta».
ACCIONES = {
    'contestar': ('chat',),
    'vence': ('chat', 'enviar', 'tarea'),
    'escribir': ('chat', 'enviar', 'tarea'),
    'pedir_datos': ('chat', 'enviar'),
    'llamar': ('tarea',),
    # Le escribe primero por el WhatsApp de seguimiento (el número del QR) y abre ese chat; o una tarea, si se prefiere.
    'seguir_qr': ('seguir_qr', 'tarea'),
    'guardar_datos': ('responder', 'guardar'),   # «Guardar y responderle» / «Solo guardar»
    'asignar': ('asignar',),
    'sincronizar': ('asignar',),
    'pasar_za': (),   # ya queda aplicada (o descartada, con su porqué): no hay nada que aprobar
}
# De quién es la propuesta: de las vendedoras («ventas») o de la persona de la Zona de Ataque («ataque»).
COLAS = [('ventas', 'Ventas'), ('ataque', 'Zona de Ataque')]
ESTADOS = [
    ('pendiente', 'Pendiente'),
    ('aplicada', 'Aprobada'),
    ('descartada', 'Descartada'),
    ('vencida', 'Ya no hacía falta'),
]


class SofiaPropuesta(models.Model):
    _name = 'dcasa.sofia.propuesta'
    _description = 'Propuesta de Sofía (CRM)'
    _order = 'prioridad desc, temperatura desc nulls last, id'
    _rec_name = 'titulo'

    clave = fields.Char(required=True, index=True, readonly=True)
    tipo = fields.Selection(TIPOS, 'Qué propone', required=True, readonly=True, index=True)
    estado = fields.Selection(ESTADOS, default='pendiente', required=True, readonly=True, index=True)
    prioridad = fields.Integer('Prioridad', readonly=True, help='3 = hoy sin falta, 2 = hoy, 1 = cuando puedas.')
    usuario_id = fields.Many2one('res.users', 'Para', readonly=True, index=True, ondelete='set null')
    cola = fields.Selection(COLAS, 'Cola', default='ventas', required=True, readonly=True, index=True,
                            help='«Zona de Ataque»: la ve la persona de la Zona y la vendedora no (Sofía la deja '
                                 'ahí cuando el cliente ya pasó a la Zona).')
    solo_gerencia = fields.Boolean('Solo Gerencia', readonly=True)
    lead_id = fields.Many2one('crm.lead', 'Oportunidad', readonly=True, index='btree_not_null', ondelete='cascade')
    conversacion_id = fields.Many2one('dcasa.conversacion', 'Conversación', readonly=True, index='btree_not_null',
                                      ondelete='cascade')
    partner_id = fields.Many2one('res.partner', 'Cliente', readonly=True, index='btree_not_null', ondelete='cascade')
    orden_id = fields.Many2one('sale.order', 'Cotización', readonly=True, ondelete='cascade')
    destino_id = fields.Many2one('res.users', 'Dársela a', readonly=True, ondelete='cascade')
    temperatura = fields.Selection(CRM.TEMPERATURAS, 'Temperatura', readonly=True)
    titulo = fields.Char('Propuesta', readonly=True)
    motivo = fields.Char('Por qué', readonly=True)
    plantilla = fields.Char('Plantilla', readonly=True)
    pide_datos = fields.Boolean('Pide sus datos', readonly=True,
                                help='El mensaje le pide su nombre y apellido o su correo (campaña de datos).')
    datos = fields.Json('Datos', readonly=True)
    corrida_id = fields.Many2one('dcasa.sofia.corrida', 'Revisión', readonly=True, ondelete='set null')
    resuelta_por = fields.Many2one('res.users', 'Resuelta por', readonly=True, ondelete='set null')
    resuelta_en = fields.Datetime('Resuelta el', readonly=True, index='btree_not_null')
    resultado = fields.Char('Qué pasó', readonly=True)
    accion = fields.Char('Cómo se aprobó', readonly=True,
                         help='chat (abrió el chat con el mensaje), enviar, tarea, guardar, asignar, seguir_qr '
                              '(le escribió por el WhatsApp de seguimiento) o pasar_za (Sofía lo pasó sola a la Zona).')

    _clave_pendiente_unica = models.UniqueIndex(
        "(clave) WHERE estado = 'pendiente'", 'Sofía ya tiene esa propuesta pendiente.')

    def _resolver(self, estado, resultado, usuario=None, accion=None):
        """La deja aprobada, descartada o vencida (con sudo: quien llama ya comprobó el permiso)."""
        self.sudo().write({'estado': estado, 'resultado': (resultado or '')[:300], 'resuelta_en': fields.Datetime.now(),
                           'resuelta_por': usuario.id if usuario else False, 'accion': accion or False})

    def _prioridad_nombre(self):
        return dict((int(k), v) for k, v in R.PRIORIDADES).get(self.prioridad, '')
