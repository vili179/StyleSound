/** Helpers used by both pages: building elements, colours, drawing and sharing cards. */

export const $ = (id) => document.getElementById(id);

export function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

const INK = '#14121a';
const GROUND = '#f7f7f9';

function hueAndColorfulness(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16) / 255);
  const high = Math.max(r, g, b);
  const range = high - Math.min(r, g, b);
  if (range === 0) return [0, 0];
  let sector = (r - g) / range + 4;
  if (high === r) sector = ((g - b) / range + 6) % 6;
  else if (high === g) sector = (b - r) / range + 2;
  return [sector * 60, range];
}

/** Three colours of light for an outfit: its own hues, as clear as if they shone through glass. */
export function lights(palette) {
  const hues = [];
  for (const { hex, share } of palette) {
    const [hue, colorfulness] = hueAndColorfulness(hex);
    const apart = hues.every((h) => Math.abs(((h - hue + 540) % 360) - 180) > 25);
    if (colorfulness > 0.14 && share >= 0.04 && apart) hues.push(hue);
  }
  // Black, white and grey have no hue to shine with, so they get the light of a prism.
  if (hues.length === 0) hues.push(196, 334, 41);
  while (hues.length < 3) hues.push(hues[0] + (hues.length === 1 ? 42 : -48));
  return hues.slice(0, 3).map((hue) => `hsl(${Math.round(hue + 360) % 360} 96% 66%)`);
}

export function light(palette) {
  lights(palette).forEach((color, i) =>
    document.documentElement.style.setProperty(`--light-${i + 1}`, color),
  );
}

/** Overlapping drops of colour, each as large as its share of the clothes. */
export function drops(palette) {
  const row = element('span', { className: 'drops' });
  for (const { hex, name, share } of palette) {
    const drop = element('i', { title: name });
    drop.style.cssText = `--size:${dropSize(share)};background-color:${hex}`;
    row.append(drop);
  }
  return row;
}

/** Between 0.45 and 1. The square root keeps the area, not the width, true to the share. */
const dropSize = (share) => 0.45 + 0.55 * Math.sqrt(Math.min(1, share));

/** Some mood tags in the dataset are nouns, which read oddly in a sentence. */
const ADJECTIVES = { action: 'thrilling', dream: 'dreamy', fun: 'playful', party: 'party-ready' };
export const feeling = (word) => ADJECTIVES[word] ?? word;

export const sentence = (words) => words.charAt(0).toUpperCase() + words.slice(1);

const MARGIN = 120;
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

function drawDrops(pen, palette, middle, size) {
  let x = MARGIN;
  for (const { hex, share } of palette) {
    const radius = (size * dropSize(share)) / 2;
    pen.beginPath();
    pen.arc(x + radius, middle, radius, 0, 2 * Math.PI);
    pen.fillStyle = hex;
    pen.fill();
    pen.lineWidth = 5;
    pen.strokeStyle = 'rgb(255 255 255 / 0.9)';
    pen.stroke();
    x += radius * 1.55;
  }
}

function clipRound(pen, x, y, width, height, radius) {
  pen.beginPath();
  pen.roundRect(x, y, width, height, radius);
  pen.clip();
}

/** A pane that blurs what is already drawn. Safari has no canvas filter, so shrink and enlarge. */
function drawGlass(pen, x, y, width, height, radius) {
  const small = element('canvas', { width: Math.ceil(width / 60), height: Math.ceil(height / 60) });
  small.getContext('2d').drawImage(pen.canvas, x, y, width, height, 0, 0, small.width, small.height);
  pen.save();
  pen.shadowColor = 'rgb(40 20 80 / 0.22)';
  pen.shadowBlur = 70;
  pen.shadowOffsetY = 26;
  pen.fillStyle = '#fff';
  pen.beginPath();
  pen.roundRect(x, y, width, height, radius);
  pen.fill();
  pen.restore();
  pen.save();
  clipRound(pen, x, y, width, height, radius);
  pen.imageSmoothingQuality = 'high';
  pen.drawImage(small, x, y, width, height);
  pen.fillStyle = 'rgb(255 255 255 / 0.66)';
  pen.fillRect(x, y, width, height);
  pen.restore();
  pen.lineWidth = 3;
  pen.strokeStyle = 'rgb(255 255 255 / 0.85)';
  pen.beginPath();
  pen.roundRect(x, y, width, height, radius);
  pen.stroke();
}

