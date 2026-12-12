"""«Revisar y unir»: el asistente de Gerencia para los posibles repetidos (2026-12-12, docs/CONTACTOS_LIMPIEZA.md).

Se abre desde una fila de **Posibles duplicados**. Enseña, ANTES de tocar nada, qué fichas son, qué tiene cada una
(facturas, pedidos, oportunidades, conversaciones, puntos, código de socio) y qué pasaría con cada una. Después
Gerencia decide, y solo con su clic:

* **Unir** con el fusionador de contactos de Odoo (``base.partner.merge.automatic.wizard``), con todas sus reglas:
  hasta 3 fichas, nunca dos con código de socio o de vendedor, correos distintos solo el administrador. Los datos de
  Socios los trae ``excepciones.py`` y en la ficha que queda sale una nota. Es lo único que borra algo: la ficha que
  se une, después de pasar todo a la que queda (así es el fusionador de Odoo).
* **Archivar la sobrante** (sin unir): solo una ficha vacía, sin historia ni programa; se archiva con su motivo, no
  se borra.
* **No son la misma persona:** el grupo no vuelve a salir mientras sus fichas no cambien.

Nada de esto pasa solo ni por lotes: es de una persona a la vez, y cada decisión queda en el historial de limpieza
(``limpieza.py``).
"""
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html_escape

from .excepciones import CODIGOS_DE_PROGRAMA
from .limpieza import TIPOS
from .res_partner import SIN_DUPLICADOS

GRUPO_GERENCIA = 'sales_team.group_sale_manager'
MAXIMO_FICHAS = 3  # el tope de seguridad del fusionador de Odoo


def exigir_gerencia(env):
    if not env.su and not env.user.has_group(GRUPO_GERENCIA) and not env.user.has_group('base.group_system'):
        raise AccessError(env._('Solo Gerencia revisa y une los contactos repetidos.'))


