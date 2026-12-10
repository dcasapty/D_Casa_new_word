"""Brian, el MCP y Telegram con los envíos por pagar al chofer (la dueña, 2026-12-10; ver ``por_pagar.py``).

* ``envios_por_pagar`` (lectura): lo que se le debe al chofer, venta por venta.
* ``pagar_envio_al_chofer`` (sensible): la factura del proveedor y su pago. Es la misma acción que el botón de la
  pantalla y que «Permitir» en el aviso de Telegram que llega al despachar. Sin decir el chofer, el de siempre.
* ``ver_ajustes_de_envios_por_pagar`` (lectura) y ``cambiar_ajustes_de_envios_por_pagar`` (sensible): los tres ajustes
  de la empresa.

Solo para Gerencia y contabilidad (``account.group_account_user``). Corren como la persona: la contabilidad sin
``sudo``; la venta y la entrega se buscan con ``sudo`` solo para saber de cuál se habla (se dicen sus números). Un
agente de IA nunca paga ni cambia los ajustes (``brian.agentes.motivo_bloqueo``), aunque alguien se las abra.
"""
import re

from odoo import api, models
from odoo.addons.dcasa_brian.models.herramientas_comun import fecha, moneda
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.exceptions import AccessError, UserError

from .por_pagar import ESTADOS, GRUPO_PAGA, SIN_PERMISO, TIPOS_DIARIO, TIPOS_PASIVO, puede_pagar

QUIEN_PAGA = (GRUPO_PAGA,)
MAX_FILAS = 50
PARAM_ENTREGA = {'type': 'string', 'description': 'La entrega (WH/OUT/00012), la venta (S00026) o el número de '
                                                  'registro de la venta (#26).'}
# Pagarle al chofer y cambiar la cuenta de los envíos: nunca un agente de IA.
BLOQUEADAS_A_AGENTES = frozenset({'pagar_envio_al_chofer', 'cambiar_ajustes_de_envios_por_pagar'})
MENSAJE_AGENTES = ('Un agente de IA nunca le paga el envío al chofer ni cambia la cuenta de los envíos por pagar: lo '
                   'hace una persona de contabilidad o Gerencia. Pásale el caso a una persona.')


