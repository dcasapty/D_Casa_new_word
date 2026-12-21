"""«Cotizaciones de la Zona» en los resultados (pedido de la dueña, 2026-12-18: «la persona que envía una cotización
por zona de ataque se tiene que acumular en la zona de ataque en las cotizaciones en el dashboard de la zona de
ataque»).

* **Qué cotización es de la Zona:** la que armó la Zona con ``cotizar`` (``dcasa_za_armada``: la marca que pone el
  sistema al crearla y de la que sale el origen «Zona de Ataque»). Es más segura que el texto de «Documento de origen»
  (se puede editar) y que ``dcasa_origen`` (si la arma Juan en modo Zona su origen dice «Chatbot», pero la armó la
  Zona). Un pedido de la tienda que la Zona solo mandó o cerró NO cuenta aquí: sigue siendo de quien lo armó.
* **En qué periodo:** las armadas en el periodo (el día de Panamá en que se creó), igual que las cotizaciones de la
  tienda en «antes y con la Zona». Que se pague después no la mueve de periodo.
* **De quién es:** de la persona de la Zona que la armó (``create_uid``, que es quien actuó: cotizar corre con su
  usuario). Si la armó un agente de IA, Juan o Gerencia, es de la persona del caso, que es la vendedora del pedido
  (``user_id``; la firma «Hillary» es solo el nombre con que se saluda, no toca el pedido). Es la misma regla con que
  la venta atribuida se le anota a la persona del caso.
* **Pagada:** la misma de «antes y con la Zona» (``DOMINIO_COTIZACION_PAGADA``: factura publicada y pagada). Las demás
  se reparten en **abiertas** (borrador o enviada, sin vencer), **vencidas o canceladas** y **confirmadas que aún no
  se pagan completas** (con un abono, por ejemplo). Las cuatro suman el total.

Todo en centavos enteros y sin ITBMS (como el resto de los resultados), con consultas agrupadas: nada de recorrer
pedido por pedido."""
from odoo import api, models

from .resultados import DOMINIO_COTIZACION_PAGADA, dinero, pct

ESTADOS_ABIERTOS = ('draft', 'sent')
CUBETAS = ('cotizaciones', 'pagadas', 'abiertas', 'vencidas', 'confirmadas_sin_pagar')
TEXTO = ('Las cotizaciones que armó la Zona en el periodo (sin ITBMS) y en qué quedaron: pagadas (con su factura '
         'pagada), abiertas, vencidas o canceladas, y confirmadas que todavía no se pagan completas. Cada una cuenta '
         'para la persona de la Zona que la armó (sus otras cuentas y sus agentes de IA unidos a ella cuentan como '
         'ella); si la armó otro agente, para la persona del caso.')


class ZaCasoResultadosCotizaciones(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def _res_cotizaciones_zona(self, desde, hasta, persona=None):
        """El bloque «Cotizaciones de la Zona». Sin ``persona``: de todas, con el desglose por persona (Gerencia). Con
        ``persona`` (un ``res.users``, puede venir vacío): solo las suyas y sin desglose."""
        if persona is not None and not persona:
            return self._res_cotizaciones_bloque({}, con_personas=False)
        inicio, fin = self._res_limites(desde, hasta)
        Orden = self.env['sale.order'].sudo()
        base = [('dcasa_za_armada', '=', True), ('create_date', '>=', inicio), ('create_date', '<', fin)]
        if persona is not None:   # con todas sus cuentas y sus agentes (persona_unica.py)
            persona = persona._za_principal()
            cuentas = persona._za_con_sus_cuentas().ids
            base += ['|', ('create_uid', 'in', cuentas), ('user_id', 'in', cuentas)]
        pagadas = Orden.search(base + DOMINIO_COTIZACION_PAGADA).ids
        no_pagada = [('id', 'not in', pagadas)]
        hoy = self._res_hoy()
        vencida = ['|', ('state', '=', 'cancel'), '&', ('state', 'in', ESTADOS_ABIERTOS), ('validity_date', '<', hoy)]
        abierta = [('state', 'in', ESTADOS_ABIERTOS), '|', ('validity_date', '=', False), ('validity_date', '>=', hoy)]
        dominios = {
            'cotizaciones': base,
            'pagadas': base + [('id', 'in', pagadas)],
            'abiertas': base + no_pagada + abierta,
            'vencidas': base + no_pagada + vencida,
        }
        zona = self.env['res.users']._za_personas_de_siempre()
        filas = {}
        for cubeta, dominio in dominios.items():
            if cubeta == 'pagadas' and not pagadas:
                continue
            for creo, vendedora, cuantas, monto in Orden._read_group(
                    dominio, ['create_uid', 'user_id'], ['__count', 'amount_untaxed:sum']):
                armo = creo._za_principal()   # sus otras cuentas y sus agentes cuentan como ella
                quien = armo if armo in zona else vendedora._za_principal()
                fila = filas.setdefault(quien.id or 0, {'usuario': quien, **{c: [0, 0] for c in CUBETAS}})
                fila[cubeta][0] += cuantas
                fila[cubeta][1] += round((monto or 0) * 100)
        if persona is not None:
            filas = {k: v for k, v in filas.items() if k == persona.id}
        for fila in filas.values():
            # Lo que queda: confirmadas (pedido de venta) que todavía no se pagan completas.
            fila['confirmadas_sin_pagar'] = [fila['cotizaciones'][i] - fila['pagadas'][i] - fila['abiertas'][i]
                                             - fila['vencidas'][i] for i in (0, 1)]
        return self._res_cotizaciones_bloque(filas, con_personas=persona is None)

    @api.model
    def _res_cotizaciones_cifras(self, cuentas):
        """``{cubeta: [cuantas, centavos]}`` → lo que pinta la pantalla (dólares con dos decimales)."""
        cifras = {c: {'cuantas': cuentas[c][0], 'monto': dinero(cuentas[c][1])} for c in CUBETAS}
        cifras['pagadas'].update({
            'pct': pct(cuentas['pagadas'][0], cuentas['cotizaciones'][0]),
            'pct_monto': pct(cuentas['pagadas'][1], cuentas['cotizaciones'][1])})
        return cifras

    @api.model
    def _res_cotizaciones_bloque(self, filas, con_personas):
        total = {c: [sum(f[c][i] for f in filas.values()) for i in (0, 1)] for c in CUBETAS}
        bloque = {**self._res_cotizaciones_cifras(total), 'texto': TEXTO}
        if con_personas:
            ordenadas = sorted(filas.values(), key=lambda f: (-f['cotizaciones'][1], f['usuario'].name or ''))
            bloque['por_persona'] = [{
                'usuario': {'id': f['usuario'].id, 'nombre': f['usuario'].name} if f['usuario'] else None,
                **self._res_cotizaciones_cifras(f)} for f in ordenadas]
        return bloque


class ResUsersResultadosCotizaciones(models.Model):
    _inherit = 'res.users'

    @api.private
    @api.model
    def _za_personas_de_siempre(self):
        """Las personas de la Zona, también las que ya se fueron (archivadas): sus cotizaciones siguen siendo suyas."""
        return self.with_context(active_test=False)._za_personas()
