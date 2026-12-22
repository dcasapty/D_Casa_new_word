"""El envío masivo de la Zona de Ataque: la lista que arma Sofía cada mañana y que la persona aprueba ella sola.

Sofía arma, en la corrida de la mañana (``dcasa_sofia/models/manana.py``), un lote en BORRADOR por cada persona de la
Zona con los casos de su cola que tocan hoy (ver ``_armar``): clientes a los que nadie les ha escrito todavía, a los
que se les puede escribir ahora por el QR (frenos del servidor: «No contactar», «un solo intento», el botón rojo, el
QR conectado), sin repetir a quien ya salió o a quien la persona quitó hoy. Cada renglón (``dcasa.za.lote.linea``)
trae el mensaje YA armado, el que se ve en la vista previa y el que sale: nace con el texto de la plantilla (con el
nombre y el producto del cliente: rápido y garantizado) y un segundo paso (``lote_redaccion.py``, un cron corto) lo
reemplaza por el que REDACTA LA IA leyendo la conversación de ese cliente. La plantilla queda de respaldo. El renglón
dice quién lo escribió (``texto_de``: la IA, la plantilla de respaldo o la persona, si lo editó).

NADA sale hasta que la persona lo aprueba (``za_lote_aprobar``): el envío pasa por ``_za_enviar`` del núcleo, o sea, con
todos los frenos y la guardia de salida, nunca por un camino nuevo, y respeta el límite por hora de los Ajustes (lo que
no cabe queda programado y cada renglón dice cuándo sale).

Medición del lote (``za_lote_resultados``): por cada renglón se lee, sin guardar nada, si el mensaje salió, si el
cliente contestó (el libro de la Zona), si pidió que no le escribamos y si compró (el hito «Compró» de la ruta del
cliente, que escribe la medición). Así un lote dice cuántos contestaron, cuántos compraron y cuántos se dieron de baja.
"""
import logging

from psycopg2.errors import UniqueViolation

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_sofia.models import redaccion as RR_IA
from odoo.addons.dcasa_sofia.models import reglas as RS

from . import plantilla as P

_logger = logging.getLogger(__name__)

ESTADOS_DEL_LOTE = [('borrador', 'Borrador: la persona lo revisa'), ('aprobado', 'Aprobado'),
                    ('descartado', 'Descartado')]
ESTADOS_DE_LINEA = [
    ('borrador', 'Por aprobar'), ('pendiente', 'Aprobada: falta enviarla'), ('programada', 'Programada'),
    ('enviada', 'Enviada'), ('quitada', 'La quitó la persona'), ('saltada', 'Se saltó'),
]
ESTADOS_SIN_ENVIAR = ('borrador', 'pendiente')
# Lo que «ocupa» al cliente: ya está en una lista que espera, ya salió o va a salir.
ESTADOS_QUE_OCUPAN = ('borrador', 'pendiente', 'programada', 'enviada')
ORIGENES_DEL_LOTE = [('sofia', 'Lo armó Sofía'), ('persona', 'Lo pidió la persona')]
# Quién escribió el mensaje de un renglón (la etiqueta discreta de la vista previa).
TEXTOS_DE = [('plantilla', 'Plantilla de respaldo'), ('ia', 'Escrito por IA'), ('persona', 'Lo editaste tú')]
# Límites del algoritmo (no son cifras de negocio): una lista no crece sin fin y una aprobación no se come la petición.
# Decisión del dueño (2026-12-18): el envío masivo diario («Lote por aprobar») queda APAGADO por completo. Se vuelve a
# encender solo poniendo este parámetro del sistema en «1» (Ajustes › Técnico › Parámetros del sistema).
PARAM_ENVIO_MASIVO = 'dcasa_zona_ataque.envio_masivo_encendido'
MAX_LINEAS_POR_LOTE = 300
# Ya no es un tope (2026-12-21): el envío masivo mira TODOS los casos nuevos sin escribir (filtrados en la base), no los
# 3,000 más nuevos. Pasado este número solo queda un aviso en el log.
MAX_CASOS_A_MIRAR = 3000
CASOS_POR_TANDA_DE_REVISION = 50


