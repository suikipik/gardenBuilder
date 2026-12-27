/** Accès aux capteurs du téléphone : appareil photo, micro et GPS. */
import type { ObservationPosition } from "./api";

const MAX_SIDE_PX = 2560;
/** Au-delà, la personne a pu marcher : la position ne vaut plus pour ce relevé. */
export const MAX_POSITION_AGE_MS = 60_000;

export function fitWithin(width: number, height: number, max = MAX_SIDE_PX) {
  const ratio = Math.min(1, max / Math.max(width, height));
  return { width: Math.round(width * ratio), height: Math.round(height * ratio) };
}

/** Réduit la photo pour le réseau mobile. L'image redessinée n'a plus ses métadonnées GPS. */
export async function shrinkPhoto(file: Blob): Promise<Blob> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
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
