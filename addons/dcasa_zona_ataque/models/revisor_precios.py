"""El revisor de precios del borrador (pedido de la dueña, 2026-12-11, de las ideas de Grok): marca los precios de un
mensaje que todavía NO salió y no coinciden con lo que dice el sistema.

Los clientes recibían precios «de memoria» (Flex a $99.99 cuando el sistema decía $96.99; un total viejo de la misma
conversación). La guardia de salida ya borra el precio que no puede respaldar, pero lo borra al mandar y sin explicar.
Aquí se revisa ANTES, con la explicación de cada uno:

* cada monto en dólares del borrador se compara con la cotización y el apartado del caso (los de Odoo, sin tocar) y con
  el catálogo vigente de hoy (precio de lista, de campaña y combo de campaña, con o sin ITBMS: la misma consulta que usa
  la guardia, ``caso_precios.py``);
* se marca el que no existe en ninguno, el que existe pero se dijo con la forma de ITBMS equivocada («$300.00 con
  ITBMS» cuando $300.00 es el precio sin impuesto) y el que existe pero no dice su ITBMS (la guardia lo quitaría);
* NO escribe nada, NO corrige el texto y NO calcula ni inventa ningún precio.

Es solo lectura. Lo usa la herramienta MCP ``revisar_precios_del_mensaje`` (un agente que redacta antes de
``escribir_al_cliente``); quien haga la pantalla puede llamar el mismo método privado ``_za_revisar_precios``.
"""
from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import MAX_RESPUESTA

from . import precios_texto as T
from .caso_precios import MAX_MONTOS_POR_TEXTO
from .herramientas_za import GRUPOS_ZONA, PARAM_CASO

HERRAMIENTAS_DEL_REVISOR = frozenset({'revisar_precios_del_mensaje'})
DICHO_COMO = {T.CON: 'con ITBMS', T.MAS: '+ ITBMS', None: 'sin decir su ITBMS'}


def montos_del_borrador(texto):
    """``[(valor, forma)]`` de CADA monto en dólares del texto, en el orden en que sale y sin repetir: ``forma`` es
    ``T.CON`` («$171.19 con ITBMS»), ``T.MAS`` («$159.99 + ITBMS») o ``None`` si no dice su impuesto. Lee con las mismas
    formas que la guardia de salida (``precios_texto.py``)."""
    texto = texto or ''
    vistos, salida = set(), []
    for monto in T._MONTO.finditer(texto):
        try:
            valor = round(T.parsear_monto(monto.group(1)), 2)
        except ValueError:
            continue
        despues = texto[monto.end():monto.end() + T._VENTANA]
        antes = texto[max(0, monto.start() - T._ANTES):monto.start()]
        if T._CON_ITBMS.search(despues):
            forma = T.CON
        elif T._MAS_ITBMS.search(despues) or T._EL_NORMAL_ES.search(antes):
            forma = T.MAS
        else:
            forma = None
        if (valor, forma) not in vistos:
            vistos.add((valor, forma))
            salida.append((valor, forma))
    return salida[:MAX_MONTOS_POR_TEXTO]


