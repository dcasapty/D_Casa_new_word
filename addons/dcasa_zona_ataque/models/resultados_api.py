"""La API de los resultados de la Zona de Ataque (para la pantalla de gerencia y la pestaña «Resultados» de la persona).

Métodos públicos de ``dcasa.za.caso`` (por RPC): todos exigen el rol EN EL SERVIDOR, validan cada argumento y devuelven
diccionarios listos para JSON. Los errores son ``UserError`` o ``AccessError`` con el texto en español.

CONTRATO PARA QUIEN HAGA LA PANTALLA ------------------------------------ Los periodos son días de Panamá,
``'AAAA-MM-DD'``, con los dos extremos incluidos. Sin ``desde``/``hasta``: los últimos 30 días hasta hoy. Los montos
son dólares (sin ITBMS), con dos decimales; los porcentajes, con un decimal, o ``null`` si no hay con qué compararlos
(nunca un «0 %» que engañe).

``za_resultados(desde=None, hasta=None, filtro=None)`` — SOLO Gerencia y administración (un agente o la persona de la
Zona: nada)::

    {periodo{desde, hasta, dias}, generado_en, filtro, filtros[{clave, nombre, cuantas}],                # zona · juan
    · vendedoras · todas estrellas{ vendido{monto, ventas, por_canal{chat, tienda, web}, texto},
    tasa_cierre{sobre_pasados, sobre_contactados, pasados, contactados, compraron, compraron_contactados, texto},
    recuperado{monto, ventas, texto}}, antes_vs_con{disponible, motivo?, inicio, dias, sin_grupo_de_control, nota,
    antes{desde, hasta, dias, ventas, facturas, devuelto, ventas_por_dia, ticket, cotizaciones, cotizaciones_pagadas,
    tasa_cotizaciones, madura}, con{… lo mismo …, atribuido_a_la_zona}, cambio{ventas_por_dia_pct,
    tasa_cotizaciones_puntos}, semanas, recortado},   # SEMANAS COMPLETAS del mismo largo de cada lado (2026-12-12):
    sin una semana completa terminada, ``disponible: false`` y el ``motivo``
    embudo{pasos[{clave, nombre, cuantos, pct_del_total, pct_del_anterior}],   # llegaron
    → escribió → respondió → compró perdidos{total, por_motivo[]}, abiertos},
    compraron_sin_mensaje{clientes, ventas, monto, texto},   # INFORMATIVO: pagaron sin que la Zona les escribiera
    cotizaciones_zona{cotizaciones{cuantas, monto}, pagadas{cuantas, monto, pct, pct_monto}, abiertas{…},
    vencidas{…}, confirmadas_sin_pagar{…}, texto, por_persona[{usuario|null, … las mismas cifras …}]},
    # las que ARMÓ la Zona en el periodo (sin ITBMS); ver resultados_cotizaciones.py
    ventas{filas[], total, hay_mas, monto,
    filtro}, esfuerzo{por_persona[{usuario, mensajes, horas_conectada, dias_activos, mensajes_por_dia}], por_dia[],
    mensajes, horas_conectada, mensajes_por_dia, detalle[]},     # el mismo detalle de ``za_esfuerzo``
    comision{personas[{usuario, devengado, pagado, pendiente}], devengado, pagado, pendiente, reglas{numero,
    configurada, desde, comision_pct, tienda_pct, bono_pct}, sin_cifras, web},
    avisos[]}

  Cada fila de ``ventas.filas`` (la Zona): ``{id, caso_id, factura, cliente{id, nombre}, fecha, canal, canal_nombre,
  via, via_nombre, motivo, motivo_nombre, origen, forma, forma_nombre, neto, devuelto, neto_final, recupera_cotizacion,
  comision_zona, bono_zona, comision_estado, comision_estado_nombre, ruta[{hito, nombre, cuando, texto_cuando}],
  persona, vendedora, atribuida_a[]}``. La ruta termina con «Compró» (y su canal). ``forma`` =
  ``por_su_cuenta`` (la Zona lo consiguió sola) o ``recorrido`` (hizo todo el camino). Con los filtros ``juan``,
  ``vendedoras`` o ``todas`` las filas son facturas cobradas de la tienda: ``{factura, cliente, fecha, neto,
  neto_final, origen, origen_nombre, vendedora, atribuida_a[], ruta[]}`` (la ruta solo la trae la que también es de la
  Zona).

``za_mis_resultados(dias=30)`` — la persona de la Zona (y Gerencia, que si no es persona recibe ``es_persona: false``
y todo en cero). Un agente: ``AccessError``. SOLO sus cifras: nada de lo que venden las vendedoras ni de otras
personas::

    {es_persona, periodo{desde, hasta, dias}, generado_en, persona{id, nombre},
     estrellas{vendido, tasa_cierre, recuperado},                   # como arriba, solo suyas
     embudo{pasos[], perdidos{}, abiertos},
     cotizaciones_zona{… como arriba, solo las suyas y sin ``por_persona`` …},
     ventas[{… como arriba, sin ``vendedora`` ni ``atribuida_a`` …}],
     comision{devengado, pagado, pendiente, hoy, mes, reglas{…}},   # en tiempo real, del libro
     esfuerzo{mensajes, horas_conectada, mensajes_por_dia, por_dia[], detalle[]}}

``za_registrar_pago(usuario_id, monto, nota)`` y ``za_ajustar_comision(usuario_id, monto, motivo)`` — SOLO Gerencia:
asientan en el libro (un pago resta lo que se le debe; un ajuste suma o resta, con motivo). Nada se edita ni se borra.
"""
import math
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError, UserError

