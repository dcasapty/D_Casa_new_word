#!/bin/bash
# Reconstruye la base de grabación desde cero: copia de misiones_dev + módulos al día + espejo del catálogo real + ajustes
S="${DCASA_PLAT:-$(cd "$(dirname "$0")" && pwd)}"
export PGPASSWORD=odoo DCASA_PIN_PEPPER=preview
cd "${DCASA_REPO:-$(git -C "$(dirname "$0")" rev-parse --show-toplevel)}"
psql -h localhost -U odoo -d postgres -c "DROP DATABASE IF EXISTS dcasa_video" -c "CREATE DATABASE dcasa_video TEMPLATE dcasa_misiones_dev OWNER odoo" >/dev/null
.venv/bin/python vendor/odoo/odoo-bin --addons-path=vendor/odoo/addons,vendor/odoo/odoo/addons,addons -d dcasa_video -i dcasa_pago_yappy,dcasa_pago_tilopay,dcasa_ubicacion,dcasa_comision_web,dcasa_guia,dcasa_buscar_foto,dcasa_brian_tienda -u dcasa_base,dcasa_socios,dcasa_mi_cuenta,website_dcasa,dcasa_catalogo,dcasa_envios --stop-after-init --db_host=localhost --db_user=odoo --db_password=odoo --without-demo=all > $S/init.log 2>&1
S=$S $S/odoo_sh.sh dcasa_video $S/espejo_catalogo.py
$S/odoo_sh.sh dcasa_video $S/config_s0.py