def historia_de(env, fichas):
    """``{ficha_id: {...}}`` con lo que tiene cada ficha, en una lectura por tabla (no una por ficha).

    Lo que pasaría a la ficha que queda al unirlas: facturas y notas de cliente, pedidos y cotizaciones, oportunidades,
    conversaciones (si Juan está instalado) y los puntos de Socios."""
    datos = {i: {'facturas': 0, 'pedidos': 0, 'oportunidades': 0, 'conversaciones': 0, 'puntos': 0} for i in fichas.ids}
    lecturas = (
        ('facturas', 'account.move', 'commercial_partner_id',
         [('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '!=', 'cancel')]),
        ('pedidos', 'sale.order', 'partner_id', []),
        ('oportunidades', 'crm.lead', 'partner_id', []),
        ('conversaciones', 'dcasa.conversacion', 'partner_id', []),
    )
    for clave, modelo, campo, extra in lecturas:
        if modelo not in env:
            continue
        grupos = env[modelo].sudo().with_context(active_test=False)._read_group(
            [(campo, 'in', fichas.ids)] + extra, [campo], ['__count'])
        for ficha, cantidad in grupos:
            datos[ficha.id][clave] = cantidad
    if 'dcasa.movimiento' in env and fichas.ids:
        for ficha_id, puntos in env['dcasa.movimiento'].sudo()._saldos(fichas).items():
            if ficha_id in datos:
                datos[ficha_id]['puntos'] = puntos
    return datos


class DcasaContactoRevision(models.TransientModel):
    _name = 'dcasa.contacto.revision'
    _description = 'Revisar y unir fichas repetidas'

    tipo = fields.Selection(TIPOS, 'Por qué salió', readonly=True)
    valor = fields.Char('Dato repetido', readonly=True)
    ids_fichas = fields.Char('Fichas del grupo', readonly=True,
                             help='Todas las fichas del grupo cuando se abrió, separadas por coma.')
    partner_ids = fields.Many2many(
        'res.partner', string='Fichas a revisar', context={'active_test': False},
        domain="[('parent_id', '=', False), ('user_ids', '=', False)]")
    dst_partner_id = fields.Many2one(
        'res.partner', 'La ficha que queda', context={'active_test': False}, domain="[('id', 'in', partner_ids)]",
        help='Se queda con todo lo de las otras. Por defecto, la que ya está en un programa (socio o vendedor) y, si '
             'ninguna lo está, la activa más vieja.')
    motivo = fields.Char('Motivo', help='Obligatorio para archivar una ficha o para decir que no son la misma persona.')
    resumen_html = fields.Html('Lo que se va a unir', compute='_compute_resumen', sanitize=False)
    hay_problema = fields.Boolean(compute='_compute_resumen')

    # ------------------------------------------------------------------
    # Abrir
    # ------------------------------------------------------------------

    @api.model
    def _abrir(self, tipo, valor, fichas, ids_fichas=None):
        """La ventana del asistente con las fichas de una fila. Con más de 3, prepara las 3 que mejor encajan y el aviso
        lo dice: se repite para el resto."""
        exigir_gerencia(self.env)
        Fusionador = self.env['base.partner.merge.automatic.wizard']
        ordenadas = Fusionador._get_ordered_partner(fichas.ids)  # la que queda por defecto, al final
        elegidas = ordenadas[-MAXIMO_FICHAS:]
        revision = self.create({
            'tipo': tipo, 'valor': valor,
            'ids_fichas': ids_fichas or ','.join(str(i) for i in sorted(fichas.ids)),
            'partner_ids': [Command.set(elegidas.ids)], 'dst_partner_id': ordenadas[-1].id,
        })
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Revisar y unir'), 'res_model': self._name,
            'res_id': revision.id, 'view_mode': 'form', 'target': 'new',
        }

    # ------------------------------------------------------------------
    # Lo que se enseña
    # ------------------------------------------------------------------

    def _problemas(self):
        """Lo que impide unir (o que Gerencia tiene que saber), en palabras sencillas. Lista vacía = se puede."""
        self.ensure_one()
        fichas, destino = self.partner_ids, self.dst_partner_id
        problemas = []
        if len(fichas) < 2:
            problemas.append(self.env._('Elige al menos dos fichas.'))
        if len(fichas) > MAXIMO_FICHAS:
            problemas.append(self.env._('Odoo une hasta %s fichas a la vez: quita las que sobren y repite después.',
                                        MAXIMO_FICHAS))
        if fichas and destino not in fichas:
            problemas.append(self.env._('La ficha que queda tiene que ser una de las que se revisan.'))
        sudo = fichas.sudo()
        for campo, quienes in CODIGOS_DE_PROGRAMA:
            if len(sudo.filtered(campo)) > 1:
                problemas.append(self.env._(
                    'Hay más de una ficha con código de %s: dos personas del programa no se unen aquí, se perdería uno '
                    'de los dos códigos. Revísalo con el dueño.', quienes))
        if len({ficha.email for ficha in fichas}) > 1 and not self.env.is_admin():
            problemas.append(self.env._(
                'Los correos no son iguales (o a una le falta): por regla de Odoo, solo el administrador del sistema '
                'puede unir fichas así. Puedes archivar la sobrante si está vacía, o pedírselo al administrador.'))
        return problemas

    def _fila_html(self, ficha, datos, queda):
        """Una fila de la tabla de «Lo que se va a unir» (todo lo que viene de la base va escapado)."""
        celular = ficha.dcasa_celular or ficha.phone or ''
        socio = ficha.dcasa_socio_codigo or ''
        if ficha.dcasa_vendedor_codigo:
            socio = (socio + ' · ' if socio else '') + self.env._('vendedor %s', ficha.dcasa_vendedor_codigo)
        if queda:
            pasa = self.env._('Se queda con todo lo de las otras.')
        else:
            pasa = self.env._(
                'Se une a la que queda: pasan sus %(facturas)s facturas, %(pedidos)s pedidos, %(opo)s oportunidades, '
                '%(conv)s conversaciones y %(puntos)s puntos. Después Odoo quita esta ficha.',
                facturas=datos.get('facturas', 0), pedidos=datos.get('pedidos', 0),
                opo=datos.get('oportunidades', 0), conv=datos.get('conversaciones', 0), puntos=datos.get('puntos', 0))
        alta = fields.Date.to_string(ficha.create_date) if ficha.create_date else ''
        archivada = '' if ficha.active else ' (archivada)'
        clase = ' class="table-success"' if queda else ''
        numeros = ''.join(f'<td class="text-end">{datos.get(clave, 0)}</td>'
                          for clave in ('facturas', 'pedidos', 'oportunidades', 'conversaciones'))
        return (
            f'<tr{clase}><td><b>{html_escape(ficha.display_name)}</b><br/><span class="text-muted">ficha {ficha.id}'
            f'{archivada} · alta {alta}</span></td><td>{html_escape(celular)}</td><td>{html_escape(ficha.email or "")}'
            f'</td><td>{html_escape(socio or "—")}</td>{numeros}<td>{html_escape(pasa)}</td></tr>')

    @api.depends('partner_ids', 'dst_partner_id')
    def _compute_resumen(self):
        for revision in self:
            fichas = revision.partner_ids.sudo().with_context(active_test=False)
            problemas = revision._problemas()
            revision.hay_problema = bool(problemas)
            historia = historia_de(self.env, fichas)
            filas = ''.join(revision._fila_html(ficha, historia.get(ficha.id, {}), ficha == revision.dst_partner_id)
                            for ficha in fichas)
            avisos = ''.join(f'<li>{html_escape(problema)}</li>' for problema in problemas)
            total = len([i for i in (revision.ids_fichas or '').split(',') if i])
            nota = ''
            if total > len(fichas) > 0:
                nota = '<p class="text-muted">{}</p>'.format(html_escape(self.env._(
                    'Este dato lo comparten %(total)s fichas; aquí se preparan %(aqui)s. Repite con el resto después.',
                    total=total, aqui=len(fichas))))
            alerta = (f'<div class="alert alert-warning" role="alert"><ul class="mb-0">{avisos}</ul></div>'
                      if avisos else '')
            encabezado = ''.join(f'<th>{titulo}</th>' for titulo in (
                'Ficha', 'Celular', 'Correo', 'Socio', 'Facturas', 'Pedidos', 'Oportunidades', 'Conversaciones',
                'Qué pasa'))
            revision.resumen_html = (
                f'{alerta}{nota}<table class="table table-sm table-bordered"><thead><tr>{encabezado}</tr></thead>'
                f'<tbody>{filas}</tbody></table>')

    # ------------------------------------------------------------------
    # Lo que se decide (cada botón es de una persona, con su clic)
    # ------------------------------------------------------------------

    def _anotar(self, decision, destino, motivo=None, detalle=None):
        return self.env['dcasa.contacto.limpieza'].sudo().create({
            'decision': decision, 'tipo': self.tipo, 'valor': self.valor, 'ids_fichas': self.ids_fichas,
            'ficha_id': destino.id if destino else False, 'motivo': motivo or False, 'detalle': detalle or False})

    def _describir(self, fichas, destino):
        """Una línea por ficha, para el historial: quién era y qué tenía (sin celulares ni correos)."""
        historia = historia_de(self.env, fichas)
        lineas = []
        for ficha in fichas.sudo():
            datos = historia[ficha.id]
            queda = ', la que queda' if ficha == destino else ''
            socio = f', socio {ficha.dcasa_socio_codigo}' if ficha.dcasa_socio_codigo else ''
            lineas.append(
                f'{ficha.display_name} (ficha {ficha.id}{queda}): {datos["facturas"]} facturas, {datos["pedidos"]} '
                f'pedidos, {datos["oportunidades"]} oportunidades, {datos["conversaciones"]} conversaciones, '
                f'{datos["puntos"]} puntos{socio}')
        return '\n'.join(lineas)

    def _listo(self, mensaje):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'message': mensaje, 'sticky': False,
                       'next': {'type': 'ir.actions.act_window_close'}},
        }

    def _motivo_obligatorio(self):
        motivo = (self.motivo or '').strip()
        if not motivo:
            raise UserError(self.env._('Escribe el motivo: queda en el historial de limpieza.'))
        return motivo

    def action_unir(self):
        """Une las fichas con el fusionador de Odoo (el mismo de siempre, con todas sus reglas)."""
        self.ensure_one()
        exigir_gerencia(self.env)
        problemas = self._problemas()
        if problemas:
            raise UserError('\n'.join(problemas))
        fichas, destino = self.partner_ids, self.dst_partner_id
        detalle = self._describir(fichas, destino)
        fusionador = self.env['base.partner.merge.automatic.wizard'].with_context(active_test=False).create({
            'partner_ids': [Command.set(fichas.ids)], 'dst_partner_id': destino.id})
        fusionador.action_merge()
        self._anotar('fusionada', destino, motivo=(self.motivo or '').strip(), detalle=detalle)
        return self._listo(self.env._('Listo: las fichas quedaron unidas en «%s».', destino.display_name))

    def action_archivar(self):
        """Archiva las fichas que NO son la que queda, sin unirlas: solo si están vacías (sin historia ni programa)."""
        self.ensure_one()
        exigir_gerencia(self.env)
        motivo = self._motivo_obligatorio()
        fichas, destino = self.partner_ids, self.dst_partner_id
        if len(fichas) < 2 or destino not in fichas:
            raise UserError(self.env._('Elige al menos dos fichas y cuál queda.'))
        sobrantes = fichas - destino
        historia = historia_de(self.env, sobrantes)
        for ficha in sobrantes.sudo():
            datos = historia[ficha.id]
            con_historia = [clave for clave in ('facturas', 'pedidos', 'oportunidades', 'conversaciones')
                            if datos[clave]]
            if con_historia or datos['puntos'] or ficha.dcasa_socio_codigo or ficha.dcasa_vendedor_codigo:
                raise UserError(self.env._(
                    '«%s» tiene historia o está en un programa (facturas, pedidos, conversaciones, puntos o código): '
                    'no se archiva, se une a la que queda para no perder nada.', ficha.display_name))
        detalle = self._describir(fichas, destino)
        quien = self.env.user.name
        for ficha in sobrantes.sudo().with_context(**{SIN_DUPLICADOS: True}):
            ficha.message_post(
                body=self.env._('Archivada como repetida de «%(ficha)s» por %(quien)s. Motivo: %(motivo)s',
                                ficha=destino.display_name, quien=quien, motivo=motivo),
                subtype_xmlid='mail.mt_note')
            ficha.write({'active': False})
        destino.sudo().message_post(
            body=self.env._('%(quien)s archivó como repetidas: %(fichas)s. Motivo: %(motivo)s', quien=quien,
                            fichas=', '.join(sobrantes.mapped('display_name')), motivo=motivo),
            subtype_xmlid='mail.mt_note')
        self._anotar('archivada', destino, motivo=motivo, detalle=detalle)
        return self._listo(self.env._('Listo: se archivó lo que sobraba; «%s» sigue activa.', destino.display_name))

    def action_no_son_iguales(self):
        """Gerencia revisó el grupo y no es la misma persona: no vuelve a salir mientras sus fichas no cambien."""
        self.ensure_one()
        exigir_gerencia(self.env)
        motivo = self._motivo_obligatorio()
        self._anotar('no_es_repetido', False, motivo=motivo, detalle=self._describir(self.partner_ids, False))
        return self._listo(self.env._('Anotado: no son la misma persona. No vuelve a salir en la lista.'))