class BrianHerramientasEnviosPorPagar(models.AbstractModel):
    _inherit = 'brian.herramientas'

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @api.model
    def _b_venta_del_envio(self, texto):
        """La venta de la que se habla, en las empresas de la persona: por el número de registro de la venta (``#26``,
        así la mandan la pantalla y el aviso de Telegram: dos empresas pueden tener una entrega con el mismo nombre),
        por la entrega o por la venta."""
        texto = str(texto or '').strip()
        if not texto:
            raise BrianError('Dime la entrega (WH/OUT/00012) o la venta (S00026).')
        empresas = self.env.companies.ids
        Ventas = self.env['sale.order'].sudo()
        exacto = re.fullmatch(r'#\s*(\d+)', texto)
        if exacto:
            orden = Ventas.search([('id', '=', int(exacto.group(1))), ('company_id', 'in', empresas)])
        else:
            entrega = self.env['stock.picking'].sudo().search([
                ('name', '=ilike', texto), ('picking_type_code', '=', 'outgoing'), ('company_id', 'in', empresas)],
                limit=2)
            orden = entrega.sale_id if len(entrega) == 1 else Ventas.search(
                [('name', '=ilike', texto), ('company_id', 'in', empresas)], limit=2)
        if len(orden) != 1:
            raise BrianError(f'No encontré la entrega ni la venta «{texto}». Dime el número exacto (WH/OUT/00012 o '
                             'S00026).')
        return orden

    @api.model
    def _b_envio_por_pagar(self, texto, crear=False):
        """El envío por pagar de la entrega o la venta que se dijo. Sin crear: solo revisa que haya algo que pagar
        (lanza ``BrianError`` con el porqué) y devuelve el registro si ya existe. ``crear``: si falta, lo prepara (sin
        aviso). Que falten el chofer o el diario se revisa al pagar, no aquí."""
        orden = self._b_venta_del_envio(texto)
        PorPagar = self.env['dcasa.envio.por.pagar']
        registro = PorPagar.sudo().search([('orden_id', '=', orden.id)], limit=1)
        if registro:
            return registro
        salidas = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')
        if not salidas:
            raise BrianError(f'{orden.name} todavía no sale de bodega: el envío se le paga al chofer cuando Bodega '
                             'valida la entrega.')
        if PorPagar._monto_de_la_venta(orden) <= 0:
            raise BrianError(f'La factura de {orden.name} no llevó envío a la cuenta de los envíos por pagar: no hay '
                             'nada que pagarle al chofer por aquí. Si se facturó antes de poner la cuenta, su envío '
                             'quedó como venta: eso lo decide la contadora.')
        if not crear:
            return PorPagar.sudo()
        return PorPagar._preparar_de_la_entrega(salidas.sorted('date_done')[-1:], avisar=False)

    @api.model
    def _b_chofer(self, texto):
        """El chofer que se dijo: por su número de registro (``#15``, así lo manda la pantalla, que ya lo escogió) o
        como cualquier contacto (nombre, celular, RUC). Se busca como la persona."""
        texto = str(texto or '').strip()
        exacto = re.fullmatch(r'#\s*(\d+)', texto)
        if exacto:
            chofer = self.env['res.partner'].search([('id', '=', int(exacto.group(1)))])
            if not chofer:
                raise BrianError(f'No encontré el chofer {texto}.')
            return chofer
        return self._b_contacto(texto, 'chofer')

    @api.model
    def _b_chofer_del_pago(self, registro, chofer=None):
        """A quién se le paga: el chofer que se dijo o, si no, el de siempre de los ajustes."""
        if chofer:
            return self._b_chofer(chofer)
        empresa = (registro.company_id if registro else self.env.company).sudo()
        return empresa.dcasa_envio_chofer_id.sudo(False)

    @api.model
    def _b_ajustes_envios_pedidos(self, cuenta=None, chofer=None, diario=None, vaciar=False):
        """``(cuenta, chofer, diario)`` como quedarían: lo que no se dice se queda como está."""
        empresa = self.env.company.sudo()
        if vaciar:
            if cuenta or chofer or diario:
                raise BrianError('O vacías los ajustes o los cambias, las dos cosas a la vez no.')
            return (self.env['account.account'], self.env['res.partner'], self.env['account.journal'])
        if not (cuenta or chofer or diario):
            raise BrianError('Dime qué cambiar: la cuenta, el chofer de siempre o el diario (o vaciar=true).')
        nueva_cuenta = empresa.dcasa_envio_cuenta_pasivo_id.sudo(False)
        if cuenta:
            nueva_cuenta = self._b_resolver('account.account', cuenta, 'cuenta', exactos=('code',))
            if nueva_cuenta.account_type not in TIPOS_PASIVO:
                raise BrianError(f'{nueva_cuenta.display_name} no es una cuenta de pasivo (corriente o no corriente): '
                                 'los envíos por pagar van a una de pasivo.')
            problema = self.env.company._dcasa_envio_cuenta_no_sirve(nueva_cuenta)
            if problema:
                raise BrianError(problema)
        nuevo_chofer = empresa.dcasa_envio_chofer_id.sudo(False)
        if chofer:
            nuevo_chofer = self._b_contacto(chofer, 'chofer')
        nuevo_diario = empresa.dcasa_envio_diario_id.sudo(False)
        if diario:
            nuevo_diario = self._b_resolver('account.journal', diario, 'diario', exactos=('code', 'name'), dominio=[
                ('type', 'in', TIPOS_DIARIO), ('company_id', 'in', self.env.companies.ids)])
        return nueva_cuenta, nuevo_chofer, nuevo_diario

    @api.model
    def _b_ajustes_envios(self):
        empresa = self.env.company.sudo()
        faltan = empresa._dcasa_envio_faltan_para_pagar()
        return {
            'cuenta': empresa.dcasa_envio_cuenta_pasivo_id.display_name or 'vacía (PENDIENTE: la escoge la contadora)',
            'chofer_de_siempre': empresa.dcasa_envio_chofer_id.display_name or 'vacío',
            'diario': empresa.dcasa_envio_diario_id.display_name or 'vacío',
            'envio_en_la_factura': ('va a la cuenta de los envíos por pagar (no es venta)'
                                    if empresa.dcasa_envio_cuenta_pasivo_id else
                                    'se factura como venta (falta la cuenta)'),
            'pago_al_despachar': (
                'sin la cuenta no queda nada nuevo por pagar (lo ya facturado con una cuenta sí se paga)'
                if not empresa.dcasa_envio_cuenta_pasivo_id else
                'se prepara al validar la entrega (o al publicar la factura, si la entrega ya salió) y se avisa por '
                'Telegram' if not faltan else
                'se prepara igual, pero para pagarlo falta: ' + ', '.join(faltan)),
        }

    # ------------------------------------------------------------------
    # Herramientas
    # ------------------------------------------------------------------

    @herramienta(
        nombre='envios_por_pagar',
        descripcion='Lo que se le debe al chofer: cada venta ya despachada cuyo envío falta pagarle, con su entrega, '
                    'cliente y monto. Con todos=true, también los ya pagados.',
        parametros={'todos': {'type': 'boolean', 'description': 'También los ya pagados (los últimos 50).'}},
        nivel='lectura', categoria='contabilidad', grupos=QUIEN_PAGA,
        ejemplos=['¿cuánto le debemos al chofer? → envios_por_pagar()'],
    )
    def _h_envios_por_pagar(self, todos=False):
        PorPagar = self.env['dcasa.envio.por.pagar']   # como la persona: el ACL la deja leer (contabilidad)
        por_pagar = PorPagar.search([('estado', '=', 'por_pagar')])
        registros = PorPagar.search([] if todos else [('estado', '=', 'por_pagar')], limit=MAX_FILAS)
        estados = dict(ESTADOS)
        filas = []
        for registro in registros.sudo():   # ya leídos con su permiso; sudo solo para los números de venta y entrega
            fila = {'venta': registro.orden_id.name, 'entrega': registro.entrega_id.name or '',
                    'cliente': registro.cliente_id.display_name or '', 'monto': moneda(registro.monto),
                    'estado': estados[registro.estado]}
            if registro.estado == 'pagado':
                fila.update(chofer=registro.chofer_id.display_name or '', factura=registro.factura_id.name or '',
                            pagado_por=registro.pagado_por.name or '', pagado_el=fecha(registro.pagado_el))
            filas.append(fila)
        return {'por_pagar': len(por_pagar), 'total_por_pagar': moneda(sum(por_pagar.mapped('monto'))),
                'envios': filas, 'ajustes': self._b_ajustes_envios()}

    @herramienta(
        nombre='pagar_envio_al_chofer',
        descripcion='Le paga al chofer el envío de una venta ya despachada: factura del proveedor contra la cuenta de '
                    'envíos por pagar y su pago con el diario de los ajustes. Sin chofer, el de siempre. Una sola vez '
                    'por venta.',
        parametros={'entrega': PARAM_ENTREGA,
                    'chofer': {'type': 'string', 'description': 'Quién lo llevó (nombre o celular); vacío: el de '
                                                                'siempre.'}},
        requeridos=['entrega'],
        nivel='sensible', categoria='contabilidad', grupos=QUIEN_PAGA,
        ejemplos=['págale al chofer el envío de S00026 → pagar_envio_al_chofer(entrega=S00026)'],
    )
    def _h_pagar_envio_al_chofer(self, entrega, chofer=None):
        if not puede_pagar(self.env.user):
            raise BrianError(SIN_PERMISO)
        registro = self._b_envio_por_pagar(entrega, crear=True)
        if not registro:
            raise BrianError(f'No pude preparar el envío por pagar de «{entrega}»: revisa la venta y los ajustes.')
        quien = self._b_chofer(chofer) if chofer else self.env['res.partner']
        try:
            resultado = self.env['dcasa.envio.por.pagar'].browse(registro.id)._pagar(quien)
        except (UserError, AccessError) as error:
            raise BrianError(error.args[0] if error.args else str(error)) from error
        return {'mensaje': resultado['mensaje'], 'venta': registro.orden_id.name, 'repetido': resultado['repetido'],
                'chofer': resultado.get('chofer') or registro.chofer_id.display_name,
                'factura': resultado.get('factura') or registro.factura_id.name, 'monto': moneda(registro.monto)}

    @herramienta(
        nombre='ver_ajustes_de_envios_por_pagar',
        descripcion='Los ajustes de los envíos por pagar al chofer: la cuenta de pasivo, el chofer de siempre y el '
                    'diario con que se le paga. Con la cuenta vacía, el envío se factura como venta.',
        nivel='lectura', categoria='contabilidad', grupos=QUIEN_PAGA,
        ejemplos=['¿a qué cuenta va el envío? → ver_ajustes_de_envios_por_pagar()'],
    )
    def _h_ver_ajustes_de_envios_por_pagar(self):
        return self._b_ajustes_envios()

    @herramienta(
        nombre='cambiar_ajustes_de_envios_por_pagar',
        descripcion='Cambia los ajustes de los envíos por pagar al chofer: la cuenta de pasivo (código), el chofer de '
                    'siempre y el diario de pago. Con vaciar=true los deja vacíos.',
        parametros={
            'cuenta': {'type': 'string', 'description': 'Código o nombre de la cuenta de pasivo.'},
            'chofer': {'type': 'string', 'description': 'Nombre o celular del chofer de siempre.'},
            'diario': {'type': 'string', 'description': 'Banco o efectivo con que se le paga.'},
            'vaciar': {'type': 'boolean', 'description': 'Deja los tres vacíos (el envío vuelve a ser venta).'},
        },
        nivel='sensible', categoria='contabilidad', grupos=QUIEN_PAGA,
        ejemplos=['la cuenta de los envíos por pagar es la 2190 → cambiar_ajustes_de_envios_por_pagar(cuenta=2190)'],
    )
    def _h_cambiar_ajustes_de_envios_por_pagar(self, cuenta=None, chofer=None, diario=None, vaciar=False):
        if not puede_pagar(self.env.user):
            raise BrianError(SIN_PERMISO)
        nuevos = self._b_ajustes_envios_pedidos(cuenta, chofer, diario, vaciar)
        texto = self.env.company._dcasa_envio_por_pagar_poner(*nuevos)
        return {'mensaje': f'Ajustes de envíos por pagar guardados: {texto}.', **self._b_ajustes_envios()}


