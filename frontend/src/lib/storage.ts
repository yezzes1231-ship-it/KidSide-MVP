import type { Activity, Capture } from '../types';

const DB_NAME = 'zizai-local-frontend-v1';
let connection: Promise<IDBDatabase> | undefined;

export class RevisionConflictError extends Error {
  latest: Activity;
  constructor(latest: Activity) { super('这份草稿已在另一页面更新，请重新核对后再保存。'); this.latest = latest; }
}

function database() {
  connection ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore('activities', { keyPath: 'id' });
      request.result.createObjectStore('captures', { keyPath: 'id' });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { connection = undefined; reject(request.error); };
  });
  return connection;
}

async function transaction<T>(store: string, mode: IDBTransactionMode, operation: (objectStore: IDBObjectStore) => IDBRequest<T>) {
  const db = await database();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction(store, mode);
    const request = operation(tx.objectStore(store));
    // A successful request alone does not guarantee the transaction was committed.
    tx.oncomplete = () => resolve(request.result);
    tx.onabort = () => reject(tx.error ?? new Error('本机存储写入失败'));
    tx.onerror = () => reject(tx.error ?? new Error('本机存储不可用'));
  });
}

export const storage = {
  activities: () => transaction<Activity[]>('activities', 'readonly', store => store.getAll()),
  saveActivity: (activity: Activity) => transaction('activities', 'readwrite', store => store.put(activity)),
  saveDraft: async (activity: Activity, expectedRevision: number) => {
    const db = await database();
    return new Promise<void>((resolve, reject) => {
      const tx = db.transaction('activities', 'readwrite');
      const store = tx.objectStore('activities');
      const get = store.get(activity.id);
      let conflict: RevisionConflictError | undefined;
      get.onsuccess = () => {
        const latest = get.result as Activity | undefined;
        if (latest && latest.revision !== expectedRevision) { conflict = new RevisionConflictError(latest); tx.abort(); return; }
        store.put(activity);
      };
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(conflict ?? tx.error ?? new Error('本机存储写入失败'));
      tx.onerror = () => reject(tx.error ?? new Error('本机存储不可用'));
    });
  },
  captures: () => transaction<Capture[]>('captures', 'readonly', store => store.getAll()),
  saveCapture: (capture: Capture) => transaction('captures', 'readwrite', store => store.put(capture)),
  completeCapture: (id: string) => transaction('captures', 'readwrite', store => store.delete(id)),
};
