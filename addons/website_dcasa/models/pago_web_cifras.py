"""Las cifras de «Web: pago pendiente» que leen a la vez la tienda (``pago_web``) y la pantalla de Ajustes
(``res_config_settings``): viven aquí, sin modelos, para que ninguno de los dos tenga que importar al otro."""

PARAMETRO_HORAS = 'website_dcasa.web_sin_pago_horas'
# Las horas de fábrica para cancelar una compra web sin pago: 72 (decisión del dueño, 2026-12-12; antes 0 = apagado).
# Sin parámetro (una base nueva o que nadie tocó) valen estas; un ``0`` GUARDADO es «apagado» a propósito (ver
# ``ResConfigSettings.set_values``). Una base que ya existía las recibe con la migración 19.0.1.20.0.
HORAS_SIN_PAGO_DE_FABRICA = 72
