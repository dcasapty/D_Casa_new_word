"""Brian lee las pantallas de Juan (2026-11-06, «Brian al día»): Resumen, Reparto y las cotizaciones que vencen solas.
Y, desde el 2026-11-12, «Costos de IA» (``costos_de_juan``: cuánto se le debe a Meta), solo Gerencia y administradores.

Las mismas cifras de las pantallas (``dcasa.juan.panel.resumen``/``tasas_de_cierre``/``reparto`` y el dominio del cron
de ``sale_origen``), leídas como quien pregunta: la vendedora ve lo que ve en su pantalla (en el Reparto, solo lo suyo;
con «Cada vendedora ve solo sus documentos», sus ventas y cotizaciones), Gerencia ve a todo el equipo. Nada lo calcula
el modelo de IA, y nada de esto cambia datos: sacar a una vendedora del reparto o cambiar los días de una cotización se
hace en la pantalla (Gerencia).
"""
from datetime import timedelta

from odoo import models
from odoo.addons.dcasa_brian.models import herramientas_comun as c
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.exceptions import AccessError

from . import panel_calculos as C
from .sale_origen import ORIGENES_QUE_VENCEN, PAGOS_EN_CURSO, hoy_en_panama

VENTAS = ('sales_team.group_sale_salesman',)
GERENCIA_O_ADMIN = (('sales_team.group_sale_manager', 'base.group_system'),)
ESTADOS_DEL_TOPE = {
    'bien': 'vas bien',
    'en_riesgo': 'a este ritmo vas a pasar el tope',
    'alcanzado': 'tope alcanzado: Juan sigue contestando, con el modelo económico',
    'sin_tope': 'no hay un tope puesto en Ajustes de Juan',
}
DONDE_SE_PAGA = ('Brian no marca pagos: después de pagarle a Meta, en Conversaciones › Costos de IA se toca «Pagar» y '
                 'el saldo vuelve a $0 (con «Deshacer» si fue sin querer).')
PARAM_PERIODO_JUAN = {'type': 'string', 'enum': list(C.PERIODOS),
                      'description': 'hoy, 7_dias, 30_dias, 90_dias o 12_meses (hora de Panamá). Por defecto, hoy.'}
# El Resumen entiende más periodos y un «desde / hasta» (hasta 366 días): ver ``panel_serie.py``.
PARAM_PERIODO_RESUMEN = {
    'type': 'string', 'enum': list(C.PERIODOS_CON_NOMBRE),
    'description': 'hoy, ayer, 7_dias, 30_dias, 90_dias, 12_meses, este_mes o mes_pasado (hora de Panamá). Por '
                   'defecto, hoy. Si das «desde»/«hasta», se ignora.'}
PARAM_DESDE_RESUMEN = {'type': 'string', 'description': 'Primer día dd/mm/aaaa, p. ej. «01/10/2026». Sirve para un '
                                                        'mes u otro rango de hasta 366 días.'}
PARAM_HASTA_RESUMEN = {'type': 'string', 'description': 'Último día dd/mm/aaaa. Sin él, hasta hoy.'}
PARAM_POR_DIA = {'type': 'boolean', 'description': 'true para ver también día por día (o mes por mes si son más de 62 '
                                                   'días): mensajes, clientes, resueltas y lo facturado.'}
ESTADOS_DEL_REPARTO = {
    'disponible': 'disponible: recibe',
    'no_disponible': 'se marcó «No disponible»: no recibe',
    'inactiva': 'sin usar el sistema hace rato: no recibe',
    'fuera': 'Gerencia la sacó del reparto',
    'interviene': 'Gerencia o administradora: no recibe',
}
MAX_COTIZACIONES = 20


def _porcentaje(valor):
    return '—' if valor is None else f'{valor:g} %'


def _ventas(parte):
    return f"{c.plural(parte['facturas'], 'factura')} · {c.moneda(parte['monto'])}"


