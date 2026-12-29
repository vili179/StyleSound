/** The artists someone wants more or none of. Kept in this browser, sent along to pick songs. */

const KEY = 'taste';
const LIMIT = 40; // The same as in api.py.

function read() {
  try {
    const { more = [], never = [] } = JSON.parse(localStorage.getItem(KEY)) ?? {};
    return { more, never };
  } catch {
    return { more: [], never: [] }; // Storage is blocked or was edited by hand.
  }
}

export const taste = read();

function keep() {
  try {
    localStorage.setItem(KEY, JSON.stringify(taste));
  } catch {
    // Private windows may refuse. The lists still work until the page closes.
  }
}

export function forget(artist) {
  taste.more = taste.more.filter((name) => name !== artist);
  taste.never = taste.never.filter((name) => name !== artist);
  keep();
}

/** Put an artist on the "more" or the "never" list, and take them off the other one. */
export function put(list, artist) {
  forget(artist);
  taste[list] = [...taste[list], artist].slice(-LIMIT);
  keep();
}

/** Without accents, case and punctuation, so "beyonce" is Beyoncé. */
export const plain = (text) =>
  text
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^\p{L}\p{N}$]+/gu, ' ')
    .trim();

/** Number of single-letter edits between two short texts. */
function edits(a, b) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++)
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] !== b[j - 1]));
    row = next;
  }
  return row[b.length];
}

/**
 * Find known artists in the text of a screenshot. A name counts only at the start of a line or
 * after its rank, so "Queen" is not found in "Dancing Queen". Long names may have a misread
 * letter or two.
 */
export function artistsIn(lines, known) {
  const found = [];
  for (const line of lines) {
    const words = plain(line)
      .replace(/^(top )?\d{1,2} /, '')
      .split(' ');
    const fits = known.filter((name) => {
      const wanted = plain(name);
      const start = words.slice(0, wanted.split(' ').length).join(' ');
      return wanted && edits(start, wanted) <= Math.floor(wanted.length / 6);
    });
    const best = fits.sort((a, b) => b.length - a.length)[0];
    if (best && !found.includes(best)) found.push(best);
  }
  return found;
}

const TESSERACT = 'https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.esm.min.js';

/** Read the lines of text in a picture. It runs here: the picture never leaves the device. */
export async function linesIn(file) {
  const { default: Tesseract } = await import(TESSERACT);
  const worker = await Tesseract.createWorker('eng');
  try {
    // "Sparse text": a year-end card is a few names spread over a poster, not a page.
    await worker.setParameters({ tessedit_pageseg_mode: '11' });
    const { data } = await worker.recognize(await readable(file));
    return data.text.split('\n').filter((line) => line.trim());
  } finally {
    await worker.terminate();
  }
}

/** Small text is read better when it is enlarged first. */
async function readable(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(3, 1600 / image.width);
  const canvas = document.createElement('canvas');
  canvas.width = image.width * scale;
  canvas.height = image.height * scale;
  canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}
