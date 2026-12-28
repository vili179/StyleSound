/** Helpers used by both pages: building elements, colours, drawing and sharing cards. */

export const $ = (id) => document.getElementById(id);

export function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

const INK = '#16110d';

export function textOn(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const c = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  // 0.179 is where black and white text have equal WCAG contrast.
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? INK : '#ffffff';
}

/** The liveliest colour that covers a real part of the outfit, for backgrounds. */
export function accent(palette) {
  const vividness = ({ hex }) => {
    const channels = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
    return Math.max(...channels) - Math.min(...channels);
  };
  const large = palette.filter((color) => color.share >= 0.15);
  return [...(large.length ? large : palette)].sort((p, q) => vividness(q) - vividness(p))[0].hex;
}

export const sentence = (words) => words.charAt(0).toUpperCase() + words.slice(1);

const MARGIN = 90;
const FACE = "'Familjen Grotesk', 'Helvetica Neue', Arial, sans-serif";

/** Write wrapped text upwards from a baseline, shrinking it to fit. Returns its top edge. */
function writeUp(pen, text, bottom, size, lines, weight = 700) {
  const width = pen.canvas.width - 2 * MARGIN;
  for (let at = size; ; at -= 6) {
    pen.font = `${weight} ${at}px ${FACE}`;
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

function drawStripes(pen, palette, y, height) {
  let x = 0;
  const total = palette.reduce((sum, color) => sum + color.share, 0);
  for (const color of palette) {
    const width = (color.share / total) * pen.canvas.width;
    pen.fillStyle = color.hex;
    pen.fillRect(x, y, width + 1, height);
    x += width;
  }
}

async function begin(canvas, background) {
  // Canvas text does not wait for web fonts by itself.
  await Promise.allSettled([700, 400].map((weight) => document.fonts.load(`${weight} 40px ${FACE}`)));
  const pen = canvas.getContext('2d');
  pen.fillStyle = background;
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.textBaseline = 'alphabetic';
  return pen;
}

/** One outfit with its song, in the 9:16 shape of a story. */
export async function drawOutfitCard(canvas, { photo, palette, words, song }) {
  const background = accent(palette);
  const pen = await begin(canvas, background);
  const image = await createImageBitmap(photo);
  drawCover(pen, image, 0, 0, canvas.width, 1330);
  drawStripes(pen, palette, 1330, 64);
  pen.fillStyle = textOn(background);
  const top = writeUp(pen, song.artist, 1756, 52, 1, 400);
  writeUp(pen, song.title, top - 18, 104, 2);
  pen.font = `400 38px ${FACE}`;
  pen.fillText(`${sentence(words.join(' and '))}. Matched by StyleSound`, MARGIN, 1850);
}

/** A month of outfits: photos, the colours worn most, the usual mood and the songs. */
export async function drawMonthCard(canvas, { title, photos, palette, line, songs }) {
  const background = accent(palette);
  const pen = await begin(canvas, background);
  const images = await Promise.all(photos.slice(0, 4).map((photo) => createImageBitmap(photo)));
  const columns = images.length > 1 ? 2 : 1;
  const rows = Math.ceil(images.length / columns);
  images.forEach((image, i) => {
    // An odd last photo takes the full width.
    const wide = i === images.length - 1 && images.length % 2 === 1;
    const width = wide ? canvas.width : canvas.width / columns;
    const x = wide ? 0 : (i % columns) * width;
    drawCover(pen, image, x, Math.floor(i / columns) * (1000 / rows), width, 1000 / rows);
  });
  drawStripes(pen, palette, 1000, 72);
  pen.fillStyle = textOn(background);
  writeUp(pen, title, 1210, 104, 1);
  writeUp(pen, line, 1370, 52, 2, 400);
  songs.slice(0, 4).forEach((song, i) => {
    const y = 1500 + i * 84;
    pen.font = `700 48px ${FACE}`;
    let name = `${song.title}, ${song.artist}`;
    while (pen.measureText(name).width > canvas.width - 2 * MARGIN) name = `${name.slice(0, -2)}…`;
    pen.fillText(name, MARGIN, y);
  });
  pen.font = `400 38px ${FACE}`;
  pen.fillText('Made with StyleSound', MARGIN, 1850);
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
