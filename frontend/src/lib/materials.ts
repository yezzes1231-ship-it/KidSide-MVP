// Teaching material intake is a separate local store. It does not alter the
// existing recording database or the backend's current material matching.
export const materialKinds = ['识字教材', '绘本', '字卡', '其他'] as const;
export type MaterialKind = typeof materialKinds[number];
export type TeachingMaterial = {
  id: string;
  title: string;
  kind: MaterialKind;
  content: string;
  attachment?: File;
  updatedAt: string;
};
let connection: Promise<IDBDatabase> | undefined;
function materialDatabase() {
  connection ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('kidside-teaching-materials', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('materials', { keyPath: 'id' });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => { connection = undefined; reject(request.error); };
  });
  return connection;
}
async function transaction<T>(mode: IDBTransactionMode, operation: (store: IDBObjectStore) => IDBRequest<T>) {
  const db = await materialDatabase();
  return new Promise<T>((resolve, reject) => {
    const tx = db.transaction('materials', mode);
    const request = operation(tx.objectStore('materials'));
    tx.oncomplete = () => resolve(request.result);
    tx.onabort = () => reject(tx.error ?? new Error('本机材料存储失败'));
    tx.onerror = () => reject(tx.error ?? new Error('本机材料存储不可用'));
  });
}
export const materialStorage = {
  all: () => transaction<TeachingMaterial[]>('readonly', store => store.getAll()),
  save: (material: TeachingMaterial) => transaction('readwrite', store => store.put(material)),
  remove: (id: string) => transaction('readwrite', store => store.delete(id)),
};