from .ajustes import es_gerencia, es_persona
from .resultados import FILTROS_DE_VENTAS, LIMITE_DE_FILAS, dinero

MAX_DIAS_PERSONA = 366
MAX_MONTO = 1_000_000


def _monto(valor, nombre='monto', con_signo=False):
    """Un monto en dólares (número de verdad, finito, con a lo más dos decimales) en centavos."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        raise UserError(f'«{nombre}» tiene que ser un número.')
    centavos = round(valor * 100)
    if abs(valor * 100 - centavos) > 1e-6:
        raise UserError(f'«{nombre}» no puede tener más de dos decimales.')
    if (not con_signo and centavos <= 0) or (con_signo and centavos == 0) or abs(valor) > MAX_MONTO:
        raise UserError(f'«{nombre}» tiene que ser un monto válido{"" if con_signo else " mayor que cero"}.')
    return centavos


class ZaCasoResultadosApi(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Gerencia
    # ------------------------------------------------------------------

    @api.model
    def za_resultados(self, desde=None, hasta=None, filtro=None):
        """Todos los resultados de la Zona para Gerencia y administración (ver el contrato arriba)."""
        self._za_quien(solo_gerencia=True)
        filtro = filtro or 'zona'
        if not isinstance(filtro, str) or filtro not in dict(FILTROS_DE_VENTAS):
            raise UserError(self.env._('Ese filtro no existe. Los que hay: %s.', ', '.join(dict(FILTROS_DE_VENTAS))))
        desde, hasta = self._res_periodo(desde, hasta)
        ventas = self._res_ventas(desde, hasta)
        cohorte = self._res_cohorte(desde, hasta)
        comision = self._res_comision(desde, hasta)
        cobradas = self._res_cobradas_de_la_tienda(desde, hasta)
        avisos = []
        if not comision['reglas']['configurada']:
            avisos.append(self.env._(
                'Todavía no hay cifras de comisión de la Zona: no se calcula ninguna. Ponlas en CRM › Configuración › '
                'Zona de Ataque › Cifras de la comisión.'))
        return {
            'periodo': {'desde': fields.Date.to_string(desde), 'hasta': fields.Date.to_string(hasta),
                        'dias': (hasta - desde).days + 1},
            'generado_en': H.a_iso(fields.Datetime.now()),
            'filtro': filtro,
            'estrellas': self._res_estrellas(ventas, cohorte),
            'antes_vs_con': self._res_antes_vs_con(desde, hasta, ventas),
            'embudo': self._res_embudo(cohorte),
            'compraron_sin_mensaje': self._res_sin_mensaje(cohorte),
            'cotizaciones_zona': self._res_cotizaciones_zona(desde, hasta),
            'ventas': self._res_filas(cobradas, ventas, filtro),
            'esfuerzo': self._res_esfuerzo(desde, hasta),
            'comision': comision,
            'avisos': avisos,
            **self._res_filtros(cobradas, ventas),
        }

    @api.model
    def _res_cobradas_de_la_tienda(self, desde, hasta):
        """Las facturas cobradas en el periodo, de más nueva a más vieja: ``[(factura, día)]``."""
        cobradas = self._res_cobradas(desde, hasta)
        return sorted(cobradas.items(), key=lambda par: (par[1], par[0].id), reverse=True)

    @api.model
    def _res_filtros(self, cobradas, ventas):
        """Los filtros de ventas con su conteo (cuántas facturas cobradas hay de cada tipo)."""
        facturas = [m for m, _dia in cobradas]
        cuentas = {'zona': len(ventas), 'juan': sum(1 for m in facturas if m.dcasa_origen == 'chatbot'),
                   'vendedoras': sum(1 for m in facturas if m.dcasa_origen == 'vendedora'),
                   'todas': len(set(facturas) | set(ventas.move_id))}
        return {'filtros': [{'clave': clave, 'nombre': nombre, 'cuantas': cuentas[clave]}
                            for clave, nombre in FILTROS_DE_VENTAS]}

    @api.model
    def _res_filas(self, cobradas, ventas, filtro):
        """La tabla de ventas con su filtro: las de la Zona (con su ruta completa) o las facturas cobradas de la tienda
        marcadas por quién las trajo: Juan, las vendedoras o la Zona."""
        rutas = self._res_rutas(ventas.caso_id)
        de_la_zona = {venta.move_id.id: venta for venta in ventas if venta.move_id}
        if filtro == 'zona':
            filas = [self._res_fila_de_venta(v, rutas.get(v.caso_id.id, []), True) for v in ventas[:LIMITE_DE_FILAS]]
            return {'filas': filas, 'total': len(ventas), 'hay_mas': len(ventas) > LIMITE_DE_FILAS,
                    'monto': dinero(sum(ventas.mapped('neto_final_centavos'))), 'filtro': filtro}
        filas, monto, total = [], 0, 0
        for move, dia in cobradas:
            etiquetas = [t for t, activa in (('juan', move.dcasa_origen == 'chatbot'),
                                             ('vendedoras', move.dcasa_origen == 'vendedora'),
                                             ('zona', move.id in de_la_zona or move.dcasa_origen == 'zona')) if activa]
            if filtro != 'todas' and filtro not in etiquetas:
                continue
            neto = round(abs(move.amount_untaxed_signed) * 100)
            devuelto = self.env['dcasa.za.atribucion']._devuelto_de(move, neto)
            total += 1
            monto += neto - devuelto
            if len(filas) >= LIMITE_DE_FILAS:
                continue
            zona = de_la_zona.get(move.id)
            fila = (self._res_fila_de_venta(zona, rutas.get(zona.caso_id.id, []), True) if zona else {
                'id': False, 'caso_id': False, 'factura': move.name or '',
                'cliente': {'id': move.commercial_partner_id.id, 'nombre': move.commercial_partner_id.display_name},
                'fecha': fields.Date.to_string(dia), 'neto': dinero(neto), 'devuelto': dinero(devuelto),
                'neto_final': dinero(neto - devuelto), 'ruta': [], 'vendedora': (
                    {'id': move.invoice_user_id.id, 'nombre': move.invoice_user_id.name}
                    if move.invoice_user_id else None)})
            fila.update({'atribuida_a': etiquetas, 'origen_nombre': dict(move._fields['dcasa_origen'].selection).get(
                move.dcasa_origen, ''), 'factura_origen': move.dcasa_origen})
            filas.append(fila)
        return {'filas': filas, 'total': total, 'hay_mas': total > len(filas), 'monto': dinero(monto), 'filtro': filtro}

    # ------------------------------------------------------------------
    # La persona de la Zona
    # ------------------------------------------------------------------

    @api.model
    def za_mis_resultados(self, dias=30):
        """Las cifras de la persona de la Zona y su comisión en tiempo real: solo las suyas (ver el contrato arriba)."""
        usuario = self._za_quien()
        if self._za_solo_agente(usuario):
            raise AccessError(self.env._('Los resultados son de la persona de la Zona y de Gerencia: un agente no los '
                                         've.'))
        if isinstance(dias, bool) or not isinstance(dias, int) or not 1 <= dias <= MAX_DIAS_PERSONA:
            raise UserError(self.env._('«dias» tiene que ser un número entero entre 1 y %s.', MAX_DIAS_PERSONA))
        hoy = self._res_hoy()
        desde, hasta = hoy - timedelta(days=dias - 1), hoy
        # Sus otras cuentas y sus agentes de IA cuentan como ella (persona_unica.py).
        principal = usuario.sudo()._za_principal()
        base = {
            'es_persona': es_persona(usuario) or es_persona(principal),
            'periodo': {'desde': fields.Date.to_string(desde), 'hasta': fields.Date.to_string(hasta), 'dias': dias},
            'generado_en': H.a_iso(fields.Datetime.now()), 'persona': self._res_usuario(principal)}
        persona = principal
        de_todas = not base['es_persona'] and es_gerencia(usuario)
        if de_todas:
            # Gerencia (o un administrador) que no trabaja la cola ve aquí mismo las cifras de TODA la Zona (pedido
            # del dueño, 2026-12-18: «soy administrador, debería poder ver todo»). Las mismas que su pantalla.
            persona = None
        elif not base['es_persona']:
            # Quien no es persona ni Gerencia: no tiene cifras propias. Se devuelve la misma forma, en cero.
            persona = self.env['res.users']
        base['de_todas'] = de_todas
        ventas = self._res_ventas(desde, hasta, persona)
        cohorte = self._res_cohorte(desde, hasta, persona)
        rutas = self._res_rutas(ventas.caso_id)
        comision = self._res_comision(desde, hasta, persona, gerencia=False)
        if de_todas:
            saldo = {k: comision[k] for k in ('devengado', 'pagado', 'pendiente')}
            todas = self.env['res.users'].sudo().browse([f['usuario']['id'] for f in comision['personas']])
            hoy_y_mes = {'hoy': self._res_devengado_de(todas, hoy, hoy),
                         'mes': self._res_devengado_de(todas, hoy.replace(day=1), hoy)}
        else:
            saldo = {k: v for k, v in (comision['personas'][0] if comision['personas'] else {
                'devengado': 0.0, 'pagado': 0.0, 'pendiente': 0.0}).items() if k != 'usuario'}
            hoy_y_mes = {'hoy': self._res_devengado(persona, hoy, hoy),
                         'mes': self._res_devengado(persona, hoy.replace(day=1), hoy)}
        return {
            **base,
            'estrellas': self._res_estrellas(ventas, cohorte),
            'embudo': self._res_embudo(cohorte),
            'cotizaciones_zona': self._res_cotizaciones_zona(desde, hasta, persona),
            'ventas': [self._res_fila_de_venta(v, rutas.get(v.caso_id.id, []), False)
                       for v in ventas[:LIMITE_DE_FILAS]],
            'comision': {**saldo, **hoy_y_mes, 'reglas': comision['reglas']},
            'esfuerzo': self._res_esfuerzo(desde, hasta, persona),
        }

    @api.model
    def _res_devengado_de(self, personas, desde, hasta):
        """Lo devengado entre varias personas (Gerencia que ve toda la Zona)."""
        if not personas:
            return 0.0
        inicio, fin = self._res_limites(desde, hasta)
        saldos = self.env['dcasa.za.comision.movimiento']._saldos_por_persona(personas, inicio, fin)
        return dinero(sum(fila['devengado'] for fila in saldos.values()))

    @api.model
    def _res_devengado(self, persona, desde, hasta):
        if not persona:
            return 0.0
        inicio, fin = self._res_limites(desde, hasta)
        persona = persona._za_principal()
        return dinero(self.env['dcasa.za.comision.movimiento']._saldos_por_persona(
            persona, inicio, fin)[persona.id]['devengado'])

    # ------------------------------------------------------------------
    # El libro de la comisión (solo Gerencia)
    # ------------------------------------------------------------------

    @api.model
    def _res_persona_del_libro(self, usuario_id):
        if isinstance(usuario_id, bool) or not isinstance(usuario_id, int) or usuario_id < 1:
            raise UserError(self.env._('«usuario_id» tiene que ser un número entero.'))
        persona = self.env['res.users'].sudo().with_context(active_test=False).browse(usuario_id).exists()
        # Una cuenta secundaria o un agente unido a una persona: se le paga (y se le ajusta) a la persona.
        persona = persona._za_principal()
        cuentas = persona._za_con_sus_cuentas()
        if not persona or not (cuentas & self.env['res.users']._za_personas()
                               or self.env['dcasa.za.comision.movimiento'].sudo().search_count(
                                   [('usuario_id', 'in', cuentas.ids)], limit=1)):
            raise UserError(self.env._('Esa persona no trabaja en la Zona de Ataque.'))
        return persona

    @api.model
    def _res_saldo_de(self, persona):
        saldo = self.env['dcasa.za.comision.movimiento']._saldos_por_persona(persona)[persona.id]
        return {'usuario': self._res_usuario(persona), 'devengado': dinero(saldo['devengado']),
                'pagado': dinero(saldo['pagado']), 'pendiente': dinero(saldo['pendiente'])}

    @api.model
    def za_registrar_pago(self, usuario_id, monto, nota):
        """Gerencia anota lo que ya le pagó a una persona de la Zona (resta lo que se le debe). No paga más de lo
        pendiente; el asiento no se edita ni se borra."""
        usuario = self._za_quien(solo_gerencia=True)
        persona = self._res_persona_del_libro(usuario_id)
        centavos = _monto(monto)
        if not isinstance(nota, str) or not nota.strip():
            raise UserError(self.env._('Escribe una nota del pago (por ejemplo, cómo o cuándo se pagó).'))
        Libro = self.env['dcasa.za.comision.movimiento']
        self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))',
                            [f'dcasa_za_comision:{persona.id}'])
        # Lo que se le debe es la suma de TODAS sus cuentas: el pago, a la principal, la cubre una sola vez.
        if centavos > Libro._saldos_por_persona(persona)[persona.id]['pendiente']:
            raise UserError(self.env._('Eso es más de lo que se le debe a %s.', persona.name))
        Libro._asentar(persona, 'pago', -centavos, usuario.login, motivo=nota.strip()[:200])
        return self._res_saldo_de(persona)

    @api.model
    def za_ajustar_comision(self, usuario_id, monto, motivo):
        """Gerencia corrige a mano lo que se le debe a una persona (suma o resta, con motivo). Es otro asiento: lo
        anterior no se toca."""
        usuario = self._za_quien(solo_gerencia=True)
        persona = self._res_persona_del_libro(usuario_id)
        centavos = _monto(monto, con_signo=True)
        if not isinstance(motivo, str) or not motivo.strip():
            raise UserError(self.env._('Escribe el motivo del ajuste.'))
        self.env['dcasa.za.comision.movimiento']._asentar(persona, 'ajuste', centavos, usuario.login,
                                                         motivo=motivo.strip()[:200])
        return self._res_saldo_de(persona)

