/** Accès aux capteurs du téléphone : appareil photo, micro et GPS. */
import type { ObservationPosition } from "./api";
import { wholeDegrees } from "./geometry";

const MAX_SIDE_PX = 2560;
/** Au-delà, la personne a pu marcher : la position ne vaut plus pour ce relevé. */
export const MAX_POSITION_AGE_MS = 60_000;

export function fitWithin(width: number, height: number, max = MAX_SIDE_PX) {
  const ratio = Math.min(1, max / Math.max(width, height));
  return { width: Math.round(width * ratio), height: Math.round(height * ratio) };
}

/** Réduit la photo pour le réseau mobile. L'image redessinée n'a plus ses métadonnées GPS. */
export async function shrinkPhoto(file: Blob): Promise<Blob> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => {
    throw new Error("Photo illisible.");
  });
  const canvas = document.createElement("canvas");
  Object.assign(canvas, fitWithin(bitmap.width, bitmap.height));
  canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Photo illisible."))),
      "image/jpeg",
      0.85,
    ),
  );
}

/** Direction GPS (GPSImgDirection) des métadonnées EXIF d'un JPEG. Une lecture hors limites lève. */
function exifDirection(view: DataView): number | undefined {
  if (view.getUint16(0) !== 0xffd8) return;
  let segment = 2;
  // Les métadonnées précèdent l'image, qui commence à 0xffda.
  while (view.getUint16(segment) !== 0xffda) {
    const isExif = view.getUint16(segment) === 0xffe1 && view.getUint32(segment + 4) === 0x45786966;
    if (isExif) break;
    if (view.getUint8(segment) !== 0xff) return;
    segment += 2 + view.getUint16(segment + 2);
  }
  if (view.getUint16(segment) === 0xffda) return;

  const start = segment + 10;
  const little = view.getUint16(start) === 0x4949;
  /** Valeur, ou adresse de la valeur, d'une étiquette. */
  const find = (directory: number, tag: number) => {
    const count = view.getUint16(directory, little);
    for (let entry = directory + 2; entry < directory + 2 + 12 * count; entry += 12) {
      if (view.getUint16(entry, little) === tag) return start + view.getUint32(entry + 8, little);
    }
  };
  const gps = find(start + view.getUint32(start + 4, little), 0x8825);
  const direction = gps && find(gps, 0x11);
  if (!direction) return;
  return view.getUint32(direction, little) / view.getUint32(direction + 4, little);
}

/** Direction de la prise de vue, à lire avant `shrinkPhoto` ; null si la photo ne la donne pas. */
export async function readAzimuth(file: Blob): Promise<number | null> {
  try {
    const azimuth = exifDirection(new DataView(await file.slice(0, 256 * 1024).arrayBuffer()));
    return azimuth !== undefined && Number.isFinite(azimuth) ? wholeDegrees(azimuth) : null;
  } catch {
    return null;
  }
}

/** Direction horizontale, en vecteur (est, nord), visée par le dos du téléphone. */
function heading({ alpha, beta, gamma }: DeviceOrientationEvent): [number, number] | undefined {
  if (alpha === null || beta === null || gamma === null) return;
  const [a, b, c] = [alpha, beta, gamma].map((angle) => (angle * Math.PI) / 180) as [
    number,
    number,
    number,
  ];
  const east = -Math.cos(a) * Math.sin(c) - Math.sin(a) * Math.sin(b) * Math.cos(c);
  const north = -Math.sin(a) * Math.sin(c) + Math.cos(a) * Math.sin(b) * Math.cos(c);
  const length = Math.hypot(east, north);
  // Téléphone presque à plat : son dos vise le sol, on prend le haut de l'écran.
  if (length < 0.5) return [-Math.sin(a), Math.cos(a)];
  return [east / length, north / length];
}

