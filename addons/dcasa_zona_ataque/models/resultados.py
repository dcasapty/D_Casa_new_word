"""El cálculo de los resultados de la Zona de Ataque (lo que muestran la pantalla de gerencia y la pestaña de la
persona).

Todo sale de lo que Odoo ya sabe (las ventas atribuidas, los casos, el libro de la comisión y el esfuerzo); no hay
nada guardado aparte ni cifras de negocio inventadas. Los días son de Panamá y los periodos incluyen los dos
extremos.

* Los TRES NÚMEROS ESTRELLA: dólares vendidos (lo cobrado, sin ITBMS, menos devoluciones), tasa de cierre (de las DOS
  formas: sobre los que le pasaron y sobre los que contactó) y dólares recuperados de cotizaciones muertas.
* La tasa y el embudo miran a los clientes que ENTRARON a la Zona en el periodo (y si ya compraron); los dólares, a lo
  cobrado EN el periodo. Son dos preguntas distintas y la pantalla lo dice.
* ANTES de la Zona contra CON la Zona: dos periodos del mismo largo y de SEMANAS COMPLETAS (2026-12-12: antes se
comparaba miércoles-domingo contra lunes-viernes y el fin de semana, que vende más, torcía todo), uno justo antes de
que empezara la Zona y otro desde que empezó. Sin grupo de control: la Zona actúa sobre todos desde el inicio. Lo que
se compara es la tienda entera.
* «Compraron sin que la Zona les escribiera»: un número INFORMATIVO aparte (solo Gerencia): los clientes del embudo que
  pagaron sin que la Zona les hubiera escrito antes. No suma a nada (ni a Dólares vendidos, ni a «Compró», ni a la
  tasa, ni a la comisión): solo dice qué dejó de atribuirse."""
import logging
from datetime import date, datetime, time, timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError

from . import atribucion_reglas as AR
from . import reglas as R

_logger = logging.getLogger(__name__)

DIAS_POR_DEFECTO = 30
MAX_DIAS = 732
LIMITE_DE_FILAS = 200
MAX_FACTURAS_DE_LA_TIENDA = 20000
FILTROS_DE_VENTAS = [('zona', 'La Zona'), ('juan', 'Juan'), ('vendedoras', 'Las vendedoras'), ('todas', 'Todas')]
# Qué es una cotización PAGADA en los resultados: tiene una factura de cliente publicada y pagada (o con el pago en
# camino). Lo usan «antes y con la Zona» y las «Cotizaciones de la Zona», para que digan lo mismo.
DOMINIO_COTIZACION_PAGADA = [('invoice_ids', 'any', [
    ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('payment_state', 'in', ('paid', 'in_payment'))])]
PASOS_DEL_EMBUDO = [('llegaron', 'Le pasaron'), ('escribio', 'Le escribió la Zona'), ('respondio', 'Respondió'),
                    ('compro', 'Compró')]


def pct(parte, total):
    """Porcentaje con un decimal; ``None`` si no hay con qué comparar (nada de «0 %» que engañe)."""
    return round(100.0 * parte / total, 1) if total else None


def dinero(centavos):
    return round((centavos or 0) / 100.0, 2)


def fecha_de(valor, nombre):
    """Un día «AAAA-MM-DD» (o vacío). Cualquier otra cosa es un error en español."""
    if valor in (None, False, ''):
        return None
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if not isinstance(valor, str) or len(valor) != 10:
        raise UserError(f'«{nombre}» tiene que ser un día con el formato AAAA-MM-DD.')
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise UserError(f'«{nombre}» no es un día válido (AAAA-MM-DD).') from None


