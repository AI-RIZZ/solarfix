export interface QueuedReport {
  id: string;
  savedAt: number;
  language: 'en' | 'ms' | 'iba';
  scope?: string;
  scope_detail?: string;
  symptoms?: string;
  weather_usage?: string;
}

export const QUEUE_LIMIT = 5;
export const QUEUE_LIFETIME = 48 * 60 * 60 * 1000;
let database: Promise<IDBDatabase> | undefined;

function requestValue<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function openQueue(): Promise<IDBDatabase> {
  if (!database) {
    const request = indexedDB.open('solarfix-offline', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('reports', { keyPath: 'id' });
    database = requestValue(request).catch(error => { database = undefined; throw error; });
  }
  return database;
}

async function editQueue<T>(edit: (store: IDBObjectStore) => Promise<T>): Promise<T> {
  const db = await openQueue();
  const transaction = db.transaction('reports', 'readwrite');
  const finished = new Promise<void>((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onabort = () => reject(transaction.error);
  });
  const [value] = await Promise.all([edit(transaction.objectStore('reports')), finished]);
  return value;
}

export function queuedReports(now = Date.now()): Promise<{ reports: QueuedReport[]; expired: boolean }> {
  return editQueue(async store => {
    const rows: QueuedReport[] = await requestValue(store.getAll());
    const expired = rows.filter(row => now - row.savedAt >= QUEUE_LIFETIME);
    await Promise.all(expired.map(row => requestValue(store.delete(row.id))));
    return { reports: rows.filter(row => now - row.savedAt < QUEUE_LIFETIME).sort((a, b) => a.savedAt - b.savedAt),
      expired: expired.length > 0 };
  });
}

export function queueReport(report: QueuedReport): Promise<boolean> {
  return editQueue(async store => {
    const rows: QueuedReport[] = await requestValue(store.getAll());
    if (rows.some(row => row.id === report.id)) return true;
    if (rows.length >= QUEUE_LIMIT) return false;
    const { id, savedAt, language, scope, scope_detail, symptoms, weather_usage } = report;
    await requestValue(store.put({ id, savedAt, language, scope, scope_detail, symptoms, weather_usage }));
    return true;
  });
}

export function removeQueuedReport(id: string): Promise<undefined> {
  return editQueue(store => requestValue(store.delete(id)));
}

export async function registerOffline(update: HTMLButtonElement): Promise<void> {
  if (!('serviceWorker' in navigator)) return;
  const registration = await navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' });
  let reloadRequested = false;
  const offerUpdate = () => {
    if (registration.waiting && navigator.serviceWorker.controller) update.hidden = false;
  };
  registration.addEventListener('updatefound', () => {
    registration.installing?.addEventListener('statechange', offerUpdate);
  });
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (reloadRequested) location.reload();
  });
  update.addEventListener('click', () => {
    if (registration.waiting) {
      reloadRequested = true;
      registration.waiting.postMessage('activate-solarfix-update');
    }
  });
  offerUpdate();
}