/** Boussole du téléphone, en moyenne sur une seconde. */
export function measureHeading(signal: AbortSignal): Promise<number> {
  return new Promise((resolve, reject) => {
    let [east, north] = [0, 0];
    let timer: ReturnType<typeof setTimeout> | undefined;
    const finish = (settle: () => void) => {
      window.removeEventListener("deviceorientationabsolute", listen);
      clearTimeout(timer);
      clearTimeout(limit);
      settle();
    };
    const listen = (event: Event) => {
      const reading = heading(event as DeviceOrientationEvent);
      if (!reading) return;
      east += reading[0];
      north += reading[1];
      timer ??= setTimeout(
        () => finish(() => resolve(wholeDegrees((Math.atan2(east, north) * 180) / Math.PI))),
        1000,
      );
    };
    const limit = setTimeout(
      () => finish(() => reject(new Error("Boussole indisponible. Tournez l'aiguille au doigt."))),
      3000,
    );
    window.addEventListener("deviceorientationabsolute", listen);
    signal.addEventListener("abort", () => finish(() => reject(new Error("Mesure arrêtée."))));
  });
}

type Fix = Pick<GeolocationPosition, "timestamp"> & {
  coords: Pick<GeolocationCoordinates, "latitude" | "longitude" | "accuracy">;
};

/** Position à joindre, ou null si la dernière mesure est trop ancienne. */
export function toPosition(fix: Fix | null, now: number): ObservationPosition | null {
  if (!fix || now - fix.timestamp > MAX_POSITION_AGE_MS) return null;
  return {
    latitude_deg: fix.coords.latitude,
    longitude_deg: fix.coords.longitude,
    accuracy_m: fix.coords.accuracy,
    measured_at: new Date(fix.timestamp).toISOString(),
  };
}

export const positionErrorMessage = (code: number) =>
  code === 1
    ? "Position refusée. Autorisez-la dans les réglages du site."
    : "Position introuvable pour l'instant.";

const SAMPLING_MS = 6000;

/** Moyenne pondérée : une mesure deux fois plus précise compte quatre fois plus. */
export function averageFixes(fixes: Fix[]): ObservationPosition {
  const weights = fixes.map(({ coords }) => 1 / Math.max(coords.accuracy, 1) ** 2);
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  const mean = (key: "latitude" | "longitude" | "accuracy") =>
    fixes.reduce((sum, { coords }, i) => sum + coords[key] * weights[i]!, 0) / total;
  return {
    latitude_deg: mean("latitude"),
    longitude_deg: mean("longitude"),
    // L'erreur du GPS varie lentement : quelques secondes de moyenne la réduisent peu.
    accuracy_m: mean("accuracy"),
    measured_at: new Date(fixes.at(-1)!.timestamp).toISOString(),
  };
}

/** Mesure pendant quelques secondes à partir de la première position reçue. */
export function measurePosition(signal: AbortSignal): Promise<ObservationPosition> {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject(new Error("Ce téléphone ne donne pas sa position."));
      return;
    }
    const fixes: Fix[] = [];
    let timer: ReturnType<typeof setTimeout> | undefined;
    const finish = (settle: () => void) => {
      navigator.geolocation.clearWatch(watch);
      clearTimeout(timer);
      settle();
    };
    const watch = navigator.geolocation.watchPosition(
      (fix) => {
        fixes.push(fix);
        timer ??= setTimeout(() => finish(() => resolve(averageFixes(fixes))), SAMPLING_MS);
      },
      ({ code }) => {
        // Une coupure passagère ne perd pas les mesures déjà reçues.
        if (!fixes.length) finish(() => reject(new Error(positionErrorMessage(code))));
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20_000 },
    );
    signal.addEventListener("abort", () => finish(() => reject(new Error("Mesure arrêtée."))));
  });
}

export interface Recording {
  stop: () => Promise<Blob>;
}

export async function startRecording(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, noiseSuppression: true },
  });
  const chunks: Blob[] = [];
  const recorder = new MediaRecorder(stream, { audioBitsPerSecond: 32_000 });
  recorder.ondataavailable = (event) => chunks.push(event.data);
  // Aussi quand Android coupe le micro : le début du mémo n'est pas perdu.
  const stopped = new Promise<Blob>((resolve) => {
    recorder.onstop = () => {
      for (const track of stream.getTracks()) track.stop();
      resolve(new Blob(chunks, { type: recorder.mimeType }));
    };
  });
  recorder.start(1000);
  return {
    stop: () => {
      if (recorder.state !== "inactive") recorder.stop();
      return stopped;
    },
  };
}