class BrianHerramientasConversaciones(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='resumen_de_conversaciones',
        descripcion='El Resumen de Juan (Conversaciones › Resumen): mensajes, clientes, lo que Juan resolvió solo, '
                    'oportunidades, ventas atribuidas, tasa de cierre, cuánto se tarda en contestar y los comentarios '
                    'de Instagram y Facebook (preguntas respondidas y quejas). De hoy, ayer, los últimos días, este '
                    'mes, el mes pasado o cualquier rango «desde/hasta» de hasta 366 días, con la comparación contra '
                    'el periodo anterior; con «por_dia» también día por día.',
        parametros={'periodo': PARAM_PERIODO_RESUMEN, 'desde': PARAM_DESDE_RESUMEN, 'hasta': PARAM_HASTA_RESUMEN,
                    'por_dia': PARAM_POR_DIA},
        nivel='lectura', categoria='ventas', grupos=VENTAS,
        ejemplos=['¿cuál es la tasa de cierre de Juan?', '¿cuántas conversaciones hubo esta semana? → 7_dias',
                  '¿cuánto vendió Juan este mes? → este_mes', '¿y ayer? → ayer',
                  '¿cuántos mensajes entraron cada día de octubre? → desde 01/10/2026, hasta 31/10/2026, por_dia',
                  '¿cuántos comentarios de Instagram respondió Juan esta semana? → 7_dias'],
    )
    def _h_resumen_de_conversaciones(self, periodo='hoy', desde=None, hasta=None, por_dia=False):
        panel = self.env['dcasa.juan.panel']
        if desde or hasta:
            # «desde/hasta» mandan sobre «periodo» (como en el resto de Brian); sin «desde», empieza hoy.
            hoy = self._b_hoy()
            primero = c.leer_fecha(desde, 'fecha inicial', hoy) or hoy
            ultimo = c.leer_fecha(hasta, 'fecha final', hoy) or hoy
            argumentos = ('rango', primero.isoformat(), ultimo.isoformat())
        elif periodo in C.PERIODOS_CON_NOMBRE:
            argumentos = (periodo,)
        else:
            raise BrianError(f'Periodo desconocido. Usa {", ".join(C.PERIODOS_CON_NOMBRE)}, o «desde» y «hasta».')
        rango = panel._rango_pedido(*argumentos)
        r = panel.resumen(*argumentos)
        ventas, tasa, primera = r['ventas'], r['tasa_de_cierre'], r['primera_respuesta']
        datos = {
            'periodo': r['periodo_nombre'],
            'mensajes': {'de_clientes': r['mensajes']['entrantes'], 'de_juan': r['mensajes']['del_asistente'],
                         'de_vendedoras': r['mensajes']['de_vendedoras']},
            'clientes_que_escribieron': r['clientes_unicos'],
            'conversaciones': r['conversaciones'],
            'resueltas_por_juan_sin_una_persona': r['resueltas_sin_humano'],
            'oportunidades_creadas': r['oportunidades_creadas'],
            'ventas_atribuidas_sin_itbms': {
                'solo_juan': _ventas(ventas['solo_juan']),
                'juan_y_una_persona': _ventas(ventas['juan_y_vendedora']),
                'solo_personas': _ventas(ventas['solo_vendedora']),
                'de_una_cotizacion_de_juan': _ventas(ventas['de_cotizacion_de_juan']),
            },
            'tasa_de_cierre': {'total': _porcentaje(tasa['total']['tasa']),
                               'juan_y_una_persona': _porcentaje(tasa['juan_y_vendedora']['tasa']),
                               'solo_juan': _porcentaje(tasa['solo_juan']['tasa'])},
            'tasa_de_cierre_por_periodo': {fila['nombre']: _porcentaje(fila['total']['tasa'])
                                           for fila in panel.tasas_de_cierre()},
            'primera_respuesta': {'de_juan_o_una_persona': primera['cualquiera_texto'] or '—',
                                  'de_una_persona': primera['persona_texto'] or '—'},
            'esperan_a_una_persona_ahora': r['necesitan_atencion'],
            'juan': ('conectado' if r['bot_conectado'] else 'sin conectar') + ' y '
                    + ('encendido' if r['bot_encendido'] else 'apagado'),
            'como_se_cuenta': 'Tasa de cierre = facturas pagadas del periodo de clientes con quienes habló Juan en '
                              f'los {ventas["ventana_dias"]} días antes ÷ conversaciones del periodo × 100. Es '
                              'atribución por conversación, no causalidad. «Solo personas» es de referencia: no se '
                              'le atribuye a Juan.',
        }
        datos['comparado_con_el_periodo_anterior'] = self._comparacion_en_palabras(r['comparacion'])
        datos['comentarios'] = self._comentarios_del_periodo(rango['inicio'], rango['fin'])
        if por_dia:
            datos['por_dia'] = self._serie_en_palabras(panel.serie_por_dia(*argumentos))
        alcance = c.alcance(self.env)
        if alcance:
            datos['alcance'] = alcance
        return datos

    @staticmethod
    def _comparacion_en_palabras(comparacion):
        """«+12 %» o «sin datos antes» (si antes no hubo nada, no hay porcentaje que calcular)."""
        def cambio(clave):
            valor = comparacion[clave]['cambio_pct']
            return 'sin datos antes' if valor is None else f'{valor:+g} %'
        return {
            'periodo_anterior': f'del {c.fecha(comparacion["desde_dia"])} al {c.fecha(comparacion["hasta_dia"])} '
                                f'({c.plural(comparacion["dias"], "día")})',
            'mensajes': cambio('mensajes'), 'clientes_que_escribieron': cambio('clientes_unicos'),
            'resueltas_por_juan_sin_una_persona': cambio('resueltas_sin_humano'),
            'oportunidades_creadas': cambio('oportunidades_creadas'), 'ventas_atribuidas': cambio('ventas_monto'),
        }

    @staticmethod
    def _serie_en_palabras(serie):
        """La serie día por día (o mes por mes) en renglones cortos, con el dinero ya escrito. La Zona solo sale si
        quien pregunta es de Gerencia. Los totales de clientes y resueltas no son la suma de los días."""
        def renglon(f):
            fila = {'dia': f['nombre'], 'mensajes_recibidos': f['mensajes_recibidos'],
                    'mensajes_enviados': f['mensajes_enviados'], 'clientes_unicos': f['clientes_unicos'],
                    'resueltas_sin_una_persona': f['resueltas_sin_humano'],
                    'facturado_por_el_asistente': c.moneda(f['facturado_asistente']),
                    'total_facturado': c.moneda(f['facturado_total'])}
            if f['facturado_zona'] is not None:
                fila['facturado_por_la_zona'] = c.moneda(f['facturado_zona'])
            return fila
        total = serie['totales']
        return {
            'agrupado_por': serie['agrupado'], 'filas': [renglon(f) for f in serie['filas']],
            'nota': 'Facturado = facturas pagadas, sin ITBMS, el día de la factura (la Zona: el día que se terminó de '
                    'pagar, con devoluciones restadas). Una venta puede ser del asistente y de la Zona a la vez: no '
                    'se suman. Un cliente que escribe dos días sale en los dos: el total de clientes y de resueltas '
                    f'no es la suma de los días (clientes en el periodo: {total["clientes_unicos"]}, resueltas sin '
                    f'una persona: {total["resueltas_sin_humano"]}).',
        }

    def _comentarios_del_periodo(self, inicio, fin):
        """Los comentarios de Instagram y Facebook que atendió Juan en el periodo (por la hora del comentario;
        ``inicio`` y ``fin`` en UTC): cuántas preguntas respondió por privado, cuántas no pudo y cuántas quejas pasaron
        a Gerencia. Solo cifras, sin nombres ni lo que escribió nadie."""
        self.env.cr.execute("""
            SELECT clase, privada, COUNT(*) FROM dcasa_comentario
             WHERE ts >= %s AND ts < %s GROUP BY clase, privada""", [inicio, fin])
        cuentas = {(clase, privada): n for clase, privada, n in self.env.cr.fetchall()}
        preguntas = {privada: n for (clase, privada), n in cuentas.items() if clase == 'pregunta'}
        en_curso = ('pendiente', 'reintento')
        return {
            'preguntas_respondidas': preguntas.get('respondida', 0),
            'preguntas_sin_respuesta_de_juan': sum(n for privada, n in preguntas.items()
                                                   if privada != 'respondida' and privada not in en_curso),
            'preguntas_en_curso': sum(n for privada, n in preguntas.items() if privada in en_curso),
            'quejas_avisadas_a_gerencia': sum(n for (clase, _p), n in cuentas.items() if clase == 'queja'),
            'sin_clasificar': sum(n for (clase, _p), n in cuentas.items() if clase == 'sin_clasificar'),
            'como_se_cuenta': 'Solo los comentarios que Juan atendió con «Responder comentarios» encendido (Ajustes de '
                              'Juan). Los que no preguntan nada (etiquetas, emojis, saludos, elogios) no se cuentan. '
                              '«Sin respuesta de Juan» son las preguntas que Meta no dejó responder, que Juan no pudo '
                              'preparar (falló la IA u Odoo), que atendía una persona, de alguien que ya llegó a su '
                              'tope por persona o de cuando se apagó. «En curso»: Juan todavía las está respondiendo.',
        }

    @herramienta(
        nombre='reparto_de_conversaciones',
        descripcion='Cómo reparte Juan los clientes entre las vendedoras: el modo, quién está activa y recibe, cuántas '
                    'recibió cada una, a quién le esperan clientes, cuántos esperan sin dueña y (Gerencia) qué '
                    'clientes cambiaron de mano: quién tomó el cliente de quién.',
        parametros={'periodo': PARAM_PERIODO_JUAN},
        nivel='lectura', categoria='ventas', grupos=VENTAS,
        ejemplos=['¿a quién le está pasando clientes Juan?', '¿qué vendedoras están activas?',
                  '¿cuántos clientes me pasó Juan hoy?',
                  '¿alguna vendedora le tomó clientes a otra esta semana? → 7_dias'],
    )
    def _h_reparto_de_conversaciones(self, periodo='hoy'):
        if periodo not in C.PERIODOS:
            raise BrianError(f'Periodo desconocido. Usa {", ".join(C.PERIODOS)}.')
        d = self.env['dcasa.juan.panel'].reparto(periodo)

        def fila(f):
            salida = {'nombre': f['nombre'], 'estado': ESTADOS_DEL_REPARTO.get(f['estado'], f['estado']),
                      'recibidas': f['recibidas'], 'clientes_esperandole': f['abiertas']}
            if f.get('fuera_hasta'):
                salida['fuera_hasta'] = c.fecha(f['fuera_hasta'])
            return salida
        datos = {
            'periodo': d['periodo_nombre'],
            'modo': d['modo_nombre'],
            'reglas': {
                'recibe_solo_quien_uso_el_sistema_en_minutos': d['minutos_activa'] or 'apagado',
                'pasa_a_otra_si_no_contesta_en_minutos': d['minutos_reasignar'] or 'nunca',
                'dias_que_un_cliente_sigue_con_su_vendedora': d['dias_misma_vendedora'],
                'maximo_de_clientes_sin_contestar_a_la_vez': d['max_esperando'] or 'sin límite',
            },
            'tu': fila(d['yo']),
        }
        if d['es_gerencia']:
            datos['equipo'] = [fila(f) for f in d['equipo']]
            datos['no_reciben'] = d['no_reciben']
            sin_dueno = d['sin_dueno'] or {}
            datos['esperan_sin_duena'] = sin_dueno.get('conversaciones', 0)
            if sin_dueno.get('espera_mas_min') is not None:
                datos['la_que_mas_espera_sin_duena_min'] = sin_dueno['espera_mas_min']
            # Sin los nombres de los clientes (los escribieron ellos): quién, de quién, cuándo y cómo.
            cambios = d['cambios_de_mano'] or {'filas': [], 'mas': 0}
            datos['clientes_que_cambiaron_de_mano'] = {
                'total': len(cambios['filas']) + cambios['mas'],
                'mas_recientes': [{'cuando': f['momento_texto'], 'de': f['de'], 'a': f['a'], 'como': f['como']}
                                  for f in cambios['filas'][:10]],
            }
        else:
            datos['alcance'] = 'solo lo tuyo: los números de las demás los ve Gerencia'
        if d['modo'] == 'manual':
            datos['nota'] = ('El reparto está apagado: Juan no le asigna clientes a nadie (la toma quien quiera). Lo '
                             'enciende Gerencia en Conversaciones › Reparto.')
        return datos

    @herramienta(
        nombre='cotizaciones_que_vencen',
        descripcion='Las cotizaciones del chatbot (Juan) y de la web que se cancelan solas si nadie las confirma: '
                    'cuáles vencen en los próximos días, cuántos días quedan abiertas y qué no se toca.',
        parametros={
            'dias': {'type': 'integer', 'description': 'Las que vencen de hoy a esos días (0 a 30). Por defecto 3.'},
            'limite': c.PARAM_LIMITE,
        },
        nivel='lectura', categoria='ventas', grupos=VENTAS, texto_externo=True,   # el nombre lo dio el cliente
        ejemplos=['¿qué cotizaciones de Juan vencen pronto?', '¿cuántos días queda abierta una cotización de la web?'],
    )
    def _h_cotizaciones_que_vencen(self, dias=3, limite=10):
        if isinstance(dias, bool) or not isinstance(dias, int) or not 0 <= dias <= 30:
            raise BrianError('«dias» va de 0 a 30.')
        abierta = self.env['dcasa.juan.ajustes'].sudo().obtener().cotizacion_dias_abierta
        hoy = hoy_en_panama()
        Orden = self.env['sale.order']   # como quien pregunta: «Cada vendedora ve solo sus documentos» se respeta
        visibles = Orden.search([('dcasa_origen', 'in', ORIGENES_QUE_VENCEN), ('state', 'in', ('draft', 'sent')),
                                 ('validity_date', '!=', False),
                                 ('validity_date', '<=', hoy + timedelta(days=dias))])
        # Lo mismo que el cron NO cancela (bloqueadas, con factura, con pago en curso, apartados): fuera de la lista. Se
        # mira con sudo sobre las que esta persona ya puede ver (los pagos y facturas no siempre los lee una vendedora).
        excluir = [('locked', '=', False), ('transaction_ids', 'not any', [('state', 'in', PAGOS_EN_CURSO)]),
                   ('order_line', 'not any', [('invoice_lines.move_id.state', '!=', 'cancel')])]
        if 'dcasa_apartado_vence' in Orden._fields:
            excluir.append(('dcasa_apartado_vence', '=', False))
        se_cancelan = Orden.sudo().search(excluir + [('id', 'in', visibles.ids)], order='validity_date asc, id asc')
        ordenes = Orden.browse(se_cancelan[:min(c.limite(limite), MAX_COTIZACIONES)].ids)
        origenes = dict(Orden._fields['dcasa_origen']._description_selection(self.env))
        filas = [{'numero': o.name, 'cliente': o.partner_id.display_name or '',
                  'origen': origenes.get(o.dcasa_origen, o.dcasa_origen), 'total': c.moneda(o.amount_total),
                  'valida_hasta': c.fecha(o.validity_date),
                  'ya_vencio': o.validity_date < hoy} for o in ordenes]
        datos = {
            'dias_que_queda_abierta': abierta or 'apagado: no se cancela ninguna sola',
            'vencen_hasta': c.fecha(hoy + timedelta(days=dias)),
            'total': len(se_cancelan),
            'cotizaciones': filas,
            'como_funciona': 'Una cotización del chatbot o de la web queda válida hasta hoy + los días de Ajustes de '
                             'Juan; cada hora se cancela (nunca se borra) la que pasó esa fecha sin confirmar. No se '
                             'tocan las de las vendedoras, las bloqueadas, las que tienen factura, pago en curso o '
                             'apartado, ni las tocadas hace menos de 12 horas. Para darle más días: «Establecer como '
                             'cotización» (si ya se canceló) o cambiar su fecha de validez.',
        }
        alcance = c.alcance(self.env, 'cotizaciones')
        if alcance:
            datos['alcance'] = alcance
        return datos

    @herramienta(
        nombre='costos_de_juan',
        descripcion='Cuánto se le debe a Meta por la IA de Juan (Conversaciones › Costos de IA): lo que hay por pagar '
                    '(lo consumido desde el último pago), el último pago, el gasto del mes y el tope. No marca pagos.',
        nivel='lectura', categoria='ventas', grupos=GERENCIA_O_ADMIN,
        ejemplos=['¿cuánto le debo a Meta de la IA?', '¿cuánto llevamos gastado en IA este mes?',
                  '¿cuándo fue el último pago de la IA?', 'marca como pagada la IA → dile dónde está «Pagar»'],
    )
    def _h_costos_de_juan(self):
        panel = self.env['dcasa.juan.panel']
        try:
            panel._exigir_pagos()   # Gerencia o administrador, como quien pregunta (sin sudo)
        except AccessError as error:
            raise BrianError(str(error)) from None
        d = panel._datos_de_costos()
        if not d.get('ok'):
            # Sin el Worker no hay cifras de hoy: se dice, no se inventan. El último pago sí se sabe (está en Odoo).
            ultimo = panel._saldo_ia()['ultimo']
            causa = ('Falta conectar el bot (Worker de Juan)' if not d.get('configurado')
                     else d.get('mensaje') or 'No pude hablar con el Worker')
            return self._con_boton_de_costos({
                'sin_cifras': f"{causa}: {d.get('detalle') or ''} Sin eso no hay cifras de hoy; no se inventan.",
                'ultimo_pago': self._texto_ultimo_pago_ia(ultimo),
                'para_marcar_un_pago': DONDE_SE_PAGA,
            })
        pagos = d['pagos']
        por_pagar = c.moneda(pagos['saldo'])
        if pagos['aprox']:
            por_pagar += f" (aprox.: {pagos['aprox_texto'] or 'puede ser un poco más'})"
        return self._con_boton_de_costos({
            'por_pagar_a_meta': por_pagar,
            'ultimo_pago': self._texto_ultimo_pago_ia(pagos['ultimo']),
            'gasto_del_mes': {
                'mes': d['mes_nombre'], 'gasto': c.moneda(d['gasto_usd']),
                'tope': c.moneda(d['tope_usd']) if d['tope_usd'] else 'sin tope',
                'porcentaje_del_tope': _porcentaje(d['porcentaje_del_tope']),
                'si_sigue_este_ritmo_termina_en': ('todavía es pronto para proyectar' if d['proyeccion_usd'] is None
                                                   else c.moneda(d['proyeccion_usd'])),
                'estado': ESTADOS_DEL_TOPE.get(d['estado_del_tope'], d['estado_del_tope']),
            },
            'como_se_cuenta': 'Por pagar = lo que la IA de Juan consumió desde el último pago marcado (sin pagos, lo '
                              'del mes). Lo cobra Meta; lo mide el Worker de Juan. El gasto del mes sigue completo.',
            'para_marcar_un_pago': DONDE_SE_PAGA,
        })

    def _con_boton_de_costos(self, datos):
        """Agrega el botón a «Costos de IA» (donde está «Pagar»), solo si quien pregunta ve ese menú."""
        menu = self.env.ref('dcasa_conversaciones.menu_dcasa_panel_costos', raise_if_not_found=False)
        destino = self._b_destino_de_menu(menu, 'Costos de IA') if menu and self._b_menu_visible(menu) else None
        if destino:
            datos['abrir'] = destino
        return datos

    def _texto_ultimo_pago_ia(self, ultimo):
        if not ultimo:
            return 'ninguno todavía'
        return {'monto': c.moneda(ultimo['monto']), 'fecha': ultimo['texto']}