class ZaCasoRevisorDePrecios(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_revisar_precios(self, texto):
        """Revisa los precios de un borrador contra la cotización del caso y el catálogo de hoy. Devuelve
        ``{ok, montos: [{monto, dicho_como, coincide, con_que, problema, aviso}], avisos}``. ``ok`` es verdadero si todo
        monto coincide y dice su ITBMS (un texto sin montos es ``ok``: no hay nada que revisar)."""
        self.ensure_one()
        montos = montos_del_borrador(texto)
        if not montos:
            return {'ok': True, 'montos': [], 'avisos': []}
        propios = set(self._precios_permitidos())
        catalogo = self._precios_vigentes_del_catalogo(sorted({valor for valor, _forma in montos}))
        filas = []
        for valor, forma in montos:
            monto = self._formato_de_monto(valor)
            en_cotizacion = monto in propios
            en_con, en_mas = valor in catalogo[T.CON], valor in catalogo[T.MAS]
            if not (en_cotizacion or en_con or en_mas):
                problema = 'no_existe'
                aviso = (f'{monto} no está en la cotización de este cliente ni en el catálogo de hoy: no lo digas; '
                         'búscalo con buscar_productos_za o cotízalo.')
            elif forma is None:
                problema = 'sin_itbms'
                aviso = (f'{monto} es un precio del sistema, pero el mensaje no dice su ITBMS y la guardia de salida '
                         'lo quitaría: escríbelo «con ITBMS» o «+ ITBMS» según sea.')
            elif not en_cotizacion and ((forma == T.CON and not en_con) or (forma == T.MAS and not en_mas)):
                problema = 'itbms_cruzado'
                existe = 'SIN ITBMS (sería «+ ITBMS»)' if en_mas else 'CON ITBMS'
                aviso = f'{monto} existe en el catálogo, pero como precio {existe}, no como lo dice el mensaje.'
            else:
                problema, aviso = None, ''
            filas.append({
                'monto': monto, 'dicho_como': DICHO_COMO[forma], 'coincide': problema != 'no_existe',
                'con_que': ('cotizacion' if en_cotizacion else 'catalogo') if problema != 'no_existe' else None,
                'problema': problema, 'aviso': aviso,
            })
        return {'ok': all(fila['problema'] is None for fila in filas), 'montos': filas,
                'avisos': [fila['aviso'] for fila in filas if fila['aviso']]}


class BrianHerramientasZonaRevisor(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.private
    @api.model
    def _za_herramientas(self):
        """Los nombres de la Zona más el del revisor (los que ve el agente de la Zona y corren «como agente»)."""
        return super()._za_herramientas() | HERRAMIENTAS_DEL_REVISOR

    @herramienta(
        nombre='revisar_precios_del_mensaje',
        descripcion='Revisa un borrador ANTES de mandarlo: cada precio en dólares que dice lo compara con la '
                    'cotización o el apartado de ese cliente y con el catálogo vigente de hoy (lista, campaña y combo '
                    'de campaña, con o sin ITBMS), y marca los que no existen, los que dicen mal su ITBMS y los que no '
                    'lo dicen (la guardia de salida los quitaría). No envía nada, no corrige el texto y no inventa '
                    'precios: si uno no coincide, búscalo con buscar_productos_za o cotiza.',
        parametros={'caso_id': PARAM_CASO,
                    'texto': {'type': 'string', 'description': 'El borrador del mensaje, tal como lo vas a mandar.'}},
        requeridos=['caso_id', 'texto'],
        nivel='lectura', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True,
        ejemplos=['¿está bien el precio de mi borrador? → caso_id=12, texto="La cama queda en $300.00 + ITBMS"'],
    )
    def _h_revisar_precios_del_mensaje(self, caso_id, texto):
        if not isinstance(texto, str) or not texto.strip():
            raise BrianError('«texto» es el borrador del mensaje y no puede ir vacío.')
        if len(texto) > MAX_RESPUESTA:
            raise BrianError(f'El borrador es muy largo (máximo {MAX_RESPUESTA} letras).')
        self.env['dcasa.za.caso']._za_quien()   # el rol de la Zona, como en todas las demás
        caso = self._za_caso_para_herramienta(caso_id)
        revision = caso._za_revisar_precios(texto)
        return {
            'caso_id': caso.id, **revision,
            'siguiente': ('Todos los precios coinciden con el sistema y dicen su ITBMS: puedes mandarlo con '
                          'escribir_al_cliente.' if revision['ok'] and revision['montos'] else
                          'Sin precios en el borrador.' if revision['ok'] else
                          'Corrige lo marcado y vuelve a revisarlo antes de mandarlo.'),
        }
