"""``unir_cuentas_de_la_zona``: la herramienta MCP con que Gerencia dice qué cuentas son de UNA persona de la Zona
(decisión de la dueña, 2026-12-20: «todos los usuarios de Hillary son el mismo»; ver ``persona_unica.py``).

No se adivina nada: en producción hay varios usuarios que se llaman igual («Hillary Medina»). Cada nombre se busca
primero por login o correo exacto (o «#id»); si un nombre coincide con más de un usuario, NO se une ninguno de esos y
se devuelven todos los candidatos (nombre, login, id, si es agente de IA, si está archivado) para volver a llamarla
con el login. Primero simula; ``confirmar=true`` aplica. ``quitar=true`` desune.
"""
from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta

from .persona_unica import CAMPO, puede_unir

GRUPOS_GERENCIA = (('sales_team.group_sale_manager', 'base.group_system'),)
MAX_CUENTAS = 10
MAX_CANDIDATOS = 10


class BrianHerramientasZaCuentas(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _za_fila_de_cuenta(self, usuario):
        return {'id': usuario.id, 'nombre': usuario.name, 'login': usuario.login, 'activo': usuario.active,
                'agente_de_ia': bool(usuario._brian_es_agente()),
                'es_cuenta_de': usuario[CAMPO].name or None}

    @api.model
    def _za_buscar_cuenta(self, texto):
        """``(usuario | None, candidatos)``: uno solo si no hay duda; si hay varios, ninguno y la lista."""
        texto = str(texto or '').strip()
        Users = self.env['res.users'].sudo().with_context(active_test=False)
        base = [('share', '=', False)]
        if texto.startswith('#') and texto[1:].isdigit():
            encontrados = Users.search(base + [('id', '=', int(texto[1:]))])
        else:
            encontrados = Users.search(base + ['|', ('login', '=ilike', texto), ('email', '=ilike', texto)])
            if not encontrados:
                encontrados = Users.search(base + [('name', 'ilike', texto)], limit=MAX_CANDIDATOS + 1)
        if len(encontrados) == 1:
            return encontrados, []
        return None, encontrados[:MAX_CANDIDATOS]

    @herramienta(
        nombre='unir_cuentas_de_la_zona',
        descripcion='Dice qué usuarios (otra cuenta o su agente de IA) son de UNA persona de la Zona: sus ventas, '
                    'cotizaciones, esfuerzo y comisión se suman a ella. Simula; confirmar=true aplica. Con nombres '
                    'repetidos, usa el login.',
        parametros={
            'principal': {'type': 'string', 'description': 'La persona de verdad: login, correo, «#id» o nombre.'},
            'cuentas': {'type': 'string', 'description': 'Las otras cuentas, separadas por coma (login, correo, «#id» '
                                                         'o nombre).'},
            'confirmar': {'type': 'boolean', 'description': 'false (por defecto) = solo simula; true = lo aplica.'},
            'quitar': {'type': 'boolean', 'description': 'true = desune esas cuentas de la persona.'},
        },
        requeridos=['principal', 'cuentas'], nivel='construccion', categoria='usuarios', grupos=GRUPOS_GERENCIA,
        ejemplos=['las cuentas de Hillary → principal=hillary@dcasapty.com, cuentas=hillary-hark, stacy',
                  'aplícalo → confirmar=true'],
    )
    def _h_unir_cuentas_de_la_zona(self, principal, cuentas, confirmar=False, quitar=False):
        if not puede_unir(self.env.user):
            raise BrianError('Solo Gerencia o un administrador dice qué cuentas son de qué persona.')
        if not isinstance(confirmar, bool) or not isinstance(quitar, bool):
            raise BrianError('«confirmar» y «quitar» son verdadero o falso.')
        terminos = [t.strip() for t in str(cuentas or '').split(',') if t.strip()]
        if not terminos:
            raise BrianError('Dime qué cuentas (login, correo, «#id» o nombre), separadas por coma.')
        if len(terminos) > MAX_CUENTAS:
            raise BrianError(f'Como mucho {MAX_CUENTAS} cuentas por vez.')
        persona, elegidas, ambiguas = self._za_resolver_cuentas(principal, terminos)
        cambios, no_se_puede = self._za_clasificar_cuentas(persona, elegidas, quitar)
        aplicar = bool(confirmar and persona and not ambiguas and not no_se_puede and cambios)
        if aplicar:
            cambios.write({CAMPO: False if quitar else persona.id})
        datos = {
            'principal': self._za_fila_de_cuenta(persona) if persona else None,
            'accion': 'desunir' if quitar else 'unir',
            'cuentas': [self._za_fila_de_cuenta(c) for c in cambios],
            'ambiguas': ambiguas, 'no_se_puede': no_se_puede, 'aplicado': aplicar,
        }
        if persona:
            datos['cuentas_de_la_persona_ahora'] = [self._za_fila_de_cuenta(c) for c in persona.with_context(
                active_test=False).dcasa_za_cuentas_ids]
            datos['se_le_debe_ahora'] = self._za_pendiente_de(persona._za_con_sus_cuentas())
            if not quitar and not aplicar:
                datos['se_le_debe_si_se_une'] = self._za_pendiente_de(persona._za_con_sus_cuentas() | cambios)
        datos['siguiente_paso'] = self._za_siguiente_paso_cuentas(ambiguas, no_se_puede, confirmar, cambios)
        datos['nota'] = ('El libro de la comisión no se reescribe: lo viejo de cada cuenta se suma bajo la persona; '
                         'lo nuevo y los pagos van a la persona.')
        return datos

    @api.model
    def _za_resolver_cuentas(self, principal, terminos):
        """``(persona | None, cuentas sin duda, ambiguas[])``. Lo que no se encuentra o tiene varios candidatos va a
        ``ambiguas`` con la lista, y no se une."""
        persona, candidatos = self._za_buscar_cuenta(principal)
        ambiguas = []
        if not persona:
            ambiguas.append(self._za_ambigua(principal, 'principal', candidatos))
        elif persona[CAMPO]:
            raise BrianError(f'{persona.name} ({persona.login}) ya es una cuenta de {persona[CAMPO].name}: la '
                             'principal tiene que ser la persona de verdad.')
        elegidas = self.env['res.users'].sudo()
        for termino in terminos:
            cuenta, candidatos = self._za_buscar_cuenta(termino)
            if cuenta:
                elegidas |= cuenta
            else:
                ambiguas.append(self._za_ambigua(termino, 'cuenta', candidatos))
        return persona, (elegidas - persona if persona else elegidas), ambiguas

    @api.model
    def _za_ambigua(self, texto, para, candidatos):
        return {'buscaste': str(texto or '').strip(), 'para': para,
                'motivo': 'Coincide con varios usuarios.' if candidatos else 'No encontré ningún usuario así.',
                'candidatos': [self._za_fila_de_cuenta(u) for u in candidatos]}

    @api.model
    def _za_clasificar_cuentas(self, persona, elegidas, quitar):
        """``(las que cambian, no_se_puede[])``. Lo que ya está como se pide no cambia."""
        cambios, no_se_puede = self.env['res.users'].sudo(), []
        for cuenta in elegidas:
            motivo = None
            if quitar:
                if persona and cuenta[CAMPO] != persona:
                    motivo = 'No es una cuenta de esta persona.'
            elif cuenta.dcasa_za_cuentas_ids:
                motivo = 'Es la principal de otras cuentas: únelas primero a esta persona.'
            elif persona and cuenta[CAMPO] == persona:
                continue   # ya estaba
            if motivo:
                no_se_puede.append({**self._za_fila_de_cuenta(cuenta), 'motivo': motivo})
            else:
                cambios |= cuenta
        return cambios, no_se_puede

    @api.model
    def _za_pendiente_de(self, cuentas):
        """Lo que se le debe (dólares) sumando el libro de esas cuentas."""
        saldos = self.env['dcasa.za.comision.movimiento']._saldos(cuentas)
        return round(sum(fila['pendiente'] for fila in saldos.values()) / 100.0, 2)

    @api.model
    def _za_siguiente_paso_cuentas(self, ambiguas, no_se_puede, confirmar, cambios):
        if ambiguas:
            return ('Hay nombres que no encontré o que coinciden con varios usuarios: no se cambió ninguno. Vuelve a '
                    'llamarla con el login (o «#id») de cada uno.')
        if no_se_puede:
            return 'Corrige las cuentas de «no_se_puede» y vuelve a llamarla.'
        if not cambios:
            return 'No hay nada que cambiar: ya estaba así.'
        if not confirmar:
            return 'Es una simulación: no cambió nada. Si está bien, llámala igual con confirmar=true.'
        return 'Listo. Los resultados de la Zona ya lo suman bajo la persona.'
