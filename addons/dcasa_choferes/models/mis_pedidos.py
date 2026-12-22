"""«Mis pedidos»: la página de la persona de la Zona con todo lo que vendió y a quién le toca cada pedido (diseño de
Avalon aprobado el 2026-12-21; reemplaza a la pestaña «Entregas» de la Zona; docs/CHOFERES.md › «Mis pedidos»).

**Qué pedidos entran.** Los de sus casos de la Zona y los que vendió desde Conversaciones sin caso: los que ella, otra
cuenta suya o su agente de IA (``dcasa_za_cuenta_de_id``, ``persona_unica.py``) armó o en los que es la vendedora. Es
un pedido una venta confirmada, o una cotización cuyo cliente ya mandó su comprobante. Lo activo sale SIEMPRE completo:
no hay tope de días ni de filas. Lo entregado de días anteriores viene por partes.

**Quién la usa.** La persona de la Zona (lo suyo), Gerencia y administradores (lo de todos, con un selector de persona)
y, solo si Gerencia lo enciende (``vendedoras_mis_pedidos``, apagado de fábrica), cada vendedora con lo suyo. Un agente
de IA no la usa.

**Los botones** (``accion``) llaman a lo que ya existe, con sus mismos permisos: mandar el comprobante a Caja, elegir la
entrega, mandar al chofer, volver a mandarlo, pedir otra foto. Antes de tocar nada se vuelve a mirar el paso: si el
pedido cambió, se dice. Lo que solo existe con un caso de la Zona abre el chat del cliente cuando el pedido no lo tiene.

En qué paso va cada uno lo dice UNA función, ``_pasos`` (``mis_pedidos_paso.py``), para toda la página de una vez.
"""
from datetime import datetime

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_base import DCASA_TZ
from odoo.addons.dcasa_zona_ataque.models.ajustes import es_agente, es_gerencia, es_persona
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import SQL

from ..motor import mis_pedidos as motor
from .entrega import GRUPO_VENDEDORA, puede_asignar, puede_mandar
from .mis_pedidos_paso import BORRADORES, CONFIRMADAS
from .reprogramar import hoy_panama, puede_recibir
from .tablero import inicio_de_hoy_utc

POR_PARTES = 30             # cuántos entregados (o encontrados) trae cada parte
MAX_BUSQUEDA = 80           # letras
MAX_TEXTO_FOTO = 600
MAX_VUELTAS = 5             # tramos que se miran, a lo más, para llenar una parte de «Ver días anteriores»
ESTADOS_ABIERTOS_DEL_CHOFER = ('pendiente', 'disponible', 'tomada', 'no_estuvo', 'devuelta')
XMLID_MENU = 'dcasa_choferes.menu_mis_pedidos_root'

# Las salidas de bodega a un cliente, en SQL (``p``: la salida).
_SALIDAS = """FROM stock_picking p
              JOIN stock_picking_type tipo ON tipo.id = p.picking_type_id AND tipo.code = 'outgoing'
              JOIN stock_location destino ON destino.id = p.location_dest_id AND destino.usage = 'customer'"""


def _entero(env, valor):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise UserError(env._('Ese pedido no existe.'))
    return valor


def _a_panama(momento):
    return pytz.utc.localize(momento).astimezone(pytz.timezone(DCASA_TZ))


