"""Ningún menú raíz de Odoo sale con su ícono de Odoo, para ningún rol, con o sin modo desarrollador.

Pedido de la dueña (2026-12-11): a una vendedora le salían Conversaciones (Discuss), Calendario, Rastreador de enlaces
y Aplicaciones con los íconos de Odoo. La causa: esos menús se «ocultaban» en el grupo ``base.group_no_one``, que Odoo
le da a todo usuario interno y solo apaga fuera del modo desarrollador; con ``?debug=1`` salían todos (y
«Aplicaciones», que de fábrica es solo del administrador técnico, quedó al alcance de cualquiera). Esta prueba recorre
los menús raíz que ve cada rol y falla si alguno usa un ícono que no sea de un módulo dcasa_* (así, instalar otra app
de Odoo no lo vuelve a abrir).
"""
import re

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

# Los roles de la tienda con los grupos que Brian les da (dcasa_brian/models/herramientas_usuarios.py::ROLES; una prueba
# más abajo vigila que sigan siendo los mismos), más el empleado sin rol (p. ej. un chofer).
ROLES = {
    'vendedor': ('dcasa_base.group_vendedora',),
    'caja': ('dcasa_base.group_caja',),
    'gerencia': ('dcasa_base.group_gerencia',),
    'contador': ('account.group_account_manager', 'sales_team.group_sale_salesman_all_leads', 'stock.group_stock_user'),
    'administrador': ('base.group_system', 'sales_team.group_sale_manager', 'account.group_account_manager',
                      'stock.group_stock_manager'),
    'empleado': (),
}
# Menús raíz que pueden usar un ícono que NO es de un módulo dcasa_*: xmlid -> por qué. Vacío a propósito: cada app de
# Odoo que alguien pueda ver lleva ícono propio (dcasa_interfaz/data/iconos_data.xml).
EXCEPCIONES = {}
SOLO_ADMIN = ('calendar.mail_menu_calendar', 'utm.menu_link_tracker_root', 'base.menu_management', 'base.menu_tests',
              'spreadsheet_dashboard.spreadsheet_dashboard_menu_root')


def es_propio(web_icon):
    modulo = (web_icon or '').split(',')[0]
    return modulo.startswith('dcasa_') or modulo == 'website_dcasa'