/** Lay the ground and shine the outfit's light on it. */
async function begin(canvas, palette) {
  // Canvas text does not wait for web fonts by itself.
  await Promise.allSettled(
    [`700 40px ${DISPLAY}`, `400 40px ${TEXT}`, `600 40px ${TEXT}`].map((font) => document.fonts.load(font)),
  );
  const pen = canvas.getContext('2d');
  pen.fillStyle = GROUND;
  pen.fillRect(0, 0, canvas.width, canvas.height);
  const places = [
    [60, 260],
    [1040, 1000],
    [120, 1800],
  ];
  lights(palette).forEach((color, i) => {
    const glow = pen.createRadialGradient(...places[i], 0, ...places[i], 1050);
    glow.addColorStop(0, color);
    glow.addColorStop(1, color.replace(')', ' / 0)'));
    pen.fillStyle = glow;
    pen.fillRect(0, 0, canvas.width, canvas.height);
  });
  pen.textBaseline = 'alphabetic';
  return pen;
}

function drawPhoto(pen, image, x, y, width, height, radius) {
  pen.save();
  clipRound(pen, x, y, width, height, radius);
  drawCover(pen, image, x, y, width, height);
  pen.restore();
}

/** One outfit with its song, in the 9:16 shape of a story. */
export async function drawOutfitCard(canvas, { photo, palette, words, song }) {
  const pen = await begin(canvas, palette);
  drawPhoto(pen, await createImageBitmap(photo), 60, 60, 960, 1420, 72);
  drawGlass(pen, 60, 1310, 960, 470, 72);
  drawDrops(pen, palette, 1402, 92);
  pen.fillStyle = INK;
  const top = writeUp(pen, song.artist, 1720, 46, 1, `400 {} ${TEXT}`);
  writeUp(pen, song.title, top - 18, 100, 2);
  pen.font = `600 36px ${TEXT}`;
  pen.fillText(sentence(words.map(feeling).join(' and ')), 72, 1856);
  const name = 'StyleSound';
  pen.fillText(name, canvas.width - 72 - pen.measureText(name).width, 1856);
}

/** A month of outfits: photos, the colours worn most, the usual mood and the songs. */
export async function drawMonthCard(canvas, { title, photos, palette, line, songs }) {
  const pen = await begin(canvas, palette);
  const images = await Promise.all(photos.slice(0, 4).map((photo) => createImageBitmap(photo)));
  const gap = 20;
  const columns = images.length > 1 ? 2 : 1;
  const rows = Math.ceil(images.length / columns);
  const height = (1040 - gap * (rows - 1)) / rows;
  images.forEach((image, i) => {
    // An odd last photo takes the full width.
    const wide = i === images.length - 1 && images.length % 2 === 1;
    const width = wide ? 960 : (960 - gap) / 2;
    const x = 60 + (wide ? 0 : (i % columns) * (width + gap));
    drawPhoto(pen, image, x, 60 + Math.floor(i / columns) * (height + gap), width, height, 56);
  });
  drawGlass(pen, 60, 1010, 960, 780, 72);
  drawDrops(pen, palette, 1102, 92);
  pen.fillStyle = INK;
  writeUp(pen, title, 1264, 100, 1);
  writeUp(pen, line, 1396, 42, 2, `400 {} ${TEXT}`);
  songs.slice(0, 4).forEach((song, i) => {
    pen.font = `600 42px ${TEXT}`;
    let name = `${song.title}, ${song.artist}`;
    while (pen.measureText(name).width > canvas.width - 2 * MARGIN) name = `${name.slice(0, -2)}…`;
    pen.fillText(name, MARGIN, 1496 + i * 76);
  });
  pen.font = `600 36px ${TEXT}`;
  pen.fillText('StyleSound', 72, 1856);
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
