/** Relevés gardés dans le téléphone (IndexedDB) jusqu'à ce que le Mac confirme leur réception. */
import {
  ApiError,
  type ObservationDirection,
  type ObservationInput,
  sendObservation,
} from "./api";

export interface Draft {
  photos: Blob[];
  /** Direction lue dans chaque photo ; absent des brouillons plus anciens. */
  azimuths?: (number | null)[];
  /** Pour chaque photo, vrai si elle vient de la galerie ; absent des brouillons plus anciens. */
  gallery?: boolean[];
  /** Joindre la position malgré une photo de la galerie, peut-être prise ailleurs. */
  joinPosition?: boolean;
  /** Direction réglée par l'utilisateur ; elle passe avant celle des photos. */
  direction?: ObservationDirection | null;
  /** Telle que saisie, en mètres. */
  distance?: string;
  audio: Blob | null;
  note: string;
}

export interface QueuedObservation extends Draft {
  id: string;
  projectId: string;
  observation: ObservationInput;
  /** Raison du dernier refus par l'API. */
  error?: string;
}

const QUEUE = "queue";
const DRAFTS = "drafts";

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("garden-survey", 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(QUEUE, { keyPath: "id" });
      request.result.createObjectStore(DRAFTS);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function run<T>(
  stores: string[],
  mode: IDBTransactionMode,
  action: (transaction: IDBTransaction) => IDBRequest<T>,
): Promise<T> {
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(stores, mode);
      const request = action(transaction);
      // Attendre la fin de la transaction : avant, rien n'est garanti sur le disque.
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

export const loadDraft = (projectId: string) =>
  run<Draft | undefined>([DRAFTS], "readonly", (t) => t.objectStore(DRAFTS).get(projectId));

export const saveDraft = (projectId: string, draft: Draft) =>
  run([DRAFTS], "readwrite", (t) => t.objectStore(DRAFTS).put(draft, projectId));

/** Met en file et efface le brouillon d'un seul coup. */
export const enqueue = (item: QueuedObservation) =>
  run([QUEUE, DRAFTS], "readwrite", (t) => {
    t.objectStore(DRAFTS).delete(item.projectId);
    return t.objectStore(QUEUE).put(item);
  });

export const listQueue = () =>
  run<QueuedObservation[]>([QUEUE], "readonly", (t) => t.objectStore(QUEUE).getAll());

export const removeQueued = (id: string) =>
  run([QUEUE], "readwrite", (t) => t.objectStore(QUEUE).delete(id));

const updateQueued = (item: QueuedObservation) =>
  run([QUEUE], "readwrite", (t) => t.objectStore(QUEUE).put(item));

export interface QueueAccess {
  list: () => Promise<QueuedObservation[]>;
  send: (item: QueuedObservation) => Promise<unknown>;
  remove: (id: string) => Promise<unknown>;
  update: (item: QueuedObservation) => Promise<unknown>;
}

const access: QueueAccess = {
  list: listQueue,
  send: (item) =>
    sendObservation(item.projectId, item.id, item.observation, item.photos, item.audio),
  remove: removeQueued,
  update: updateQueued,
};

/** Refus propre à ce relevé : le renvoyer tel quel ne changera rien, et les autres peuvent passer. */
const isRejected = (error: unknown): error is ApiError =>
  error instanceof ApiError && [404, 409, 413, 422].includes(error.status);

/** Envoie les relevés dans l'ordre. Un relevé n'est effacé du téléphone qu'une fois reçu. */
export async function flushQueue(queue: QueueAccess = access): Promise<number> {
  let sent = 0;
  const items = await queue.list();
  items.sort((a, b) => a.observation.captured_at.localeCompare(b.observation.captured_at));
  for (const item of items) {
    try {
      await queue.send(item);
    } catch (error) {
      if (!isRejected(error)) throw error;
      await queue.update({ ...item, error: error.message });
      continue;
    }
    await queue.remove(item.id);
    sent += 1;
  }
  return sent;
}
