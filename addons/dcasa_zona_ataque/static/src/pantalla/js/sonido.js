/**
 * El sonido corto cuando un cliente contesta. Se genera con WebAudio (sin archivos) y NO suena solo: el navegador no
 * deja sonar nada hasta que la persona toca la pantalla, y aquí tampoco se intenta antes. Se apaga con el botón de la
 * campana (la elección queda en este navegador).
 */
let contexto = null;

/** ¿Este navegador puede generar sonido? */
export function haySonido() {
    return !!(window.AudioContext || window.webkitAudioContext);
}

/** Dos tonos cortos y suaves («ding-dong» ascendente). Devuelve si pudo sonar. Solo llamar después de un toque. */
export function sonarAviso() {
    try {
        const Contexto = window.AudioContext || window.webkitAudioContext;
        if (!Contexto) {
            return false;
        }
        contexto = contexto || new Contexto();
        if (contexto.state === "suspended") {
            contexto.resume();
        }
        const inicio = contexto.currentTime + 0.02;
        [[880, 0], [1175, 0.16]].forEach(([frecuencia, desfase]) => {
            const onda = contexto.createOscillator();
            const volumen = contexto.createGain();
            onda.type = "sine";
            onda.frequency.value = frecuencia;
            volumen.gain.setValueAtTime(0.0001, inicio + desfase);
            volumen.gain.exponentialRampToValueAtTime(0.12, inicio + desfase + 0.02);
            volumen.gain.exponentialRampToValueAtTime(0.0001, inicio + desfase + 0.22);
            onda.connect(volumen).connect(contexto.destination);
            onda.start(inicio + desfase);
            onda.stop(inicio + desfase + 0.25);
        });
        return true;
    } catch {
        return false;
    }
}
