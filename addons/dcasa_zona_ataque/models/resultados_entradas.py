"""«Entradas por mes»: cuántos clientes NUEVOS entran a la Zona cada mes, separados del acumulado viejo (pedido del
dueño, 2026-12-20: «Resultados dice que en 30 días entraron 5,659 pero mezcla nuevos con los guardados. Por mes: cuántos
entraron por primera vez, cuántos se contactaron y cuánto se vendió de ellos»).

**La marca del caso** (``dcasa_za_ingreso_tipo``: ``nuevo`` o ``acumulado``) se escribe UNA vez, al abrir el caso, y
nadie la edita. La regla vive en UN solo lugar (``_za_marcar_ingreso``, en SQL: la usan el ``create`` y la migración que
marcó los casos de antes), en este orden:

1. Lo dice quien lo abre: el contexto ``dcasa_za_ingreso_tipo`` (``asignar_vendedora_en_bloque`` con
   ``tipos=acumulados`` pone ``acumulado``).
2. Lo abrió «Asignar en bloque (acumulados)» (su texto en el caso empieza así): ``acumulado``. Es lo que reconoce los
   del 2026-12-20, anteriores a la marca del contexto.
3. Un cliente propio de la Zona (``origen = propio``: lo consiguió ella o le escribió fuera de la cola): ``nuevo``.
4. El cliente llevaba quieto más de ``DIAS_PARA_SER_ACUMULADO`` (7) días cuando entró: ``acumulado``. «Quieto desde» es
   ``desde`` (cuando se le venció la ventana de 24 horas del WhatsApp oficial: su último mensaje + 24 h); si el caso no
   la tiene (el sitio web sin chat), la fecha en que nació su oportunidad. Así cae la carga del día del arranque
   (2026-12-07: Sofía pasó de golpe el embudo viejo, gente que no escribía hacía semanas o meses) sin depender de una
   fecha fija: un cliente que escribió ayer y entró ese mismo día es nuevo. Sofía revisa varias veces al día y pasa a
   quien cumplió 24 horas sin respuesta, así que un cliente de verdad nuevo entra a los uno o dos días.
5. Lo demás: ``nuevo``.

**Los grupos de la tabla** (por mes de Panamá en que el caso entró, ``pasado_en``):

* **Nuevos**: casos marcados ``nuevo`` que son el PRIMER caso de ese cliente en la Zona (por su ficha comercial: el de
  ``pasado_en`` más temprano). Es «cuántos entraron por primera vez».
* **Del acumulado**: casos marcados ``acumulado`` (la carga del arranque, los acumulados en bloque y los que llevaban
  más de una semana quietos).
* **Volvieron**: casos ``nuevo`` de un cliente que ya había estado en la Zona (se cerró o se descartó y volvió a
  entrar). Van aparte para que «Nuevos» sea solo gente que entra por primera vez; los tres suman todo lo que entró.

**Por cada grupo**: casos, **contactados** (la Zona le escribió de verdad: el caso tiene ``contactado_en``, que pone el
primer mensaje que sale por la Zona; lo mismo que «Le escribió la Zona» del embudo) y **ventas**: las atribuciones
ACTIVAS (``dcasa.za.atribucion``) de esos casos, cuántas y su neto sin ITBMS con las devoluciones restadas, cobradas
cuando sea hasta hoy. Es decir, las ventas van con el MES EN QUE EL CLIENTE ENTRÓ (la cohorte), no con el mes del
pago: «cuánto se vendió de los que entraron ese mes».

Todo en dos consultas agrupadas (nada de recorrer caso por caso) y en centavos enteros hasta el final.
"""
import re
from datetime import date

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError
from odoo.tools import SQL

from .resultados import dinero, pct

TIPOS_DE_INGRESO = [('nuevo', 'Nuevo'), ('acumulado', 'Del acumulado')]
CLAVE_CONTEXTO = 'dcasa_za_ingreso_tipo'
DIAS_PARA_SER_ACUMULADO = 7
TEXTO_DE_LOS_ACUMULADOS = 'Asignar en bloque (acumulados)'
MAX_MESES = 24
GRUPOS = (('nuevos', 'Nuevos'), ('acumulado', 'Del acumulado'), ('volvieron', 'Volvieron'))
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')
FORMA_DEL_MES = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
TEXTO = ('Por mes de Panamá en que el cliente entró a la Zona. Nuevos: su primera vez en la Zona. Del acumulado: la '
         'carga del arranque, los acumulados en bloque y los que llevaban más de %(dias)s días sin escribir cuando '
         'entraron. Volvieron: ya habían estado en la Zona. Contactados: la Zona les escribió. Ventas: las que la Zona '
         'se atribuye de esos clientes (sin ITBMS, menos devoluciones), pagadas cuando sea hasta hoy.')


