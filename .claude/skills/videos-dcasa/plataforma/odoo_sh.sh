#!/bin/bash
# uso: odoo_sh.sh <db> <script.py> [env...]   (corre un script dentro de odoo-bin shell)
cd "${DCASA_REPO:-$(git -C "$(dirname "$0")" rev-parse --show-toplevel)}"
export DCASA_PIN_PEPPER=preview
.venv/bin/python vendor/odoo/odoo-bin shell --addons-path=vendor/odoo/addons,vendor/odoo/odoo/addons,addons -d "$1" --db_host=localhost --db_user=odoo --db_password=odoo --no-http < "$2" 2>&1 | grep -v " INFO \| WARNING "