class ZaLote(models.Model):
    _name = 'dcasa.za.lote'
    _description = 'Envío masivo de la Zona de Ataque'
    _order = 'id desc'

    name = fields.Char('Envío', compute='_compute_name', store=True)
    fecha = fields.Date('Día (hora de Panamá)', required=True, readonly=True, index=True)
    persona_id = fields.Many2one('res.users', 'Persona de la Zona', readonly=True, index='btree_not_null',
                                 ondelete='set null', help='A quién le toca aprobar esta lista.')
    origen = fields.Selection(ORIGENES_DEL_LOTE, 'Quién lo armó', required=True, readonly=True, default='sofia')
    estado = fields.Selection(ESTADOS_DEL_LOTE, 'Estado', required=True, readonly=True, default='borrador', index=True)
    corrida_id = fields.Many2one('dcasa.sofia.corrida', 'Revisión de Sofía', readonly=True, ondelete='set null')
    aprobado_por = fields.Many2one('res.users', 'Lo aprobó', readonly=True, ondelete='set null')
    aprobado_en = fields.Datetime('Aprobado el', readonly=True)
    linea_ids = fields.One2many('dcasa.za.lote.linea', 'lote_id', 'Clientes', readonly=True)

    # Una sola lista en borrador por persona y por día: Sofía y el botón «Armar» la completan, no la repiten.
    _un_borrador_por_persona_y_dia = models.UniqueIndex(
        "(persona_id, fecha) WHERE estado = 'borrador'", 'Esa persona ya tiene la lista de hoy en borrador.')

    @api.depends('fecha', 'persona_id.name')
    def _compute_name(self):
        for lote in self:
            fecha = lote.fecha.strftime('%d/%m/%Y') if lote.fecha else ''
            lote.name = self.env._('Envío masivo del %(fecha)s · %(persona)s', fecha=fecha,
                                   persona=lote.persona_id.name or self.env._('sin persona'))

    # ------------------------------------------------------------------
    # Armar la lista (Sofía, cada mañana; o la persona, a pedido)
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _hoy(self):
        return H.a_local(fields.Datetime.now(), self.env['dcasa.juan.ajustes'].obtener().horario()).date()

    @api.private
    @api.model
    def _armar(self, persona=None, origen='sofia', corrida=None):
        """Arma (o completa) la lista de hoy. ``persona``: solo los casos de esa persona (y los que no tienen). Devuelve
        los lotes que armó o completó (puede ser ninguno: sin personas, la Zona pausada o nadie a quien escribir).

        Un cliente entra si su caso está abierto y NADIE le ha escrito todavía, no lo tiene tomado otra persona, no está
        ya en una lista que espera ni salió, no lo quitaron hoy, y los frenos del QR dicen que se le puede escribir
        ahora. Los más importantes primero (la puntuación de la cola)."""
        za = self.env['dcasa.za.ajustes'].obtener()
        if not za.hay_personas() or za.pausada:
            return self.browse()
        Caso = self.env['dcasa.za.caso'].sudo()
        Linea = self.env['dcasa.za.lote.linea'].sudo()
        ajustes_juan = self.env['dcasa.juan.ajustes'].obtener()
        ahora = fields.Datetime.now()
        hoy = self._hoy()
        abiertos = Caso.search([('abierto', '=', True), ('etapa', '=', 'nuevo'), ('contactado_en', '=', False),
                                ('espera_persona', '=', False)])
        if len(abiertos) > MAX_CASOS_A_MIRAR:
            _logger.warning('Zona de Ataque: el envío masivo mira %s casos (más de %s): se está poniendo lento.',
                            len(abiertos), MAX_CASOS_A_MIRAR)
        ocupados = set(Linea.search([
            ('caso_id', 'in', abiertos.ids), '|', ('estado', 'in', ESTADOS_QUE_OCUPAN),
            '&', ('estado', 'in', ('quitada', 'saltada')), ('lote_id.fecha', '=', hoy)]).caso_id.ids)
        personas = self.env['res.users']._za_personas()
        candidatos = abiertos.filtered(
            lambda c: c.id not in ocupados and not (c.reclamado_por and c.reclamado_hasta and c.reclamado_hasta > ahora)
            and (not persona or c.persona_id == persona or not c.persona_id))
        candidatos = candidatos.sorted(key=lambda c: (-c.puntuacion, c.pasado_en or ahora, c.id))
        elegidos = self.env['dcasa.za.caso'].sudo()
        for inicio in range(0, len(candidatos), CASOS_POR_TANDA_DE_REVISION):
            tanda = candidatos[inicio:inicio + CASOS_POR_TANDA_DE_REVISION]
            contacto = tanda._estado_de_contacto(ajustes_juan, ahora)
            elegidos |= tanda.filtered(lambda c, contacto=contacto: contacto[c.id][0])
            if len(elegidos) >= MAX_LINEAS_POR_LOTE * max(len(personas), 1):
                break
        por_persona = {}
        for caso in elegidos:
            dueno = persona or (caso.persona_id if caso.persona_id in personas else Caso._persona_por_turno())
            por_persona.setdefault(dueno.id or False, []).append(caso.id)
        lotes = self.browse()
        textos = self.env['dcasa.za.plantilla']._textos()
        for persona_id, caso_ids in por_persona.items():
            lote = self.sudo().search([('persona_id', '=', persona_id), ('fecha', '=', hoy),
                                       ('estado', '=', 'borrador')], limit=1)
            lugar = MAX_LINEAS_POR_LOTE - len(lote.linea_ids)
            if lugar <= 0:
                continue
            filas = self._filas_para(Caso.browse(caso_ids[:lugar]), textos)
            if not filas:
                continue
            if not lote:
                try:
                    with self.env.cr.savepoint():
                        lote = self.sudo().create({'fecha': hoy, 'persona_id': persona_id, 'origen': origen,
                                                   'corrida_id': corrida.id if corrida else False})
                except UniqueViolation:   # otra petición armó la lista de hoy un instante antes: se completa esa
                    lote = self.sudo().search([('persona_id', '=', persona_id), ('fecha', '=', hoy),
                                               ('estado', '=', 'borrador')], limit=1)
            base = max(lote.linea_ids.mapped('secuencia') or [0])
            Linea.create([{**fila, 'lote_id': lote.id, 'secuencia': base + n}
                          for n, fila in enumerate(filas, start=1)])
            lotes |= lote
        return lotes

    @api.private
    @api.model
    def _filas_para(self, casos, textos):
        """Los renglones de ``casos`` con su mensaje ya armado (el nombre y el producto de cada cliente). Un caso sin
        mensaje posible (falta la plantilla) no entra. Una sola búsqueda de cotizaciones y de apartados para todos."""
        Plantilla = self.env['dcasa.za.plantilla']
        cotizaciones, apartados = casos._cotizaciones_abiertas(), casos._apartados()
        # Con la IA conectada, el segundo paso (el cron) los redacta; sin ella, la plantilla es el texto y se dice
        # por qué.
        con_ia, sin_ia = self.env['dcasa.sofia.redaccion']._ia_listo()
        filas = []
        for caso in casos:
            orden, apartado = cotizaciones.get(caso.id), apartados.get(caso.id)
            clave = Plantilla._clave_para(bool(orden), bool(apartado))
            valores = self._valores_de(caso, orden, apartado)
            texto = Plantilla._armar(clave, valores, textos)
            if not texto:
                _logger.warning('Zona de Ataque: no se pudo armar el mensaje del envío masivo del caso %s (%s).',
                                caso.id, clave)
                continue
            referencia = apartado or orden
            filas.append({'caso_id': caso.id, 'partner_id': caso.partner_id.id, 'plantilla': clave, 'texto': texto,
                          'orden_id': referencia.id if referencia else False, 'texto_de': 'plantilla',
                          'ia_pendiente': con_ia, 'ia_nota': '' if con_ia else RR_IA.nota_de(sin_ia)})
        return filas

    @api.private
    @api.model
    def _valores_de(self, caso, orden=None, apartado=None):
        """Los datos del mensaje de un cliente: su nombre de pila (si su ficha trae uno de verdad), quién escribe, lo
        que le interesó (su cotización, o lo que dijo en el chat) y lo de su cotización o apartado."""
        partner = caso.partner_id.sudo()
        base = apartado or orden
        nombres = [linea.product_id._dcasa_nombre_cliente() for linea in base.sudo().order_line
                   if not linea.display_type and linea.product_id] if base else []
        respaldo = ''
        oficial = caso.conversacion_oficial_id.sudo()
        if not nombres and oficial:
            respaldo = self.env['dcasa.sofia']._valores(partner, oficial, caso.lead_id.sudo() or None).get(
                'interes', '')
        # Firma una persona (el usuario de la Zona que atiende el caso, la firma de respaldo de los Ajustes o la
        # vendedora original) o, sin ninguna, «el equipo»: sin esto salía «soy el equipo de D'CASA de D'CASA»
        # (``caso.firma`` ya vale «el equipo de D'CASA» sin nadie).
        firma, firma_es_de_persona = caso._za_firma_de()
        return {
            'nombre': RS.primer_nombre(partner.name),
            'firma': P.firma_para_el_texto(firma if firma_es_de_persona else '', firma),
            'producto': P.producto_de(nombres, respaldo),
            'cotizacion': orden.name if orden else '',
            'apartado': apartado.name if apartado else '',
            'vence': apartado.dcasa_apartado_vence.strftime('%d/%m/%Y')
            if apartado and getattr(apartado, 'dcasa_apartado_vence', None) else '',
        }

    # ------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------

    def _conteos(self):
        """Cuántos renglones hay en cada estado."""
        self.ensure_one()
        cuentas = dict.fromkeys((clave for clave, _n in ESTADOS_DE_LINEA), 0)
        for linea in self.sudo().linea_ids:
            cuentas[linea.estado] += 1
        cuentas['total'] = sum(cuentas.values())
        return cuentas

    def _redaccion(self):
        """Quién escribió lo que todavía no sale y cuántos mensajes espera la IA: ``{por_ia, plantilla, persona,
        por_redactar, aviso}``. Si la persona aprueba antes de que la IA termine, esos salen con su plantilla."""
        self.ensure_one()
        sin_enviar = self.sudo().linea_ids.filtered(lambda lin: lin.estado in ESTADOS_SIN_ENVIAR)
        por_redactar = sin_enviar.filtered('ia_pendiente')
        cuentas = {'por_ia': len(sin_enviar.filtered(lambda lin: lin.texto_de == 'ia')),
                   'plantilla': len(sin_enviar.filtered(lambda lin: lin.texto_de == 'plantilla')),
                   'persona': len(sin_enviar.filtered(lambda lin: lin.texto_de == 'persona')),
                   'por_redactar': len(por_redactar), 'aviso': ''}
        if por_redactar:
            cuentas['aviso'] = self.env._(
                'La IA todavía está escribiendo %s mensajes. Si apruebas ahora, esos salen con el texto de respaldo '
                '(la plantilla).', len(por_redactar))
        return cuentas