@tagged('post_install', '-at_install')
class TestMenusSinOdoo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        grupo_usuario = cls.env.ref('base.group_user')
        cls.usuarios = {}
        for rol, grupos in ROLES.items():
            cls.usuarios[rol] = cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': f'Menú {rol}', 'login': f'menu_{rol}', 'lang': 'es_419',
                'group_ids': [Command.set((grupo_usuario | cls.env['res.groups'].browse(
                    [cls.env.ref(g).id for g in grupos])).ids)]})
        # Quien tiene TODOS los grupos de Odoo (menos los de portal y público): el peor caso.
        todos = cls.env['res.groups'].search([]) - cls.env.ref('base.group_portal') - cls.env.ref('base.group_public')
        cls.usuarios['todos los grupos'] = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Menú todos', 'login': 'menu_todos', 'lang': 'es_419',
            'group_ids': [Command.set((grupo_usuario | todos).ids)]})

    def raices(self, usuario, debug):
        Menu = self.env['ir.ui.menu']
        visibles = Menu.with_user(usuario)._visible_menu_ids(debug)
        return Menu.sudo().with_context(lang='es_419').browse(visibles).filtered(lambda m: not m.parent_id)

    def test_ningun_rol_ve_un_icono_de_odoo_ni_en_modo_desarrollador(self):
        for rol, usuario in self.usuarios.items():
            for debug in (False, True):
                raices = self.raices(usuario, debug)
                self.assertTrue(raices, f'{rol}: sin menús')
                for menu in raices:
                    xmlid = menu.get_external_id().get(menu.id)
                    if xmlid in EXCEPCIONES:
                        continue
                    donde = f'{rol} (debug={debug}): «{menu.name}» ({xmlid}) con ícono «{menu.web_icon}»'
                    self.assertTrue(es_propio(menu.web_icon), f'{donde} no es de un módulo dcasa_*')
                    self.assertTrue(menu.web_icon_data, f'{donde} no tiene la imagen guardada')

    def test_los_iconos_propios_de_las_apps_de_odoo_existen_y_son_planos(self):
        for xmlid in ('mail.menu_root_discuss', 'calendar.mail_menu_calendar', 'utm.menu_link_tracker_root',
                      'base.menu_management', 'base.menu_tests', 'dcasa_interfaz.menu_estadisticas'):
            menu = self.env.ref(xmlid)
            self.assertTrue(menu.web_icon.startswith('dcasa_interfaz,'), xmlid)
            svg = open(file_path(menu.web_icon.replace(',', '/', 1)), encoding='utf-8').read()
            self.assertIn('#FED00F', svg, f'{xmlid}: falta el toque amarillo de la marca')
            self.assertIn('#FFFFFF', svg, f'{xmlid}: falta el trazo blanco')
            # Sistema plano: sin degradados, sombras ni filtros.
            self.assertFalse(re.search(r'Gradient|<filter|feDropShadow|box-shadow', svg), xmlid)

    def test_aplicaciones_y_las_apps_de_odoo_son_solo_del_administrador_tecnico_aun_en_modo_desarrollador(self):
        for rol, usuario in self.usuarios.items():
            for debug in (False, True):
                xmlids = {m.get_external_id().get(m.id) for m in self.raices(usuario, debug)}
                if rol in ('administrador', 'todos los grupos'):
                    self.assertIn('base.menu_management', xmlids, f'{rol}: el administrador sí ve Aplicaciones')
                    continue
                self.assertFalse(xmlids & set(SOLO_ADMIN), f'{rol} (debug={debug}) ve {xmlids & set(SOLO_ADMIN)}')

    def test_aunque_una_actualizacion_de_odoo_deje_esos_menus_sin_grupo_siguen_sin_verse(self):
        """``-u all`` recarga los menús de Odoo con sus grupos de fábrica; el límite no depende de ellos."""
        from odoo.addons.dcasa_base import MENUS_DE_ODOO
        menus = [self.env.ref(x) for x in MENUS_DE_ODOO if self.env.ref(x, raise_if_not_found=False)]
        self.assertTrue(menus)
        for menu in menus:
            menu.group_ids = False
        for rol in ('vendedor', 'caja', 'contador', 'empleado'):
            for debug in (False, True):
                visibles = self.env['ir.ui.menu'].with_user(self.usuarios[rol])._visible_menu_ids(debug)
                for menu in menus:
                    self.assertNotIn(menu.id, visibles, f'{rol} (debug={debug}) ve {menu.complete_name}')

    def test_el_chat_interno_es_de_gerencia_y_administradores_y_no_se_confunde_con_conversaciones(self):
        chat = self.env.ref('mail.menu_root_discuss')
        self.assertEqual(chat.with_context(lang='es_419').name, 'Chat interno')
        for rol, usuario in self.usuarios.items():
            for debug in (False, True):
                raices = self.raices(usuario, debug)
                nombres = raices.mapped('name')
                self.assertEqual(len(nombres), len(set(nombres)), f'{rol}: dos menús con el mismo nombre: {nombres}')
                ve_el_chat = chat in raices
                self.assertEqual(ve_el_chat, rol in ('gerencia', 'administrador', 'todos los grupos'),
                                 f'{rol} (debug={debug}): chat interno visible={ve_el_chat}')

    def test_los_roles_de_la_prueba_son_los_de_brian(self):
        if 'brian.herramientas' not in self.env:
            self.skipTest('dcasa_brian no está instalado')
        from odoo.addons.dcasa_brian.models.herramientas_usuarios import ROLES as ROLES_BRIAN
        esperados = {('caja' if rol == 'cajero' else rol): set(g) for rol, g in ROLES_BRIAN.items()}
        esperados = {'vendedor': esperados['vendedor']} | {k: v for k, v in esperados.items() if k != 'vendedor'}
        propios = {rol: set(g) for rol, g in ROLES.items() if rol != 'empleado'}
        self.assertEqual(propios, esperados)
