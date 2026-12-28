/** Helpers used by both pages: building elements, colors, drawing and sharing cards. */

export const $ = (id) => document.getElementById(id);

export function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

const INK = '#111111';

/** The outfit's colors as stripes, each as wide as its share. The cover art of every song here. */
export function stripes(palette) {
  const total = palette.reduce((sum, { share }) => sum + share, 0);
  let at = 0;
  const stops = palette.map(({ hex, share }) => {
    const from = at;
    at += (share / total) * 100;
    return `${hex} ${from}% ${at}%`;
  });
  return `linear-gradient(90deg, ${stops.join(', ')})`;
}

/** Some mood tags in the dataset are nouns, which read oddly in a sentence. */
const ADJECTIVES = { action: 'thrilling', dream: 'dreamy', fun: 'playful', party: 'party-ready' };
export const feeling = (word) => ADJECTIVES[word] ?? word;

export const sentence = (words) => words.charAt(0).toUpperCase() + words.slice(1);

const MARGIN = 80;
const DISPLAY = "'Funnel Display', 'Helvetica Neue', Arial, sans-serif";
const TEXT = "'Funnel Sans', 'Helvetica Neue', Arial, sans-serif";

/** Write wrapped text upwards from a baseline, shrinking it to fit. Returns its top edge. */
function writeUp(pen, text, bottom, size, lines, font = `700 {} ${DISPLAY}`) {
  const width = pen.canvas.width - 2 * MARGIN;
  for (let at = size; ; at -= 6) {
    pen.font = font.replace('{}', `${at}px`);
    const rows = [''];
    for (const word of text.split(' ')) {
      const longer = `${rows.at(-1)} ${word}`.trim();
      if (pen.measureText(longer).width <= width) rows[rows.length - 1] = longer;
      else rows.push(word);
    }
    const fits = rows.length <= lines && rows.every((row) => pen.measureText(row).width <= width);
    if (fits || at <= 40) {
      const step = at * 1.06;
      rows.forEach((row, i) => pen.fillText(row, MARGIN, bottom - (rows.length - 1 - i) * step));
      return bottom - rows.length * step;
    }
  }
}

function drawCover(pen, image, x, y, width, height) {
  const scale = Math.max(width / image.width, height / image.height);
  const [w, h] = [width / scale, height / scale];
  // A little above the middle, where the clothes usually are.
  pen.drawImage(image, (image.width - w) / 2, (image.height - h) * 0.35, w, h, x, y, width, height);
}

function drawStripes(pen, palette, x, y, width, height) {
  const total = palette.reduce((sum, { share }) => sum + share, 0);
  let left = x;
  for (const { hex, share } of palette) {
    pen.fillStyle = hex;
    pen.fillRect(left, y, (share / total) * width + 1, height);
    left += (share / total) * width;
  }
}

async function begin(canvas, background) {
  // Canvas text does not wait for web fonts by itself.
  await Promise.allSettled(
    [`700 40px ${DISPLAY}`, `400 40px ${TEXT}`, `600 40px ${TEXT}`].map((font) => document.fonts.load(font)),
  );
  const pen = canvas.getContext('2d');
  pen.fillStyle = background;
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.textBaseline = 'alphabetic';
  return pen;
}

function shorten(pen, text, width) {
  if (pen.measureText(text).width <= width) return text;
  let kept = text;
  while (pen.measureText(`${kept}…`).width > width) kept = kept.slice(0, -1);
  return `${kept.trimEnd()}…`;
}

/** The song as a sticker, slightly crooked like one put on by hand. */
function drawSticker(pen, palette, song, middle) {
  const [height, cover] = [196, 148];
  const room = 640;
  pen.font = `700 50px ${DISPLAY}`;
  const title = shorten(pen, song.title, room);
  const titleWidth = pen.measureText(title).width;
  pen.font = `400 38px ${TEXT}`;
  const artist = shorten(pen, song.artist, room);
  const width = cover + 92 + Math.max(titleWidth, pen.measureText(artist).width);
  pen.save();
  pen.translate(pen.canvas.width / 2, middle);
  pen.rotate((-2 * Math.PI) / 180);
  const [x, y] = [-width / 2, -height / 2];
  pen.fillStyle = '#ffffff';
  pen.beginPath();
  pen.roundRect(x, y, width, height, 18);
  pen.fill();
  drawStripes(pen, palette, x + 24, y + 24, cover, cover);
  pen.fillStyle = INK;
  pen.font = `700 50px ${DISPLAY}`;
  pen.fillText(title, x + cover + 56, y + 90);
  pen.font = `400 38px ${TEXT}`;
  pen.fillText(artist, x + cover + 56, y + 146);
  pen.restore();
}

/** One outfit with its song, in the 9:16 shape of a story. */
export async function drawOutfitCard(canvas, { photo, palette, song }) {
  const image = await createImageBitmap(photo);
  const pen = await begin(canvas, palette[0].hex);
  const [width, height] = [canvas.width, canvas.height];
  if (image.width / image.height < 0.72) {
    drawCover(pen, image, 0, 0, width, height);
  } else {
    // Filling the screen would cut off a sleeve, so wide photos sit on the main color instead.
    const shown = Math.min(1500, (width * image.height) / image.width);
    drawCover(pen, image, 0, (height - shown) / 2, width, shown);
  }
  drawSticker(pen, palette, song, 1430);
}

/** A month of outfits: photos, the colors worn most, the usual mood and the songs. */
export async function drawMonthCard(canvas, { title, photos, palette, line, songs }) {
  const images = await Promise.all(photos.slice(0, 4).map((photo) => createImageBitmap(photo)));
  const pen = await begin(canvas, '#ffffff');
  const columns = images.length > 1 ? 2 : 1;
  const height = 1080 / Math.ceil(images.length / columns);
  images.forEach((image, i) => {
    // An odd last photo takes the full width.
    const wide = i === images.length - 1 && images.length % 2 === 1;
    const width = wide ? canvas.width : canvas.width / columns;
    drawCover(pen, image, wide ? 0 : (i % columns) * width, Math.floor(i / columns) * height, width, height);
  });
  drawStripes(pen, palette, 0, 1080, canvas.width, 56);
  pen.fillStyle = INK;
  writeUp(pen, title, 1280, 92, 1);
  writeUp(pen, line, 1408, 40, 2, `400 {} ${TEXT}`);
  songs.slice(0, 4).forEach((song, i) => {
    pen.font = `600 42px ${TEXT}`;
    pen.fillText(shorten(pen, `${song.title}, ${song.artist}`, canvas.width - 2 * MARGIN), MARGIN, 1530 + i * 72);
  });
  pen.font = `400 34px ${TEXT}`;
  pen.fillText('StyleSound', MARGIN, 1860);
}

/** Open the phone's share sheet with the picture, or download it where there is none. */
export async function sharePicture(canvas, name) {
  const blob = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.92));
  const file = new File([blob], `${name}.jpg`, { type: 'image/jpeg' });
  if (navigator.canShare?.({ files: [file] }) && matchMedia('(pointer: coarse)').matches) {
    // Rejects when the person closes the sheet, which is not an error.
    await navigator.share({ files: [file] }).catch(() => {});
    return;
  }
  const url = URL.createObjectURL(blob);
  element('a', { href: url, download: file.name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