def mes_de(valor, nombre):
    """``'AAAA-MM'`` → ``date`` del día 1; vacío → ``None``; otra cosa, un error en español."""
    if valor in (None, False, ''):
        return None
    if not isinstance(valor, str) or not FORMA_DEL_MES.match(valor.strip()):
        raise UserError(f'«{nombre}» tiene que ser un mes con el formato AAAA-MM (por ejemplo 2026-12).')
    anio, mes = valor.strip().split('-')
    return date(int(anio), int(mes), 1)


def mes_siguiente(dia):
    return date(dia.year + (dia.month == 12), dia.month % 12 + 1, 1)


def nombre_del_mes(dia):
    return f'{MESES[dia.month - 1]} {dia.year}'


def meses_entre(desde, hasta):
    """Los días 1 de cada mes de ``desde`` a ``hasta`` (los dos incluidos)."""
    salida, dia = [], desde
    while dia <= hasta:
        salida.append(dia)
        dia = mes_siguiente(dia)
    return salida


def cifras(fila):
    """``[casos, contactados, ventas, centavos]`` → lo que pinta la pantalla."""
    casos, contactados, ventas, centavos = fila
    return {'casos': casos, 'contactados': contactados, 'pct_contactados': pct(contactados, casos),
            'ventas': ventas, 'monto': dinero(centavos)}


