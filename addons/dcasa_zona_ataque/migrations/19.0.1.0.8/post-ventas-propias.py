"""«Cuenta lo que la persona de la Zona vende, aunque no haya mensaje» (2026-12-22, ``models/atribucion_propia.py``).

* Desde cuándo rige: el momento de esta actualización (solo si está vacío), nunca hacia atrás.
* Las ventas que ya contaban, contaban por el mensaje de la Zona: se les escribe ese motivo. No cambia ningún monto ni
  el libro de la comisión."""


def migrate(cr, version):
    if not version:
        return
    cr.execute("UPDATE dcasa_za_ajustes SET venta_propia_desde = (now() AT TIME ZONE 'UTC') "
               "WHERE venta_propia_desde IS NULL")
    cr.execute("UPDATE dcasa_za_atribucion SET motivo = 'mensaje' WHERE motivo IS NULL AND estado = 'activa'")
