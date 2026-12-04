#!/bin/bash
cd "${DCASA_REPO:-$(git -C "$(dirname "$0")" rev-parse --show-toplevel)}"
export DCASA_PIN_PEPPER=preview TILOPAY_API_KEY=demo TILOPAY_API_USER=demo TILOPAY_API_PASSWORD=demo TILOPAY_ENTORNO=prueba
exec .venv/bin/python vendor/odoo/odoo-bin --addons-path=vendor/odoo/addons,vendor/odoo/odoo/addons,addons -d dcasa_video --db_host=localhost --db_user=odoo --db_password=odoo --http-port=8069 --without-demo=all --limit-time-real=600 --workers=0