class BrianPoliticaEnviosPorPagar(models.AbstractModel):
    _inherit = 'brian.politica'

    def _verificar_pagar_envio_al_chofer(self, argumentos):
        """Quien paga es contabilidad o Gerencia; la venta salió de bodega y tiene envío por pagar; no está pagado; el
        monto sigue siendo el del despacho; están el diario y el chofer (el de siempre o el que se dijo, que existe)."""
        if not puede_pagar(self.env.user):
            raise BrianError(SIN_PERMISO)
        Herramientas = self.env['brian.herramientas']
        registro = Herramientas._b_envio_por_pagar(argumentos.get('entrega'))
        if registro.estado == 'pagado':
            raise BrianError(f'El envío de {registro.orden_id.name} ya se le pagó al chofer '
                             f'({registro.factura_id.name}, lo pagó {registro.pagado_por.name}): no hago otro pago.')
        if registro:
            vivo = registro._monto_cambio()
            if vivo is not None:
                raise BrianError(registro._texto_monto_cambio(vivo))
        chofer = Herramientas._b_chofer(argumentos['chofer']) if argumentos.get('chofer') else None
        empresa = Herramientas._b_venta_del_envio(argumentos.get('entrega')).company_id
        faltan = empresa._dcasa_envio_faltan_para_pagar(chofer)
        if faltan:
            raise BrianError(empresa._dcasa_envio_texto_faltan(faltan))

    def _resumir_pagar_envio_al_chofer(self, argumentos):
        Herramientas = self.env['brian.herramientas']
        PorPagar = self.env['dcasa.envio.por.pagar']
        registro = Herramientas._b_envio_por_pagar(argumentos.get('entrega'))
        if registro:
            orden, entrega, monto = registro.orden_id, registro.entrega_id, registro.monto
        else:
            orden = Herramientas._b_venta_del_envio(argumentos.get('entrega'))
            entrega = orden.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing' and p.state == 'done').sorted('date_done')[-1:]
            monto = PorPagar._monto_de_la_venta(orden)
        ajustes = orden.company_id.sudo()
        cuentas = ', '.join(PorPagar._lineas_de_la_venta(orden).account_id.mapped('display_name'))
        chofer = Herramientas._b_chofer_del_pago(registro or orden, argumentos.get('chofer'))
        return '\n'.join((
            f'Pagarle al chofer el envío de {orden.name}'
            + (f' (entrega {entrega.name}' if entrega else ' (') + f', cliente {orden.partner_id.display_name}).',
            f'• Factura del proveedor a {chofer.display_name} por {moneda(monto)}, contra la cuenta {cuentas}.',
            f'• Pago de {moneda(monto)} por {ajustes.dcasa_envio_diario_id.display_name}.',
            '• Una sola vez: si ya se pagó, no se repite.'))

    def _verificar_cambiar_ajustes_de_envios_por_pagar(self, argumentos):
        if not puede_pagar(self.env.user):
            raise BrianError(SIN_PERMISO)
        self.env['brian.herramientas']._b_ajustes_envios_pedidos(
            argumentos.get('cuenta'), argumentos.get('chofer'), argumentos.get('diario'),
            bool(argumentos.get('vaciar')))

    def _resumir_cambiar_ajustes_de_envios_por_pagar(self, argumentos):
        cuenta, chofer, diario = self.env['brian.herramientas']._b_ajustes_envios_pedidos(
            argumentos.get('cuenta'), argumentos.get('chofer'), argumentos.get('diario'),
            bool(argumentos.get('vaciar')))
        empresa = self.env.company
        lineas = ['Cambiar los ajustes de los envíos por pagar al chofer.',
                  f'• Antes: {empresa._dcasa_envio_por_pagar_texto()}.',
                  f'• Ahora: cuenta: {cuenta.display_name or "vacía"}; '
                  f'chofer de siempre: {chofer.display_name or "vacío"}; diario: {diario.display_name or "vacío"}.']
        if not cuenta:
            lineas.append('• Con la cuenta vacía, el envío vuelve a facturarse como venta.')
        return '\n'.join(lineas)


class BrianAgentesEnviosPorPagar(models.AbstractModel):
    """Pagarle al chofer y cambiar la cuenta de los envíos: cerrado SIEMPRE a los agentes de IA (como confirmar pagos
    en ``dcasa_brian``), aunque alguien les abra la herramienta."""
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def motivo_bloqueo(self, spec, argumentos=None):
        motivo = super().motivo_bloqueo(spec, argumentos)
        if not motivo and spec.get('nombre') in BLOQUEADAS_A_AGENTES:
            return MENSAJE_AGENTES
        return motivo