class DcasaMisPedidos(models.AbstractModel):
    _inherit = 'dcasa.mis.pedidos'

    # ------------------------------------------------------------------------
    # Quién la usa y qué pedidos ve
    # ------------------------------------------------------------------------

    @api.private
    @api.model
    def _vendedoras_encendido(self):
        ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        return bool(ficha.vendedoras_mis_pedidos)

    @api.private
    @api.model
    def _puede_entrar(self, usuario):
        """¿``usuario`` usa «Mis pedidos»? Un agente de IA no, tenga los grupos que tenga (salvo que sea de verdad la
        persona de la Zona, que trabaja con su propia cuenta)."""
        if usuario.share or ((usuario._brian_es_agente() or es_agente(usuario)) and not es_persona(usuario)):
            return False
        if es_gerencia(usuario) or es_persona(usuario):
            return True
        return usuario.has_group(GRUPO_VENDEDORA) and self._vendedoras_encendido()

    @api.private
    @api.model
    def _quien(self):
        usuario = self.env.user
        if not self._puede_entrar(usuario):
            raise AccessError(self.env._('«Mis pedidos» es de la persona de la Zona de Ataque y de Gerencia.'))
        return usuario

    @api.private
    @api.model
    def _personas(self):
        """Las personas que Gerencia puede escoger: las de la Zona, las que tienen casos (aunque ya no estén) y, con el
        interruptor encendido, las vendedoras. Cada persona una vez, con todas sus cuentas."""
        Usuarios = self.env['res.users']
        cuentas = Usuarios._za_personas()
        for persona, in self.env['dcasa.za.caso'].sudo()._read_group([('persona_id', '!=', False)], ['persona_id']):
            cuentas |= persona
        if self._vendedoras_encendido():
            cuentas |= Usuarios.sudo().search([('all_group_ids', 'in', self.env.ref(GRUPO_VENDEDORA).ids),
                                               ('share', '=', False)])
        personas = cuentas._za_principales().sudo()
        # Un agente de IA que nadie unió a su persona no es una persona de la lista (lo suyo sale en «Todas»).
        return personas.filtered(lambda u: not u._is_superuser() and (es_persona(u) or not u._brian_es_agente()))

    @api.private
    @api.model
    def _dominio(self, usuario, persona_id=None):
        """Los pedidos que ve ``usuario``: los suyos; Gerencia, los de la persona que escogió o los de todas."""
        self.env.flush_all()        # lo que sigue mira tablas en SQL
        Usuarios = self.env['res.users']
        todas = False
        if es_gerencia(usuario):
            if persona_id:
                persona = self._personas().filtered(lambda u: u.id == persona_id)
                if not persona:
                    raise UserError(self.env._('Esa persona no está en la lista.'))
                cuentas = persona._za_con_sus_cuentas()
            else:
                cuentas = (self._personas() | Usuarios._za_agentes())._za_con_sus_cuentas()
                todas = True
        else:
            cuentas = usuario._za_con_sus_cuentas()
        ids = cuentas.ids
        con_caso = Domain('dcasa_za_caso_id', '!=', False) if todas else \
            Domain('dcasa_za_caso_id.persona_id', 'in', ids)
        sin_dueno = Domain('dcasa_za_caso_id', '=', False) | Domain('dcasa_za_caso_id.persona_id', '=', False)
        return con_caso | (sin_dueno & (Domain('user_id', 'in', ids) | Domain('create_uid', 'in', ids)))

    @api.private
    @api.model
    def _dominio_es_pedido(self):
        """Una venta confirmada, o una cotización con el comprobante del cliente (mandado a Caja o esperando que se
        mande)."""
        return Domain('state', 'in', CONFIRMADAS) | (
            Domain('state', 'in', BORRADORES) & Domain.custom(to_sql=self._sql_borrador_con_comprobante))

    @api.private
    @api.model
    def _sql_borrador_con_comprobante(self, _modelo, alias, _consulta):
        """La cotización con un comprobante en Caja o rechazado, o la última cotización de un cliente que mandó por el
        chat algo que parece un comprobante (el adjunto sensible) y que todavía nadie mandó a Caja. Si el cliente compró
        después otra cosa, ese comprobante ya se usó. Lo que se descartó en la Zona no cuenta."""
        so = SQL.identifier(alias)
        return SQL("""(
            NOT EXISTS (SELECT 1 FROM dcasa_za_caso caso
                         WHERE caso.id = %(so)s.dcasa_za_caso_id AND caso.etapa = 'perdido')
            AND (EXISTS (SELECT 1 FROM dcasa_za_comprobante cb WHERE cb.orden_id = %(so)s.id)
                 OR EXISTS (
                    SELECT 1 FROM res_partner cliente
                      JOIN res_partner ficha ON ficha.commercial_partner_id = cliente.commercial_partner_id
                      JOIN dcasa_conversacion chat ON chat.partner_id = ficha.id
                      JOIN dcasa_mensaje m ON m.conversacion_id = chat.id
                     WHERE cliente.id = %(so)s.partner_id AND m.tiene_sensible AND m.autor = 'cliente'
                       AND m.tipo = 'mensaje' AND m.ts >= %(so)s.create_date
                       AND NOT EXISTS (SELECT 1 FROM dcasa_za_comprobante cb WHERE cb.mensaje_id = m.id)
                       AND NOT EXISTS (
                            SELECT 1 FROM sale_order otra JOIN res_partner op ON op.id = otra.partner_id
                             WHERE op.commercial_partner_id = cliente.commercial_partner_id AND otra.id <> %(so)s.id
                               AND ((otra.state IN ('sale', 'done') AND otra.date_order >= m.ts)
                                    OR (otra.state IN ('draft', 'sent') AND otra.id > %(so)s.id)
                                    OR EXISTS (SELECT 1 FROM dcasa_za_comprobante cb
                                                WHERE cb.orden_id = otra.id AND cb.enviado_en >= m.ts))))))""", so=so)

    @api.private
    @api.model
    def _dominio_puede_estar_activo(self):
        """Deja fuera, en la base, lo que ya terminó seguro (así el historial no se carga). Trae de más, nunca de menos:
        el que decide es ``_pasos``."""
        listo, desde = self.env['dcasa.chofer.ajustes']._listo_en_bodega_vigente()

        def sql(_modelo, alias, _consulta):
            so = SQL.identifier(alias)
            salidas = SQL(_SALIDAS)
            listas = SQL("""EXISTS (SELECT 1 %(salidas)s
                                      LEFT JOIN delivery_carrier metodo ON metodo.id = p.carrier_id
                                     WHERE p.sale_id = %(so)s.id AND p.state = 'done' AND %(desde)s
                                       AND NOT COALESCE(metodo.dcasa_es_retiro OR metodo.dcasa_ferguson, FALSE)
                                       AND NOT EXISTS (SELECT 1 FROM dcasa_chofer_entrega e
                                                        WHERE e.picking_id = p.id AND e.estado = 'entregada'))""",
                         salidas=salidas, so=so,
                         desde=SQL('p.date_done >= %s', desde) if desde else SQL('TRUE')) if listo else SQL('FALSE')
            return SQL("""(%(so)s.state IN ('draft', 'sent')
                OR EXISTS (SELECT 1 %(salidas)s WHERE p.sale_id = %(so)s.id AND p.state NOT IN ('done', 'cancel'))
                OR NOT EXISTS (SELECT 1 %(salidas)s WHERE p.sale_id = %(so)s.id AND p.state <> 'cancel')
                OR EXISTS (SELECT 1 FROM dcasa_chofer_entrega e
                            WHERE e.order_id = %(so)s.id AND e.estado IN %(abiertas)s)
                OR EXISTS (SELECT 1 FROM dcasa_za_comprobante cb
                            WHERE cb.orden_id = %(so)s.id AND cb.estado <> 'validado')
                OR %(listas)s)""", so=so, salidas=salidas, abiertas=ESTADOS_ABIERTOS_DEL_CHOFER, listas=listas)
        return Domain.custom(to_sql=sql)

    # ------------------------------------------------------------------------
    # Los cuadros
    # ------------------------------------------------------------------------

    @api.private
    @api.model
    def _con_foto(self, productos):
        """Los ids de los productos que tienen foto (una sola búsqueda, sin leer ninguna foto)."""
        if not productos:
            return set()
        Adjunto = self.env['ir.attachment'].sudo()
        plantillas = productos.product_tmpl_id
        fotos = Adjunto.search_fetch(
            Domain('res_field', '=', 'image_128') & Domain('res_model', '=', 'product.template')
            & Domain('res_id', 'in', plantillas.ids)
            | Domain('res_field', '=', 'image_variant_128') & Domain('res_model', '=', 'product.product')
            & Domain('res_id', 'in', productos.ids), ['res_model', 'res_id'])
        de_plantilla = {f.res_id for f in fotos if f.res_model == 'product.template'}
        propias = {f.res_id for f in fotos if f.res_model == 'product.product'}
        return {p.id for p in productos if p.id in propias or p.product_tmpl_id.id in de_plantilla}

    @api.private
    @api.model
    def _lineas_de_producto(self, orden, flete):
        """Lo que compró, sin el envío ni las piezas de un combo (el combo ya se nombra)."""
        return orden.order_line.filtered(
            lambda linea: linea.product_id and not linea.display_type and not linea.is_delivery
            and linea.product_id.id not in flete and not linea.combo_item_id)

    @api.private
    @api.model
    def _destino_txt(self, orden):
        """A dónde va, en dos palabras: la zona, «Ferguson», «Retiro en tienda» o nada si nadie lo ha dicho."""
        metodo = orden.carrier_id
        if metodo.dcasa_es_retiro:
            return self.env._('Retiro en tienda')
        if metodo.dcasa_ferguson:
            return self.env._('Ferguson')
        destino = orden.partner_shipping_id or orden.partner_id
        lugar = orden.order_line.dcasa_envio_lugar_id[:1]
        if not metodo and not lugar and not orden.dcasa_za_a_domicilio and not destino._dcasa_ubic_confiable() \
                and not any(linea.is_delivery for linea in orden.order_line):
            return ''
        return destino._dcasa_ubic_donde() or lugar.name or destino.city or ''

    @api.private
    @api.model
    def _tarjetas(self, ordenes, usuario, pasos=None):
        """Los cuadros de ``ordenes``, en su mismo orden: solo foto, cliente, producto y destino, monto y UNA cosa abajo
        (el botón o dónde está)."""
        ordenes = ordenes.sudo()
        pasos = self._pasos(ordenes) if pasos is None else pasos
        flete = self.env['dcasa.bodega'].sudo()._productos_flete(ordenes.order_line.product_id)
        lineas = {orden.id: self._lineas_de_producto(orden, flete) for orden in ordenes}
        principales = self.env['product.product'].sudo().browse(
            [lin[:1].product_id.id for lin in lineas.values() if lin])
        con_foto = self._con_foto(principales)
        permisos = {'zona': es_persona(usuario) or es_gerencia(usuario), 'manda': puede_mandar(self.env),
                    'asigna': puede_asignar(self.env), 'recibe': puede_recibir(self.env)}
        tarjetas = []
        for orden in ordenes:
            paso, propias = pasos[orden.id], lineas[orden.id]
            clave = paso['paso']
            boton, accion = self._boton(paso, orden, permisos)
            producto = propias[:1].product_id
            nombre = producto.name or ''
            if len(propias) > 1:
                nombre = self.env._('%(producto)s y %(mas)s más', producto=nombre, mas=len(propias) - 1)
            tarjetas.append({
                'id': orden.id, 'cliente': orden.partner_id.display_name or '', 'producto': nombre,
                'destino': self._destino_txt(orden), 'monto': orden.amount_total,
                'foto': f'/web/image/product.product/{producto.id}/image_128' if producto.id in con_foto else '',
                'paso': clave, 'toca': motor.en_manos_de(clave), 'problema': motor.es_problema(clave),
                'motivo': motor.motivo(clave, paso['detalle']) if motor.es_problema(clave) else '',
                'boton': boton, 'accion': accion,
                'estado': '' if boton else self._estado_txt(paso), 'detalle': paso['detalle'],
                **self._cuando_txt(paso['cuando'])})
        return tarjetas

    @api.private
    @api.model
    def _boton(self, paso, orden, permisos):
        """``(texto, acción)`` del botón, o ``('', '')``. La acción es ``chat`` (abre el chat del cliente) cuando el
        botón necesita un caso de la Zona y el pedido no lo tiene, o cuando quien mira no puede hacerla."""
        _orden, _quien, _problema, _texto, boton, accion = motor.PASOS[paso['paso']]
        if not boton:
            return '', ''
        if paso['paso'] == 'devuelto' and permisos['recibe'] and not paso['entrega'].recibida_en_bodega_el:
            return self.env._('Recibido en bodega'), 'recibido'
        if accion in motor.ACCIONES_CON_CASO:
            caso = paso['caso']
            # A una venta ya confirmada se le pone «Retira en la tienda» aunque su caso esté cerrado; lo demás, no.
            abierto = caso.abierto or (accion == 'entrega' and orden.state in CONFIRMADAS)
            if not permisos['zona'] or not caso or not abierto:
                accion = 'chat'
        elif (accion == 'chofer' and not permisos['manda']) \
                or (accion in ('reofrecer', 'entregado') and not permisos['asigna']):
            accion = 'chat'
        return boton, accion

    @api.private
    @api.model
    def _estado_txt(self, paso):
        texto = motor.PASOS[paso['paso']][3]
        if paso['paso'] == 'reprogramado' and paso['detalle']:
            return self.env._('Reprogramado: %s', paso['detalle'][:1].lower() + paso['detalle'][1:])
        return texto

    @api.private
    @api.model
    def _cuando_txt(self, cuando):
        """La hora y el día (de Panamá) en que se entregó."""
        if not cuando:
            return {'hora': '', 'dia': '', 'dia_texto': ''}
        local = _a_panama(cuando)
        return {'hora': motor.hora_txt(local), 'dia': local.date().isoformat(),
                'dia_texto': motor.dia_txt(local.date(), hoy_panama(self.env))}

    # ------------------------------------------------------------------------
    # Lo que pide la pantalla
    # ------------------------------------------------------------------------

    @api.model
    def panel(self, persona_id=None):
        """Todo lo activo (sin tope) y lo entregado hoy (día de Panamá). ``persona_id``: solo Gerencia; sin ella, los
        de todas las personas."""
        usuario = self._quien()
        persona_id = _entero(self.env, persona_id) if persona_id else None
        dominio = self._dominio(usuario, persona_id)
        candidatas = self.env['sale.order'].sudo().search(
            dominio & self._dominio_es_pedido() & self._dominio_puede_estar_activo(), order='date_order asc, id asc')
        pasos = self._pasos(candidatas)
        activas = candidatas.filtered(lambda o: motor.activo(pasos[o.id]['paso'])).sorted(
            lambda o: motor.orden(pasos[o.id]['paso']))
        hoy, _sigue = self._entregados(dominio, usuario, desde=inicio_de_hoy_utc(hoy_panama(self.env)))
        gerencia = es_gerencia(usuario)
        return {
            'activos': self._tarjetas(activas, usuario, pasos), 'entregados_hoy': hoy,
            'gerencia': gerencia, 'persona_id': persona_id or False,
            'personas': [{'id': p.id, 'nombre': p.name} for p in self._personas().sorted('name')] if gerencia else [],
        }

    @api.private
    @api.model
    def _entregados(self, dominio, usuario, desde=None, antes_de=None, limite=None):
        """``(cuadros, sigue)`` de lo entregado, de lo más nuevo a lo más viejo. ``desde``: desde ese momento, todo;
        ``antes_de`` (``(momento, id)``) y ``limite``: una parte del historial. ``sigue``: por dónde va, o ``None``."""
        Orden = self.env['sale.order'].sudo()
        suyas = Orden._search(dominio & Domain('state', 'in', CONFIRMADAS))
        tarjetas, sigue = [], antes_de
        for _vuelta in range(MAX_VUELTAS):
            # Cuándo se entregó: la hora del chofer o, sin chofer, la de la salida de bodega (la más reciente).
            filas = self.env.execute_query(SQL(
                """SELECT * FROM (
                     SELECT p.sale_id AS id, MAX(COALESCE(CASE WHEN e.estado = 'entregada' THEN e.cerrada_el END,
                                                          p.date_done, p.write_date)) AS cuando
                       %(salidas)s LEFT JOIN dcasa_chofer_entrega e ON e.picking_id = p.id
                      WHERE p.state <> 'cancel' AND (p.state = 'done' OR e.estado = 'entregada')
                        AND p.sale_id IN %(suyas)s GROUP BY p.sale_id) entregas
                    WHERE %(corte)s ORDER BY cuando DESC, id DESC %(limite)s""",
                salidas=SQL(_SALIDAS), suyas=suyas.subselect(),
                corte=SQL('cuando >= %s', desde) if desde else SQL('(cuando, id) < (%s, %s)', *sigue),
                limite=SQL('LIMIT %s', limite + 1) if limite else SQL('')))
            quedan = bool(limite) and len(filas) > limite
            filas = filas[:limite] if limite else filas
            ordenes = Orden.browse([fila[0] for fila in filas])
            pasos = self._pasos(ordenes)
            entregadas = ordenes.filtered(lambda o: pasos[o.id]['paso'] == 'entregado')   # noqa: B023 - se usa ya
            for orden_id, cuando in filas:
                pasos[orden_id]['cuando'] = cuando
            tarjetas += self._tarjetas(entregadas, usuario, pasos)
            sigue = (filas[-1][1], filas[-1][0]) if quedan else None
            if not quedan or tarjetas:
                break
        return tarjetas, sigue

    @api.model
    def dias_anteriores(self, persona_id=None, sigue=None):
        """«Ver días anteriores»: una parte de lo entregado antes de hoy (``POR_PARTES`` pedidos), del más nuevo al más
        viejo. ``sigue`` es lo que devolvió la parte de antes: ``[momento, id]``; ``None`` al final: no hay más."""
        usuario = self._quien()
        dominio = self._dominio(usuario, _entero(self.env, persona_id) if persona_id else None)
        if sigue:
            try:
                momento, numero = sigue
                antes_de = (datetime.fromisoformat(momento), _entero(self.env, numero))
            except (TypeError, ValueError):
                raise UserError(self.env._('Actualiza la página y vuelve a tocar «Ver días anteriores».')) from None
        else:
            antes_de = (inicio_de_hoy_utc(hoy_panama(self.env)), 0)
        tarjetas, quedo = self._entregados(dominio, usuario, antes_de=antes_de, limite=POR_PARTES)
        return {'pedidos': tarjetas, 'sigue': [quedo[0].isoformat(), quedo[1]] if quedo else None}

    @api.model
    def buscar(self, texto, persona_id=None, desde=0):
        """El buscador: cualquier pedido suyo (Gerencia, de la persona escogida o de todas) por cliente o por número,
        también los viejos; del más nuevo al más viejo y por partes."""
        usuario = self._quien()
        dominio = self._dominio(usuario, _entero(self.env, persona_id) if persona_id else None)
        texto = ' '.join(texto.split())[:MAX_BUSQUEDA] if isinstance(texto, str) else ''
        if not texto:
            return {'pedidos': [], 'sigue': None}
        if isinstance(desde, bool) or not isinstance(desde, int) or desde < 0:
            raise UserError(self.env._('Actualiza la página y vuelve a buscar.'))
        ordenes = self.env['sale.order'].sudo().search(
            dominio & self._dominio_es_pedido() & (Domain('name', 'ilike', texto)
                                                   | Domain('partner_id.name', 'ilike', texto)),
            order='date_order desc, id desc', offset=desde, limit=POR_PARTES + 1)
        return {'pedidos': self._tarjetas(ordenes[:POR_PARTES], usuario),
                'sigue': desde + POR_PARTES if len(ordenes) > POR_PARTES else None}

    # ------------------------------------------------------------------------
    # Tocar el cuadro: el chat del cliente
    # ------------------------------------------------------------------------

    @api.private
    @api.model
    def _orden_de(self, usuario, orden_id):
        """El pedido, si es de los que ``usuario`` ve en «Mis pedidos»."""
        orden = self.env['sale.order'].sudo().search(
            self._dominio(usuario) & self._dominio_es_pedido() & Domain('id', '=', _entero(self.env, orden_id)))
        if not orden:
            raise UserError(self.env._('Ese pedido no está entre los tuyos.'))
        return orden

    @api.model
    def chat(self, orden_id):
        """A dónde lleva tocar el cuadro: ``{caso_id}`` (la Zona, si el pedido o el cliente tiene su caso),
        ``{conversacion_id}`` (Conversaciones) o, si ese cliente nunca ha escrito, ``{orden_id}`` (la venta)."""
        usuario = self._quien()
        orden = self._orden_de(usuario, orden_id)
        nada = {'caso_id': False, 'conversacion_id': False, 'orden_id': False}
        if es_gerencia(usuario) or es_persona(usuario):
            Caso = self.env['dcasa.za.caso']
            caso = orden.dcasa_za_caso_id or Caso._za_caso_abierto_del_cliente(orden)
            if caso:
                return {**nada, 'caso_id': caso.id}
        # Sin sudo: solo un chat que quien mira puede abrir.
        chat = self.env['dcasa.conversacion'].search(
            [('partner_id', 'child_of', orden.partner_id.commercial_partner_id.id)],
            order='ultima_actividad desc, id desc', limit=1)
        return {**nada, 'conversacion_id': chat.id} if chat else {**nada, 'orden_id': orden.id}

    # ------------------------------------------------------------------------
    # Los botones
    # ------------------------------------------------------------------------

    @api.model
    def accion(self, orden_id, accion, datos=None):
        """El botón de un cuadro. Vuelve a mirar el paso y solo hace la acción que ese paso ofrece HOY a quien la toca,
        con el método que ya existe (y sus permisos). ``datos``: ``{mensaje_id, forma}`` para «Mandar a Caja»,
        ``{texto}`` para «Pedir otra foto». Devuelve ``{mensaje, avisos}``."""
        usuario = self._quien()
        orden = self._orden_de(usuario, orden_id)
        datos = datos if isinstance(datos, dict) else {}
        paso = self._pasos(orden)[orden.id]
        permisos = {'zona': es_persona(usuario) or es_gerencia(usuario), 'manda': puede_mandar(self.env),
                    'asigna': puede_asignar(self.env), 'recibe': puede_recibir(self.env)}
        if accion == 'chat' or self._boton(paso, orden, permisos)[1] != accion:
            raise UserError(self.env._('Este pedido cambió mientras lo mirabas. Actualiza la página.'))
        resultado = getattr(self, f'_accion_{accion}')(orden, paso, usuario, datos)
        return {'mensaje': resultado['mensaje'], 'avisos': [
            {'chofer': (a['chofer'] or '').split(' ')[0], 'enlace': a['enlace']}
            for a in resultado.get('avisos') or []]}

    @api.private
    def _accion_caja(self, orden, paso, usuario, datos):
        resultado = self.env['dcasa.za.caso'].za_enviar_comprobante_a_caja(
            paso['caso'].id, datos.get('mensaje_id'), orden.id, datos.get('forma') or None)
        return {'mensaje': self.env._('Ese comprobante ya estaba en Caja.') if resultado['ya_estaba']
                else self.env._('Listo: Caja ya tiene el comprobante.')}

    @api.private
    def _accion_otra_foto(self, orden, paso, usuario, datos):
        """Le escribe al cliente por el chat de la Zona (``za_enviar``, con todos sus frenos) y anota que se le pidió:
        desde ahí el pedido espera al cliente."""
        texto = datos.get('texto')
        if not isinstance(texto, str) or not texto.strip() or len(texto) > MAX_TEXTO_FOTO:
            raise UserError(self.env._('Escribe el mensaje para el cliente (hasta %s letras).', MAX_TEXTO_FOTO))
        resultado = self.env['dcasa.za.caso'].za_enviar(paso['caso'].id, texto.strip())
        comprobante = self.env['dcasa.za.comprobante'].sudo().search(
            [('orden_id', '=', orden.id)], order='id desc', limit=1)
        comprobante.otra_foto_pedida_en = fields.Datetime.now()
        return {'mensaje': self.env._('El mensaje quedó programado: sale solo.') if resultado.get('programado')
                else self.env._('Listo: ya se le pidió otra foto al cliente.')}

    @api.private
    def _accion_entrega(self, orden, paso, usuario, datos):
        """«Retira en la tienda» (a domicilio se cotiza en el chat, con su zona y su punto)."""
        Caso = self.env['dcasa.za.caso']
        if orden.state in CONFIRMADAS:
            Caso.za_marcar_retiro(orden.id)
        else:
            caso = Caso._za_caso_para(paso['caso'].id, bloquear=True)
            caso._za_exigir_turno(usuario)
            Caso._za_exigir_que_no_sea_ajena(caso, orden)
            caso._za_poner_envio(orden, {'retiro': True})
            orden.message_post(body=self.env._('%s marcó que el cliente retira en la tienda (Mis pedidos).',
                                               usuario.name), subtype_xmlid='mail.mt_note')
        return {'mensaje': self.env._('Listo: retira en la tienda.')}

    @api.private
    def _accion_chofer(self, orden, paso, usuario, datos):
        Entrega = self.env['dcasa.chofer.entrega']
        entrega = paso['entrega']
        if entrega and entrega.estado == 'pendiente' and puede_asignar(self.env):
            return entrega.with_env(self.env)._mandar_entrega(usuario)     # lo reprogramado cuyo día llegó
        return Entrega._mandar_orden(orden, usuario)

    @api.private
    def _accion_reofrecer(self, orden, paso, usuario, datos):
        entrega = paso['entrega'].with_env(self.env)
        entrega._reofrecer(self.env._('La volvió a ofrecer %s desde «Mis pedidos».', usuario.name))
        return {'mensaje': self.env._('Listo: está otra vez en la lista de los choferes.'),
                'avisos': self.env['dcasa.chofer.entrega']._avisos_whatsapp(entrega)}

    @api.private
    def _accion_recibido(self, orden, paso, usuario, datos):
        paso['entrega'].with_env(self.env)._recibir_en_bodega(usuario=usuario)
        return {'mensaje': self.env._('Listo: Bodega ya tiene lo devuelto. No se movió inventario ni dinero.')}

    @api.private
    def _accion_entregado(self, orden, paso, usuario, datos):
        orden.with_env(self.env)._dcasa_marcar_entregado_a_mano(usuario=usuario)
        return {'mensaje': self.env._('Listo: quedó entregado, marcado a mano por ti.')}