class ZaCasoEntradas(models.Model):
    _inherit = 'dcasa.za.caso'

    dcasa_za_ingreso_tipo = fields.Selection(
        TIPOS_DE_INGRESO, 'Cómo entró', readonly=True, index=True, copy=False,
        help='Nuevo, o del acumulado viejo (la carga del arranque, los acumulados en bloque o un cliente que llevaba '
             'más de 7 días sin escribir cuando entró). Se decide una vez, al abrir el caso; no se edita.')

    @api.model_create_multi
    def create(self, vals_list):
        marcado = self.env.context.get(CLAVE_CONTEXTO)
        if marcado in dict(TIPOS_DE_INGRESO):
            vals_list = [{CLAVE_CONTEXTO: marcado, **vals} for vals in vals_list]
        casos = super().create(vals_list)
        casos._za_marcar_ingreso()
        return casos

    @api.private
    def _za_marcar_ingreso(self):
        """Marca nuevo o acumulado (la regla del docstring del módulo) en los casos de ``self`` que no la tengan; vacío:
        en TODOS los que no la tengan (la migración). Una sola consulta; no toca un caso ya marcado."""
        filtro = SQL('AND c.id = ANY(%s)', self.ids) if self else SQL()
        if self:
            self.flush_recordset(['desde', 'pasado_en', 'origen', 'motivo_texto', 'lead_id', CLAVE_CONTEXTO])
        self.env.cr.execute(SQL(
            """UPDATE dcasa_za_caso c SET dcasa_za_ingreso_tipo = CASE
                   WHEN c.motivo_texto LIKE %(texto)s THEN 'acumulado'
                   WHEN c.origen = 'propio' THEN 'nuevo'
                   WHEN COALESCE(c.desde, l.create_date) < c.pasado_en - make_interval(days => %(dias)s)
                       THEN 'acumulado'
                   ELSE 'nuevo' END
                 FROM dcasa_za_caso x LEFT JOIN crm_lead l ON l.id = x.lead_id
                WHERE x.id = c.id AND c.dcasa_za_ingreso_tipo IS NULL %(filtro)s""",
            texto=TEXTO_DE_LOS_ACUMULADOS + '%', dias=DIAS_PARA_SER_ACUMULADO, filtro=filtro))
        marcados = self.env.cr.rowcount
        self.invalidate_model([CLAVE_CONTEXTO])
        return marcados

    # ------------------------------------------------------------------
    # La API (Gerencia)
    # ------------------------------------------------------------------

    @api.model
    def za_entradas_por_mes(self, desde_mes=None, hasta_mes=None):
        """«Entradas por mes» para la pantalla de Resultados: SOLO Gerencia y administración. Ver
        ``_za_entradas_por_mes``."""
        self._za_quien(solo_gerencia=True)
        return self._za_entradas_por_mes(desde_mes, hasta_mes)

    @api.private
    @api.model
    def _za_entradas_por_mes(self, desde_mes=None, hasta_mes=None):
        """``{desde_mes, hasta_mes, generado_en, meses[{mes, nombre, nuevos, acumulado, volvieron, total}], total{…},
        dias_para_acumulado, texto}``; cada grupo trae ``{casos, contactados, pct_contactados, ventas, monto}``. Los
        meses van del más nuevo al más viejo, también los que no tuvieron entradas (en cero). Sin meses: desde el mes
        del primer caso de la Zona hasta el mes de hoy (de Panamá), como mucho los últimos 24. Quien llama ya revisó
        los permisos: aquí se lee con ``sudo``."""
        zona = self.env['dcasa.juan.ajustes'].obtener().horario().zona
        hoy = self._res_hoy()
        este_mes = date(hoy.year, hoy.month, 1)
        desde, hasta = mes_de(desde_mes, 'desde_mes'), mes_de(hasta_mes, 'hasta_mes') or este_mes
        if desde is None:
            primero = self.sudo().search([], order='pasado_en asc, id asc', limit=1).pasado_en
            inicio = H.a_local(primero, self.env['dcasa.juan.ajustes'].obtener().horario()).date() if primero else hoy
            desde = max(date(inicio.year, inicio.month, 1), self._za_meses_atras(hasta, MAX_MESES - 1))
        if desde > hasta:
            raise UserError(self.env._('«desde_mes» no puede ser después de «hasta_mes».'))
        meses = meses_entre(desde, hasta)
        if len(meses) > MAX_MESES:
            raise UserError(self.env._('Se pueden mirar como mucho %s meses a la vez.', MAX_MESES))
        inicio_utc, _fin = self._res_limites(desde, desde)
        fin_utc, _fin2 = self._res_limites(mes_siguiente(hasta), mes_siguiente(hasta))
        cuentas = {mes.strftime('%Y-%m'): {g: [0, 0, 0, 0] for g, _n in GRUPOS} for mes in meses}
        for mes, grupo, casos, contactados, ventas, centavos in self._za_entradas_sql(zona, inicio_utc, fin_utc):
            if mes in cuentas:
                cuentas[mes][grupo] = [casos, contactados, ventas, centavos]
        total = {g: [sum(cuentas[m][g][i] for m in cuentas) for i in range(4)] for g, _n in GRUPOS}
        filas = []
        for mes in reversed(meses):
            grupos = cuentas[mes.strftime('%Y-%m')]
            filas.append({'mes': mes.strftime('%Y-%m'), 'nombre': nombre_del_mes(mes),
                          **{g: cifras(grupos[g]) for g, _n in GRUPOS},
                          'total': cifras([sum(grupos[g][i] for g, _n in GRUPOS) for i in range(4)])})
        return {
            'desde_mes': desde.strftime('%Y-%m'), 'hasta_mes': hasta.strftime('%Y-%m'),
            'generado_en': H.a_iso(fields.Datetime.now()),
            'grupos': [{'clave': g, 'nombre': n} for g, n in GRUPOS],
            'meses': filas,
            'total': {**{g: cifras(total[g]) for g, _n in GRUPOS},
                      'total': cifras([sum(total[g][i] for g, _n in GRUPOS) for i in range(4)])},
            'dias_para_acumulado': DIAS_PARA_SER_ACUMULADO,
            'texto': TEXTO % {'dias': DIAS_PARA_SER_ACUMULADO},
        }

    @api.model
    def _za_meses_atras(self, mes, cuantos):
        anio, numero = divmod(mes.year * 12 + mes.month - 1 - cuantos, 12)
        return date(anio, numero + 1, 1)

    @api.model
    def _za_entradas_sql(self, zona, inicio, fin):
        """``[(mes 'AAAA-MM', grupo, casos, contactados, ventas, centavos)]`` de los casos que entraron en
        ``[inicio, fin)`` (UTC). «El primero» de cada cliente se busca entre TODOS sus casos, no solo los del
        periodo: quien entró en noviembre y volvió en diciembre, en diciembre «volvió»."""
        self.env['dcasa.za.caso'].flush_model(['partner_id', 'pasado_en', 'contactado_en', CLAVE_CONTEXTO])
        self.env['dcasa.za.atribucion'].flush_model(['caso_id', 'estado', 'neto_final_centavos'])
        self.env['res.partner'].flush_model(['commercial_partner_id'])
        self.env.cr.execute(SQL(
            """WITH base AS (
                   SELECT c.id, c.pasado_en, c.contactado_en, COALESCE(c.dcasa_za_ingreso_tipo, 'nuevo') AS tipo,
                          COALESCE(p.commercial_partner_id, p.id) AS cliente
                     FROM dcasa_za_caso c JOIN res_partner p ON p.id = c.partner_id
               ), primero AS (
                   SELECT DISTINCT ON (cliente) id FROM base ORDER BY cliente, pasado_en, id
               ), ventas AS (
                   SELECT caso_id, COUNT(*) FILTER (WHERE neto_final_centavos <> 0) AS cuantas,
                          SUM(neto_final_centavos) AS centavos
                     FROM dcasa_za_atribucion WHERE estado = 'activa' GROUP BY caso_id
               )
               SELECT to_char(timezone(%(zona)s, timezone('UTC', b.pasado_en)), 'YYYY-MM') AS mes,
                      CASE WHEN b.tipo = 'acumulado' THEN 'acumulado'
                           WHEN pr.id IS NOT NULL THEN 'nuevos' ELSE 'volvieron' END AS grupo,
                      COUNT(*), COUNT(b.contactado_en), COALESCE(SUM(v.cuantas), 0)::int,
                      COALESCE(SUM(v.centavos), 0)::bigint
                 FROM base b LEFT JOIN primero pr ON pr.id = b.id LEFT JOIN ventas v ON v.caso_id = b.id
                WHERE b.pasado_en >= %(inicio)s AND b.pasado_en < %(fin)s
                GROUP BY 1, 2""",
            zona=zona, inicio=inicio, fin=fin))
        return self.env.cr.fetchall()
