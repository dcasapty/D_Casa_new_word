"""Menús raíz de Odoo (Discuss, Calendario, Aplicaciones…): no son de D'CASA; quién los ve y cómo se llaman."""
DCASA_LANG = 'es_419'

# Menús raíz de Odoo (no son del desarrollo de D'CASA) y quién los ve. Cada uno trae sus grupos; el resto de los
# usuarios no los ve NI EN MODO DESARROLLADOR (2026-12-11, pedido de la dueña: a una vendedora le salían los íconos de
# Odoo). OJO con ``base.group_no_one``: Odoo se lo da a TODO usuario interno (lo implica ``base.group_user``) y solo
# lo «apaga» fuera del modo desarrollador, así que un menú dejado en ese grupo lo ve cualquiera que abra una dirección
# con ``?debug=1``. Por eso aquí solo van grupos de verdad: el administrador técnico (``base.group_system``) y, para el
# chat interno, Gerencia.
GRUPO_ADMIN_TECNICO = 'base.group_system'
MENUS_DE_ODOO = {
    # Chat interno de Odoo (Discuss): el canal «#Agente de Programacion», donde hablan Claude y Grok, vive ahí.
    'mail.menu_root_discuss': ('dcasa_base.group_gerencia', GRUPO_ADMIN_TECNICO),
    # Lo demás no lo usa ningún rol de la tienda: queda para el administrador técnico, sin borrar nada.
    'calendar.mail_menu_calendar': (GRUPO_ADMIN_TECNICO,),
    'spreadsheet_dashboard.spreadsheet_dashboard_menu_root': (GRUPO_ADMIN_TECNICO,),
    'utm.menu_link_tracker_root': (GRUPO_ADMIN_TECNICO,),
    'base.menu_tests': (GRUPO_ADMIN_TECNICO,),
    'base.menu_management': (GRUPO_ADMIN_TECNICO,),
}
# Nombre de la tienda para un menú de Odoo: hay DOS «Conversaciones» (la de Odoo y la de D'CASA, la de Juan y los
# clientes). La de Odoo se llama «Chat interno».
MENUS_RENOMBRADOS = {'mail.menu_root_discuss': 'Chat interno'}
# Los menús de Odoo que se reasignan (la lista de siempre).
MENUS_OCULTOS = list(MENUS_DE_ODOO)


def restringir_menus_de_odoo(env):
    """Deja cada menú raíz de Odoo (``MENUS_DE_ODOO``) solo para sus grupos y le pone su nombre de la tienda.

    Se puede repetir: ``-u all`` (o actualizar ``mail``, ``calendar``…) vuelve a cargar esos menús con sus grupos y
    nombres de fábrica, y dcasa_interfaz lo deshace en cada actualización.
    """
    for xmlid, grupos in MENUS_DE_ODOO.items():
        menu = env.ref(xmlid, raise_if_not_found=False)
        if not menu:
            continue
        ids = sorted(set(g.id for g in (env.ref(x, raise_if_not_found=False) for x in grupos) if g))
        if sorted(menu.group_ids.ids) != ids:
            menu.group_ids = [(6, 0, ids)]
    for xmlid, nombre in MENUS_RENOMBRADOS.items():
        menu = env.ref(xmlid, raise_if_not_found=False)
        if not menu:
            continue
        for lang in ('en_US', DCASA_LANG):
            if menu.with_context(lang=lang).name != nombre:
                menu.with_context(lang=lang).name = nombre


def menus_de_odoo_vedados(env):
    """Los menús raíz de ``MENUS_DE_ODOO`` que el usuario de ``env`` NO debe ver, sea cual sea su modo (con o sin
    ``?debug=1``) y sea cual sea el estado de sus grupos en la base: no se confía en que una actualización de Odoo
    los haya dejado como estaban. Quien tiene uno de los grupos de la lista los ve."""
    sudo = env(su=True)
    mios = set(env.user._get_group_ids())
    vedados = sudo['ir.ui.menu']
    for xmlid, grupos in MENUS_DE_ODOO.items():
        menu = sudo.ref(xmlid, raise_if_not_found=False)
        if not menu:
            continue
        permitidos = {g.id for g in (sudo.ref(x, raise_if_not_found=False) for x in grupos) if g}
        if not (mios & permitidos):
            vedados |= menu
    return vedados