class DcasaChoferAjustesMisPedidos(models.Model):
    _inherit = 'dcasa.chofer.ajustes'

    vendedoras_mis_pedidos = fields.Boolean(
        'Las vendedoras de tienda usan «Mis pedidos»', default=False, tracking=True,
        help='Apagado de fábrica: «Mis pedidos» es solo de la persona de la Zona, Gerencia y administradores. '
             'Encendido: cada vendedora de la tienda ve ahí sus propias ventas y en qué paso va cada una. Solo '
             'Gerencia y los administradores lo cambian.')

    def write(self, vals):
        resultado = super().write(vals)
        if 'vendedoras_mis_pedidos' in vals:
            self.env.registry.clear_cache()      # el menú de cada quien se guarda en memoria
        return resultado


class IrUiMenuMisPedidos(models.Model):
    _inherit = 'ir.ui.menu'

    def _visible_menu_ids(self, debug=False):
        """El menú «Mis pedidos» solo sale para quien puede abrir la página (las vendedoras, con su interruptor)."""
        visibles = super()._visible_menu_ids(debug)
        menu = self.env.ref(XMLID_MENU, raise_if_not_found=False)
        if menu and menu.id in visibles and not self.env['dcasa.mis.pedidos']._puede_entrar(self.env.user):
            return frozenset(visibles - {menu.id})
        return visibles
