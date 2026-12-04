# Medir la calidad antes de decir «listo»

Claude no oye ni ve el video terminado. Por eso todo lo que la dueña exigió se **mide** con herramientas; mirar que el estado diga «Listo» no prueba nada (el video de la 6220 decía «Listo» con la voz cortada).

## 1. La voz entera (lo más importante)

```bash
# 1) direcciones del mp4 y de la locución: ver_video (caducan en 12 h)
curl -sS -o locucion.mp3 "<dirección de la locución>"
curl -sS -o video.mp4    "<dirección del mp4>"
# 2) comparar
python scripts/medir_voz.py locucion.mp3 video.mp4
```

- Salida buena: `VOZ ENTERA: todos los trozos caen con desfase 0.00 s` y código de salida 0.
- Salida mala: `HAY CORTES…` y las líneas con `<-- SILENCIO METIDO ANTES DE ESTE TROZO`. Arreglo: `pausa: 0` en todas las escenas menos la última, aprobar, renderizar otra vez (la voz no se vuelve a pagar).
- Cómo lo hace: parte la locución en trozos de voz, busca dónde suena cada uno en el audio del mp4 (correlación de la forma del volumen) y calcula el desfase. Sin silencios metidos, todos dan 0,00 s. Con `pausa` > 0 los desfases suben a trozos (+0,50, +0,70…), que es lo que se oye como corte.
- Lo que se vio en el V3 original (con pausas 0,5/0,2): en el segundo 6,77 de la locución el motor puso 0,5 s de silencio a 0,1 s de empezar la palabra «Es» → «E… s la Full en beige». Los demás cortes caían 0,06–0,12 s dentro de «Y», «Con», «Para», «Beige», «Pasa».

**Qué palabra dice cada instante** (opcional, para anclar el texto a la palabra exacta): `scripts/palabras.py` con Vosk (instrucciones dentro del script). Los tiempos del calendario (`tiempos_locucion`) coinciden con el sonido real en las frases normales, pero van ~0,1 s tarde al empezar cada escena.

## 2. Vista previa con zona segura y contraste

```bash
python scripts/preview.py ejemplos/layout_6220.py V3     # hoja_V3.jpg + prev_V3_<escena>.jpg + contraste
```

Mira cada cuadro (la hoja trae la zona segura en rojo) y responde, escena por escena:
- ¿Se ve la cama grande? ¿La primera escena la muestra? ¿Alguna foto es un recuadro pequeño?
- ¿Algún texto se sale del rectángulo rojo (salvo guirnalda y fondo)? ¿Alguno toca la cabecera, una pata o la ventana?
- ¿Hay dos textos que se encimen? (apilar con `pila()`).
- ¿Hay alguna forma (círculo, arco, marco) alrededor del producto? Debe ser cero.
- ¿Letras mezcladas con los roles correctos? ¿Azul/amarillo solo en el logo?
- Contraste: `peor` ≥ 4,5 (3 si la letra es muy grande). `<-- REVISAR` = oscurecer el fondo, hornear sombreado o cambiar a crema.

La vista previa pinta el estado FINAL de cada escena. No muestra la animación ni cuándo entra cada pieza; eso se juzga con `ver_escenas` y con las palabras ancladas.

## 3. En el calendario

- `ver_escenas`: una imagen con el cuadro de cada escena ya llena y su segundo. Un cuadro sin texto = id mal copiado.
- `revisar_video` — corregir: texto que no cabe, texto tapado, texto fuera de zona segura. Ignorar (todos los videos publicados los traen): capas transparentes «encimadas» (bokeh y chispas sobre el texto son parallax a propósito), «la escena carga todo arriba y deja la parte de abajo vacía» (el texto va arriba, la cama abajo), la guirnalda fuera de zona.
- `escuchar_video`: informe de sonido con una hoja (voz, música, efectos, espectrograma). Mira: efectos que superen −8 dB frente a la voz, huecos largos sin sonido, fundido de salida. Es medido, no oído: la dueña es quien oye.
- `listar_videos` / `ver_video`: estado, duración y dirección de los mp4.

## 4. Lista final (todo «sí»)

- [ ] Primer cuadro con la cama; el precio entra con la voz.
- [ ] `pantalla` vacía y `pausa` 0 salvo la última escena; subtítulos apagados.
- [ ] `medir_voz.py` → VOZ ENTERA.
- [ ] Hoja de vista previa revisada; contraste sin REVISAR; nada fuera de zona; sin formas.
- [ ] Dirección web, siglas y marcas escritas como suenan en el `habla` («de casa pitiguay punto com», «Yapi»).
- [ ] Cifras con palabras en la voz y «más ITBMS»; ninguna cifra que no salga del ERP o de lo que dijo la dueña.
- [ ] «Costaba» solo con precio anterior comprobado (venta anterior o dato de la dueña).
- [ ] Música de la biblioteca; no repetida entre el par de videos del día.
- [ ] Cierre con logo transparente, WhatsApp, dcasapty.com y horario vigente.
- [ ] Publicación creada **sin programar**; `ver_cola` no la lista.
- [ ] Mensaje corto a la dueña con gasto de voz y preguntas pendientes.
