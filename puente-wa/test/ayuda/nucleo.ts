// Montaje del núcleo del contenedor con el doble de Baileys y el Worker falso: lo comparten las pruebas del
// blindaje (test/nucleo-blindaje.test.ts). NO se toca WhatsApp.
import { vi } from "vitest";
import { crearNucleo } from "../../contenedor/nucleo.mjs";
import { RITMO_POR_DEFECTO } from "../../contenedor/lib/ritmo.mjs";
import { CREDS_VINCULADAS, crearBaileysFalso, crearPuenteFalso, type SockFalso } from "./baileys";

export const QR_CRUDO = "2@QR-CRUDO-DE-PRUEBA,abc,def";

export function montar(
  o: {
    config?: Record<string, unknown>;
    vinculada?: boolean;
    azar?: () => number;
    baileysExtra?: Record<string, unknown>;
    /** Dependencias extra del núcleo (`medidor`, `salir`, `ceder`…). */
    deps?: Record<string, unknown>;
  } = {},
) {
  const baileys = crearBaileysFalso();
  Object.assign(baileys, o.baileysExtra ?? {});
  const puente = crearPuenteFalso();
  if (o.vinculada) puente.kv.set("creds", CREDS_VINCULADAS);
  const log = { log: vi.fn(), error: vi.fn() };
  const qr = { toDataURL: vi.fn(async (t: string) => `data:image/png;base64,${Buffer.from(t).toString("base64")}`) };
  const descargar = vi.fn(async (url: string, op: any) => ({ ok: true, bytes: Buffer.from("BYTES-DEL-ARCHIVO"), mime: op.tipo === "imagen" ? "image/jpeg" : "application/pdf", url }));
  /** `dormir` no espera: solo mueve el reloj virtual del socket vigente. */
  const dormido: number[] = [];
  const dormir = async (ms: number) => {
    dormido.push(ms);
    if (baileys.ultimo) baileys.ultimo.reloj.t += ms;
    await Promise.resolve();
  };
  const alObsoleto = vi.fn();
  const nucleo = crearNucleo({
    baileys,
    puente: puente as any,
    qr,
    logger: {},
    descargar,
    dormir,
    azar: o.azar ?? (() => 0.5),
    log,
    alObsoleto,
    config: { ritmo: RITMO_POR_DEFECTO, hostsPermitidos: [], ...(o.config ?? {}) },
    ...(o.deps ?? {}),
  });
  return {
    baileys,
    puente,
    log,
    qr,
    descargar,
    dormido,
    nucleo,
    alObsoleto,
    get sock(): SockFalso {
      return baileys.ultimo;
    },
    post: (ruta: string, cuerpo: unknown, extra: { frio?: boolean } = {}) =>
      nucleo.manejar({ metodo: "POST", ruta, cuerpo: typeof cuerpo === "string" ? cuerpo : JSON.stringify(cuerpo), ...extra }),
    get: (ruta: string) => nucleo.manejar({ metodo: "GET", ruta }),
    /** Cuánto falta para el próximo intento de reconexión que anunció el núcleo. */
    espera: () => Date.parse(nucleo.estado.proximoIntentoEn!) - Date.now(),
  };
}
export type Montado = ReturnType<typeof montar>;

/** Deja correr las promesas pendientes (solo microtareas: sirve con relojes reales y falsos). */
export const asentar = async () => {
  for (let i = 0; i < 500; i++) await Promise.resolve();
};
