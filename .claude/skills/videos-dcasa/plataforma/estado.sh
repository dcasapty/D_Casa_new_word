#!/bin/bash
# estado.sh guardar <nombre> | restaurar <nombre> : instantáneas de la base de grabación (para repetir tomas)
S="${DCASA_PLAT:-$(cd "$(dirname "$0")" && pwd)}"
export PGPASSWORD=odoo
pkill -f "odoo-bin.*dcasa_video" 2>/dev/null; sleep 2
if [ "$1" = guardar ]; then
  psql -h localhost -U odoo -d postgres -c "DROP DATABASE IF EXISTS dcasa_video_$2" -c "CREATE DATABASE dcasa_video_$2 TEMPLATE dcasa_video OWNER odoo" >/dev/null
  rm -rf ~/.local/share/Odoo/filestore/dcasa_video_$2; [ -d ~/.local/share/Odoo/filestore/dcasa_video ] && cp -r ~/.local/share/Odoo/filestore/dcasa_video ~/.local/share/Odoo/filestore/dcasa_video_$2
  echo "guardado $2"
else
  psql -h localhost -U odoo -d postgres -c "DROP DATABASE IF EXISTS dcasa_video" -c "CREATE DATABASE dcasa_video TEMPLATE dcasa_video_$2 OWNER odoo" >/dev/null
  rm -rf ~/.local/share/Odoo/filestore/dcasa_video; [ -d ~/.local/share/Odoo/filestore/dcasa_video_$2 ] && cp -r ~/.local/share/Odoo/filestore/dcasa_video_$2 ~/.local/share/Odoo/filestore/dcasa_video
  echo "restaurado $2"
fi
if [ "$3" != "sinservidor" ]; then
  nohup $S/servidor.sh > $S/server.log 2>&1 &
  for i in $(seq 1 40); do sleep 1; curl -s -o /dev/null http://localhost:8069/web/login && break; done
  for u in / /shop /shop/cart /mi-cuenta /socios/premios; do curl -s -o /dev/null http://localhost:8069$u; done
  echo "servidor arriba"
fi
