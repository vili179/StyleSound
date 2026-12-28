/** Saved outfits, kept in this browser's IndexedDB. Nothing here is sent to the server. */

function request(work) {
  return new Promise((resolve, reject) => {
    work.onsuccess = () => resolve(work.result);
    work.onerror = () => reject(work.error);
  });
}

async function outfits(mode) {
  const opening = indexedDB.open('stylesound', 1);
  opening.onupgradeneeded = () =>
    opening.result.createObjectStore('outfits', { keyPath: 'id', autoIncrement: true });
  const database = await request(opening);
  return database.transaction('outfits', mode).objectStore('outfits');
}

/** Store {savedAt, photo, palette, words, song}. The photo is a small JPEG blob. */
export const save = async (outfit) => request((await outfits('readwrite')).add(outfit));
export const remove = async (id) => request((await outfits('readwrite')).delete(id));
/** Newest first. */
export const list = async () => (await request((await outfits('readonly')).getAll())).reverse();