class ZaCasoResultados(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Periodos
    # ------------------------------------------------------------------

    @api.model
    def _res_hoy(self):
        return H.a_local(fields.Datetime.now(), self.env['dcasa.juan.ajustes'].obtener().horario()).date()

    @api.model
    def _res_periodo(self, desde, hasta, dias=DIAS_POR_DEFECTO):
        """``(desde, hasta)`` como días de Panamá. Sin nada: los últimos ``dias`` días hasta hoy."""
        desde, hasta = fecha_de(desde, 'desde'), fecha_de(hasta, 'hasta')
        hoy = self._res_hoy()
        hasta = hasta or hoy
        desde = desde or hasta - timedelta(days=dias - 1)
        if desde > hasta:
            raise UserError(self.env._('«Desde» no puede ser después de «hasta».'))
        if (hasta - desde).days + 1 > MAX_DIAS:
            raise UserError(self.env._('El periodo más largo que se puede mirar es de %s días.', MAX_DIAS))
        return desde, hasta

    @api.model
    def _res_limites(self, desde, hasta):
        """El periodo en UTC: ``[inicio, fin)``."""
        zona = H.cargar_zona(self.env['dcasa.juan.ajustes'].obtener().horario().zona)
        return (H.a_utc(datetime.combine(desde, time.min, tzinfo=zona)),
                H.a_utc(datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=zona)))

    # ------------------------------------------------------------------
    # Las ventas de la Zona
    # ------------------------------------------------------------------

    @api.model
    def _res_ventas(self, desde, hasta, personas=None):
        """Las ventas atribuidas a la Zona (activas) cobradas en el periodo; de ``personas`` si se dan."""
        return self.env['dcasa.za.atribucion'].sudo().search(self._res_dominio_de_ventas(desde, hasta, personas),
                                                             order='pagada_el desc, id desc')

    @api.model
    def _res_dominio_de_ventas(self, desde, hasta, personas=None):
        """Qué es una venta de la Zona en el periodo: la atribución activa cobrada entre esos días (ambos entran). Lo
        usan los resultados y la serie por día del Resumen de Juan, para que digan lo mismo."""
        dominio = [('estado', '=', 'activa'), ('pagada_el', '>=', desde), ('pagada_el', '<=', hasta)]
        if personas is not None:   # con todas sus cuentas (persona_unica.py)
            dominio.append(('persona_id', 'in', personas._za_con_sus_cuentas().ids))
        return dominio

    @api.model
    def _res_rutas(self, casos):
        """``{caso.id: [hito…]}`` sin «compró» (cada venta pone el suyo), en el orden en que pasó."""
        rutas = {caso.id: [] for caso in casos}
        if not casos:
            return rutas
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        nombres = dict(R.HITOS)
        for hito in self.env['dcasa.za.ruta'].sudo().search([('caso_id', 'in', casos.ids), ('hito', '!=', 'compro')],
                                                            order='cuando, id'):
            rutas[hito.caso_id.id].append({
                'hito': hito.hito, 'nombre': nombres[hito.hito], 'cuando': H.a_iso(hito.cuando),
                'texto_cuando': H.texto_fecha_hora(hito.cuando, horario)})
        return rutas

    @api.model
    def _res_fila_de_venta(self, venta, ruta, gerencia):
        """Una venta atribuida como la pintan las pantallas. La persona no recibe el nombre de la vendedora."""
        compro = {'hito': 'compro', 'nombre': dict(R.HITOS)['compro'], 'cuando': fields.Date.to_string(venta.pagada_el),
                  'texto_cuando': venta.pagada_el.strftime('%d/%m/%Y'), 'canal': venta.canal_de_compra,
                  'canal_nombre': AR.NOMBRE_DEL_CANAL[venta.canal_de_compra]}
        fila = {
            'id': venta.id, 'caso_id': venta.caso_id.id, 'factura': venta.name or '',
            'cliente': {'id': venta.partner_id.id, 'nombre': venta.partner_id.display_name},
            'fecha': fields.Date.to_string(venta.pagada_el),
            'canal': venta.canal_de_compra, 'canal_nombre': AR.NOMBRE_DEL_CANAL[venta.canal_de_compra],
            'motivo': venta.motivo or 'mensaje', 'motivo_nombre': AR.NOMBRE_DEL_MOTIVO[venta.motivo or 'mensaje'],
            'via': venta.via, 'via_nombre': dict(AR.VIAS).get(venta.via, ''),
            'origen': venta.origen, 'forma': venta.forma, 'forma_nombre': dict(AR.FORMAS)[venta.forma],
            'neto': dinero(venta.neto_centavos), 'devuelto': dinero(venta.devuelto_centavos),
            'neto_final': dinero(venta.neto_final_centavos),
            'recupera_cotizacion': venta.recupera_cotizacion,
            'comision_zona': dinero(venta.zona_comision_centavos), 'bono_zona': dinero(venta.zona_bono_centavos),
            'comision_estado': venta.comision_estado,
            'comision_estado_nombre': dict(AR.ESTADOS_DE_COMISION)[venta.comision_estado],
            'ruta': [*ruta, compro], 'persona': self._res_usuario(venta.persona_id) if venta.persona_id else None,
        }
        if gerencia:
            fila['vendedora'] = ({'id': venta.vendedora_id.id, 'nombre': venta.vendedora_id.name}
                                 if venta.vendedora_id else None)
            fila['atribuida_a'] = ['zona']
        return fila

    # ------------------------------------------------------------------
    # Los tres números estrella
    # ------------------------------------------------------------------

    @api.model
    def _res_cohorte(self, desde, hasta, personas=None):
        """Los casos que entraron a la Zona en el periodo, con cuántos le escribió la Zona, cuántos contestaron y
        cuántos compraron (hasta hoy, ya con las devoluciones restadas)."""
        inicio, fin = self._res_limites(desde, hasta)
        dominio = [('pasado_en', '>=', inicio), ('pasado_en', '<', fin)]
        if personas is not None:
            dominio.append(('persona_id', 'in', personas._za_con_sus_cuentas().ids))
        casos = self.sudo().search(dominio)
        compradores = set()
        if casos:
            for caso, total in self.env['dcasa.za.atribucion'].sudo()._read_group(
                    [('caso_id', 'in', casos.ids), ('estado', '=', 'activa')], ['caso_id'],
                    ['neto_final_centavos:sum']):
                if total > 0:
                    compradores.add(caso.id)
        escribio = casos.filtered('contactado_en')
        return {
            'casos': casos,
            'llegaron': len(casos), 'escribio': len(escribio),
            'respondio': len(self._res_respondieron(escribio)),
            'compro': len(casos.filtered(lambda c: c.id in compradores)),
            'compraron_contactados': len(escribio.filtered(lambda c: c.id in compradores)),
            'perdidos': casos.filtered(lambda c: c.etapa == 'perdido'),
            'abiertos': casos.filtered('abierto'),
        }

    @api.model
    def _res_embudo(self, cohorte):
        total = cohorte['llegaron']
        pasos = []
        for clave, nombre in PASOS_DEL_EMBUDO:
            cuantos = cohorte[clave]
            # Cada paso se compara con el anterior; «compró» solo con el total (puede comprar quien no contestó).
            anterior = pasos[-1]['cuantos'] if pasos and clave != 'compro' else None
            pasos.append({'clave': clave, 'nombre': nombre, 'cuantos': cuantos, 'pct_del_total': pct(cuantos, total),
                          'pct_del_anterior': pct(cuantos, anterior) if anterior is not None else None})
        motivos = dict(R.MOTIVOS_DE_PERDIDA)
        por_motivo = {}
        for caso in cohorte['perdidos']:
            por_motivo[caso.motivo_perdida or 'otro'] = por_motivo.get(caso.motivo_perdida or 'otro', 0) + 1
        return {
            'pasos': pasos,
            'perdidos': {'total': len(cohorte['perdidos']), 'por_motivo': [
                {'motivo': m, 'nombre': motivos.get(m, m), 'cuantos': n} for m, n in sorted(por_motivo.items())]},
            'abiertos': len(cohorte['abiertos']),
        }

    @api.model
    def _res_estrellas(self, ventas, cohorte):
        neto = sum(ventas.mapped('neto_final_centavos'))
        recuperado = sum(ventas.filtered('recupera_cotizacion').mapped('neto_final_centavos'))
        por_canal = {clave: dinero(sum(ventas.filtered(lambda v, c=clave: v.canal_de_compra == c).mapped(
            'neto_final_centavos'))) for clave, _n in AR.CANALES_DE_COMPRA}
        return {
            'vendido': {'monto': dinero(neto), 'ventas': len(ventas.filtered('neto_final_centavos')),
                        'por_canal': por_canal,
                        'texto': 'Lo cobrado en el periodo de lo que la Zona atribuye, sin ITBMS y con las '
                                 'devoluciones restadas.'},
            'tasa_cierre': {
                'sobre_pasados': pct(cohorte['compro'], cohorte['llegaron']),
                'sobre_contactados': pct(cohorte['compraron_contactados'], cohorte['escribio']),
                'pasados': cohorte['llegaron'], 'contactados': cohorte['escribio'], 'compraron': cohorte['compro'],
                'compraron_contactados': cohorte['compraron_contactados'],
                'texto': 'De los clientes que entraron a la Zona en el periodo: cuántos ya compraron, sobre los que le '
                         'pasaron y sobre los que la Zona contactó.'},
            'recuperado': {'monto': dinero(recuperado),
                           'ventas': len(ventas.filtered(lambda v: v.recupera_cotizacion and v.neto_final_centavos)),
                           'texto': 'Lo cobrado de clientes que entraron con una cotización sin pagar (abierta o '
                                    'vencida).'},
        }

    @api.model
    def _res_sin_mensaje(self, cohorte):
        """El número INFORMATIVO «Compraron sin que la Zona les escribiera» (solo Gerencia): de los clientes que
        entraron en el periodo, los que pagaron sin que la Zona les hubiera escrito antes del pago (cayeron a la zona
        roja y compraron solos). Son las compras que la regla vieja habría atribuido a la Zona y la nueva no. NO suma
        a nada."""
        filas = self.env['dcasa.za.atribucion'].sudo().search([
            ('caso_id', 'in', cohorte['casos'].ids), ('estado', '=', 'sin_mensaje')]).filtered(
            lambda f: f.neto_centavos > f.devuelto_centavos)   # con las devoluciones restadas
        return {
            'clientes': len(filas.partner_id), 'ventas': len(filas),
            'monto': dinero(sum(f.neto_centavos - f.devuelto_centavos for f in filas)),
            'texto': 'De los clientes que entraron a la Zona en el periodo: los que pagaron sin que la Zona les '
                     'hubiera escrito antes (por ejemplo, cayeron a la zona roja y compraron solos). No cuentan como '
                     'ventas de la Zona: no están en Dólares vendidos, ni en «Compró», ni en la tasa de cierre, ni en '
                     'la comisión. Es solo para que veas qué no se le atribuye.'}

    # ------------------------------------------------------------------
    # La tienda entera: lo que se compara «antes» y «con» la Zona
    # ------------------------------------------------------------------

    @api.model
    def _res_cobradas(self, desde, hasta):
        """``{factura: día de cobro}`` de las facturas de cliente cobradas por completo en el periodo."""
        Parcial = self.env['account.partial.reconcile'].sudo()
        parciales = Parcial.search([
            ('max_date', '>=', desde), ('max_date', '<=', hasta),
            '|', ('debit_move_id.move_id.move_type', '=', 'out_invoice'),
            ('credit_move_id.move_id.move_type', '=', 'out_invoice')], limit=MAX_FACTURAS_DE_LA_TIENDA)
        facturas = (parciales.debit_move_id.move_id | parciales.credit_move_id.move_id).filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and not m.dcasa_historica)
        dias, _notas = self.env['account.move'].sudo()._dcasa_dias_de_cobro_de(facturas)
        return {m: dias[m.id] for m in facturas if m.id in dias and desde <= dias[m.id] <= hasta}

    @api.model
    def _res_tienda(self, desde, hasta):
        """Lo que vendió TODA la tienda en un periodo (con las devoluciones restadas) y cuántas cotizaciones se
        pagaron."""
        cobradas = self._res_cobradas(desde, hasta)
        vendido = sum(round(abs(m.amount_untaxed_signed) * 100) for m in cobradas)
        notas = self.env['account.move'].sudo().search([
            ('move_type', '=', 'out_refund'), ('state', '=', 'posted'), ('date', '>=', desde), ('date', '<=', hasta)])
        devuelto = sum(round(abs(m.amount_untaxed_signed) * 100) for m in notas)
        inicio, fin = self._res_limites(desde, hasta)
        Orden = self.env['sale.order'].sudo()
        base = [('create_date', '>=', inicio), ('create_date', '<', fin), '!', '&', ('website_id', '!=', False),
                ('state', '=', 'draft')]
        cotizaciones = Orden.search_count(base)
        pagadas = Orden.search_count(base + DOMINIO_COTIZACION_PAGADA)
        dias = (hasta - desde).days + 1
        neto = vendido - devuelto
        return {
            'desde': fields.Date.to_string(desde), 'hasta': fields.Date.to_string(hasta), 'dias': dias,
            'ventas': dinero(neto), 'facturas': len(cobradas), 'devuelto': dinero(devuelto),
            'ventas_por_dia': dinero(neto / dias) if dias else 0.0,
            'ticket': dinero(vendido / len(cobradas)) if cobradas else None,
            'cotizaciones': cotizaciones, 'cotizaciones_pagadas': pagadas,
            'tasa_cotizaciones': pct(pagadas, cotizaciones),
            # una cotización necesita tiempo para pagarse: un periodo que terminó hace menos de 30 días aún no es justo
            'madura': hasta <= self._res_hoy() - timedelta(days=AR.DIAS_DE_VENTANA),
        }

    @api.model
    def _res_antes_vs_con(self, desde, hasta, ventas_zona):
        """La tienda entera ANTES de la Zona contra CON la Zona: dos periodos del MISMO LARGO y de SEMANAS COMPLETAS
        (el mismo número de semanas de cada lado, así cada día de la semana pesa igual: el sábado y el domingo venden
        más y comparar miércoles-domingo contra lunes-viernes, como se hacía antes del 2026-12-12, no dice nada).
        «Con» empieza el día en que empezó la Zona (o el ``desde`` pedido, si es posterior) y se recorta a semanas
        completas ya terminadas (el día de hoy, que no ha terminado, no entra); «antes» es otro periodo igual de
        largo que termina el día anterior al inicio de la Zona. Sin una semana completa con la Zona todavía no se
        puede comparar. Sin grupo de control."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        inicio = ajustes._inicio_efectivo()
        if not inicio:
            return {'disponible': False, 'motivo': 'La Zona todavía no empieza: aún no ha pasado ningún cliente.'}
        dia_inicio = H.a_local(inicio, self.env['dcasa.juan.ajustes'].obtener().horario()).date()
        con_desde = max(desde, dia_inicio)
        if con_desde > hasta:
            return {'disponible': False, 'inicio': fields.Date.to_string(dia_inicio),
                    'motivo': 'Este periodo es anterior al día en que empezó la Zona '
                              f'({dia_inicio.strftime("%d/%m/%Y")}). Elige uno desde ese día.'}
        # Solo cuentan los días ya terminados: una semana con el día de hoy a medias no es una semana completa.
        ultimo_dia = min(hasta, self._res_hoy() - timedelta(days=1))
        dias_disponibles = max(0, (ultimo_dia - con_desde).days + 1)
        semanas = dias_disponibles // 7
        if semanas < 1:
            return {'disponible': False, 'inicio': fields.Date.to_string(dia_inicio),
                    'motivo': 'Todavía no hay una semana completa con la Zona: aún no se puede comparar. Se '
                              'compara por semanas completas (de 7 días terminados) para que los fines de semana '
                              'pesen igual antes y ahora.'}
        largo = semanas * 7
        con_hasta = con_desde + timedelta(days=largo - 1)
        antes_hasta = dia_inicio - timedelta(days=1)
        antes_desde = antes_hasta - timedelta(days=largo - 1)
        antes, con = self._res_tienda(antes_desde, antes_hasta), self._res_tienda(con_desde, con_hasta)
        con['atribuido_a_la_zona'] = dinero(sum(ventas_zona.filtered(
            lambda v: con_desde <= v.pagada_el <= con_hasta).mapped('neto_final_centavos')))
        fuera = (hasta - con_hasta).days
        nota = (f'Se compara por semanas completas: {semanas} {"semana" if semanas == 1 else "semanas"} ({largo} días) '
                'de cada lado, para que los fines de semana pesen igual. ')
        if fuera > 0:
            nota += (f'{"Queda fuera 1 día" if fuera == 1 else f"Quedan fuera {fuera} días"} del final del periodo '
                     '(no completan otra semana o no han terminado). ')
        nota += ('Se compara la tienda entera, no solo lo que atribuye la Zona: la Zona actúa sobre todos desde el '
                 'inicio y no hay un grupo aparte con que medirla.')
        return {
            'disponible': True, 'inicio': fields.Date.to_string(dia_inicio), 'dias': largo, 'semanas': semanas,
            'recortado': fuera > 0, 'antes': antes, 'con': con,
            'cambio': {
                'ventas_por_dia_pct': (round(100.0 * (con['ventas_por_dia'] / antes['ventas_por_dia'] - 1), 1)
                                       if antes['ventas_por_dia'] else None),
                'tasa_cotizaciones_puntos': (round(con['tasa_cotizaciones'] - antes['tasa_cotizaciones'], 1)
                                             if con['tasa_cotizaciones'] is not None
                                             and antes['tasa_cotizaciones'] is not None
                                             and con['madura'] and antes['madura'] else None)},
            'sin_grupo_de_control': True,
            'nota': nota,
        }

    # ------------------------------------------------------------------
    # El esfuerzo
    # ------------------------------------------------------------------

    @api.model
    def _res_esfuerzo(self, desde, hasta, personas=None):
        """Mensajes por día y horas conectada al panel (lo de ``za_esfuerzo``, de un periodo libre). No mide el tiempo
        de respuesta ni hay metas del día."""
        dominio = [('dia', '>=', desde), ('dia', '<=', hasta)]
        if personas is not None:
            dominio.append(('usuario_id', 'in', personas._za_con_sus_cuentas().ids))
        sesiones = self.env['dcasa.za.sesion'].sudo().search(dominio, order='dia, usuario_id')
        dias = (hasta - desde).days + 1
        # Cada cuenta cuenta como su persona (persona_unica.py): un día con dos cuentas es UN día activo.
        principal = sesiones.usuario_id._za_mapa_de_principales()
        por_persona, por_dia, detalle = {}, {}, {}
        for s in sesiones:
            quien = principal[s.usuario_id.id]
            fila = por_persona.setdefault(quien.id, {
                'usuario': self._res_usuario(quien), 'mensajes': 0, 'segundos': 0, 'dias': set()})
            fila['mensajes'] += s.mensajes
            fila['segundos'] += s.segundos_conectada
            if s.mensajes or s.segundos_conectada:
                fila['dias'].add(s.dia)
            dia = por_dia.setdefault(fields.Date.to_string(s.dia), {'mensajes': 0, 'segundos': 0})
            dia['mensajes'] += s.mensajes
            dia['segundos'] += s.segundos_conectada
            suyo = detalle.setdefault((quien.id, s.dia), {'usuario': fila['usuario'], 'dia': fields.Date.to_string(
                s.dia), 'mensajes': 0, 'segundos': 0})
            suyo['mensajes'] += s.mensajes
            suyo['segundos'] += s.segundos_conectada
        total_mensajes = sum(f['mensajes'] for f in por_persona.values())
        total_segundos = sum(f['segundos'] for f in por_persona.values())
        return {
            'por_persona': [{'usuario': f['usuario'], 'mensajes': f['mensajes'],
                             'horas_conectada': round(f['segundos'] / 3600.0, 2), 'dias_activos': len(f['dias']),
                             'mensajes_por_dia': round(f['mensajes'] / dias, 1)} for f in por_persona.values()],
            'por_dia': [{'dia': d, 'mensajes': v['mensajes'], 'horas_conectada': round(v['segundos'] / 3600.0, 2)}
                        for d, v in sorted(por_dia.items())],
            'mensajes': total_mensajes, 'horas_conectada': round(total_segundos / 3600.0, 2),
            'mensajes_por_dia': round(total_mensajes / dias, 1),
            'detalle': [{'usuario': d['usuario'], 'dia': d['dia'], 'mensajes': d['mensajes'],
                         'horas_conectada': round(d['segundos'] / 3600.0, 2)} for d in detalle.values()],
        }

    # ------------------------------------------------------------------
    # La comisión
    # ------------------------------------------------------------------

    @api.model
    def _res_reglas_a_la_vista(self):
        reglas = self.env['dcasa.za.comision.reglas']._reglas_de()
        return {'numero': reglas['numero'], 'configurada': reglas['hay_cifras'],
                'desde': H.a_iso(reglas['vigente_desde']) if reglas['vigente_desde'] else None,
                'comision_pct': reglas['comision_pct'] or None, 'tienda_pct': reglas['tienda_pct'] or None,
                'bono_pct': reglas['bono_pct'] or None}

    @api.model
    def _res_comision(self, desde, hasta, personas=None, gerencia=True):
        """Lo devengado en el periodo, lo ya pagado y lo que se le debe (el saldo del libro, que es la suma)."""
        Libro = self.env['dcasa.za.comision.movimiento'].sudo()
        inicio, fin = self._res_limites(desde, hasta)
        if personas is None:
            ids = set(Libro.search([]).usuario_id.ids) | set(self.env['res.users']._za_personas().ids)
            personas = self.env['res.users'].sudo().with_context(active_test=False).browse(sorted(ids))
        # Una fila por persona: sus otras cuentas y sus agentes, sumados bajo ella (persona_unica.py).
        personas = personas._za_principales().sorted('id')
        saldos = Libro._saldos_por_persona(personas, inicio, fin)
        filas = [{'usuario': self._res_usuario(u),
                  'devengado': dinero(saldos[u.id]['devengado']), 'pagado': dinero(saldos[u.id]['pagado']),
                  'pendiente': dinero(saldos[u.id]['pendiente'])} for u in personas]
        resultado = {'personas': filas, 'devengado': dinero(sum(s['devengado'] for s in saldos.values())),
                     'pagado': dinero(sum(s['pagado'] for s in saldos.values())),
                     'pendiente': dinero(sum(s['pendiente'] for s in saldos.values())),
                     'reglas': self._res_reglas_a_la_vista()}
        if gerencia:
            ventas = self._res_ventas(desde, hasta)
            resultado['sin_cifras'] = len(ventas.filtered(lambda v: v.comision_estado == 'sin-reglas'))
            resultado['web'] = len(ventas.filtered(lambda v: v.comision_estado == 'web'))
        return resultado