class ZaLoteLinea(models.Model):
    _name = 'dcasa.za.lote.linea'
    _description = 'Un cliente del envío masivo'
    _order = 'lote_id desc, secuencia, id'
    _rec_name = 'partner_id'

    lote_id = fields.Many2one('dcasa.za.lote', 'Envío', required=True, readonly=True, index=True, ondelete='cascade')
    secuencia = fields.Integer('Orden', readonly=True, default=1)
    caso_id = fields.Many2one('dcasa.za.caso', 'Caso', required=True, readonly=True, index=True, ondelete='restrict')
    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    plantilla = fields.Selection(P.CLAVES, 'Mensaje', required=True, readonly=True)
    texto = fields.Text('Mensaje ya armado', required=True, readonly=True,
                        help='Lo que sale, con su nombre y su producto (a lo que se le agrega siempre la frase para '
                             'darse de baja).')
    orden_id = fields.Many2one('sale.order', 'Su cotización o apartado', readonly=True, ondelete='set null')
    texto_de = fields.Selection(TEXTOS_DE, 'Quién escribió el mensaje', required=True, readonly=True,
                                default='plantilla',
                                help='«Escrito por IA»: lo redactó Juan leyendo la conversación del cliente. '
                                     '«Plantilla de respaldo»: el texto de siempre con su nombre y su producto '
                                     '(la IA no estaba, no tenía qué leer o su texto no pasó la guardia). «Lo editaste '
                                     'tú»: lo cambió la persona.')
    ia_pendiente = fields.Boolean('Falta que la IA lo redacte', readonly=True, index=True)
    ia_nota = fields.Char('Por qué quedó la plantilla', readonly=True)
    ia_intentos = fields.Integer('Veces que se le pidió a la IA', readonly=True, default=0)
    ia_modelo = fields.Char('Modelo de IA', readonly=True)
    estado = fields.Selection(ESTADOS_DE_LINEA, 'Estado', required=True, readonly=True, default='borrador', index=True)
    motivo_salto = fields.Char('Por qué se saltó', readonly=True)
    sale_en = fields.Datetime('Sale el', readonly=True, help='Cuándo sale (vacío: salió al momento de aprobar).')
    hora_cupo = fields.Datetime('Hora del límite', readonly=True,
                                help='La hora de Panamá (su comienzo, en UTC) en la que gasta el límite por hora.')
    primer_contacto_id = fields.Many2one('dcasa.primer.contacto', 'Primer mensaje (libro)', readonly=True,
                                         ondelete='set null')
    # Lo que se mide, sin guardar nada (se lee de los libros).
    salio = fields.Boolean('El mensaje salió', compute='_compute_resultados')
    salio_en = fields.Datetime('Salió el', compute='_compute_resultados')
    respondio = fields.Boolean('Contestó', compute='_compute_resultados')
    respondio_en = fields.Datetime('Contestó el', compute='_compute_resultados')
    baja = fields.Boolean('Pidió que no le escribamos', compute='_compute_resultados')
    ventas = fields.Integer('Compras después del mensaje', compute='_compute_resultados',
                            help='Los hitos «Compró» de su ruta (``dcasa.za.ruta``) desde que le salió el mensaje.')

    _un_cliente_por_lista = models.Constraint('UNIQUE(lote_id, caso_id)', 'Ese cliente ya está en esta lista.')

    def _compute_resultados(self):
        resultados = self._calcular_resultados()
        for linea in self:
            datos = resultados[linea.id]
            linea.salio, linea.salio_en = datos['salio'], datos['salio_en']
            linea.respondio, linea.respondio_en = datos['respondio'], datos['respondio_en']
            linea.baja, linea.ventas = datos['baja'], datos['ventas']

    def _calcular_resultados(self):
        """``{linea.id: {salio, salio_en, respondio, respondio_en, baja, ventas}}`` con una búsqueda de cada libro para
        TODOS los renglones (no una por cliente)."""
        salida = {linea.id: {'salio': False, 'salio_en': False, 'respondio': False, 'respondio_en': False,
                             'baja': False, 'ventas': 0} for linea in self}
        lineas = self.sudo()
        con_asiento = lineas.filtered('primer_contacto_id')
        sale = {}
        if con_asiento:
            for mensaje in self.env['dcasa.mensaje'].sudo().search([
                    ('dcasa_primer_contacto_id', 'in', con_asiento.primer_contacto_id.ids), ('tipo', '=', 'mensaje'),
                    ('estado_envio', '=', 'enviado')], order='ts, id'):
                sale.setdefault(mensaje.dcasa_primer_contacto_id.id, mensaje.ts)
        salieron = lineas.filtered(lambda lin: sale.get(lin.primer_contacto_id.id))
        respuestas = {}
        for evento in self.env['dcasa.za.evento'].sudo().search([
                ('caso_id', 'in', salieron.caso_id.ids), ('tipo', '=', 'respuesta')], order='cuando, id'):
            respuestas.setdefault(evento.caso_id.id, []).append(evento.cuando)
        compras = {}
        for hito in self.env['dcasa.za.ruta'].sudo().search([
                ('partner_id', 'in', salieron.partner_id.ids), ('hito', '=', 'compro')], order='cuando, id'):
            compras.setdefault(hito.partner_id.id, []).append(hito.cuando)
        for linea in salieron:
            salio_en = sale[linea.primer_contacto_id.id]
            datos = salida[linea.id]
            datos.update({'salio': True, 'salio_en': salio_en})
            despues = [c for c in respuestas.get(linea.caso_id.id, ()) if c >= salio_en]
            if despues:
                datos.update({'respondio': True, 'respondio_en': despues[0]})
            datos['ventas'] = len([c for c in compras.get(linea.partner_id.id, ()) if c >= salio_en])
            datos['baja'] = bool(linea.partner_id.dcasa_no_contactar)
        return salida

    def _texto_final(self):
        """Lo que de verdad lee el cliente: el mensaje tal cual (desde 2026-12-10 ya no lleva la frase de baja)."""
        self.ensure_one()
        return (self.texto or '').strip()

    def _como_dict(self, plan=None, agente=False):
        """La fila de la vista previa. ``plan``: ``(hora, cuándo)`` de este renglón, si se sabe."""
        linea = self.sudo()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        sale = linea.sale_en
        sale_texto = ''
        if plan and linea.estado in ESTADOS_SIN_ENVIAR:
            sale = plan[1]
            sale_texto = self.env._('Sale ahora, al aprobar.') if sale is None else self.env._(
                'Sale el %s.', H.texto_fecha_hora(sale, horario))
        elif linea.estado == 'programada' and sale:
            sale_texto = self.env._('Sale el %s.', H.texto_fecha_hora(sale, horario))
        elif linea.estado == 'enviada':
            sale_texto = self.env._('Ya salió.')
        return {
            'id': linea.id, 'caso_id': linea.caso_id.id, 'secuencia': linea.secuencia,
            'cliente': {'id': linea.partner_id.id, 'nombre': linea.partner_id.display_name},
            'plantilla': linea.plantilla, 'plantilla_nombre': dict(P.CLAVES)[linea.plantilla],
            'texto': linea._texto_final(), 'texto_de': linea.texto_de,
            'texto_de_nombre': dict(TEXTOS_DE)[linea.texto_de], 'ia_pendiente': bool(linea.ia_pendiente),
            'ia_nota': linea.ia_nota or '' if linea.texto_de == 'plantilla' else '',
            'editable': linea.estado == 'borrador' and linea.lote_id.estado == 'borrador',
            'estado': linea.estado,
            'estado_nombre': dict(ESTADOS_DE_LINEA)[linea.estado],
            'motivo_salto': linea.motivo_salto or '', 'sale_en': H.a_iso(sale) if sale else None,
            'sale_texto': sale_texto,
        }

