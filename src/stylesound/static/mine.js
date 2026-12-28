import { $, drawMonthCard, element, sharePicture } from './shared.js';
import { list, remove } from './store.js';

const MONTH = new Intl.DateTimeFormat('en', { month: 'long', year: 'numeric' });
const DAY = new Intl.DateTimeFormat('en', { weekday: 'short', month: 'short', day: 'numeric' });

let cardName = 'stylesound';

/** Most frequent first; ties keep the order of appearance. */
function ranked(items) {
  const counts = new Map();
  for (const item of items) counts.set(item, (counts.get(item) ?? 0) + 1);
  return [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a));
}

/** Add up how much of each named colour was worn. The shade shown is the one worn most. */
function monthPalette(outfits) {
  const colors = new Map();
  for (const { palette } of outfits) {
    for (const { name, hex, share } of palette) {
      const color = colors.get(name) ?? { name, share: 0, largest: 0 };
      color.share += share / outfits.length;
      if (share > color.largest) Object.assign(color, { hex, largest: share });
      colors.set(name, color);
    }
  }
  return [...colors.values()].sort((a, b) => b.share - a.share).slice(0, 6);
}

function summarize(outfits) {
  const palette = monthPalette(outfits);
  const top = palette.slice(0, 2).map((color) => color.name);
  const [mood] = ranked(outfits.flatMap((outfit) => outfit.words));
  const count = outfits.length === 1 ? '1 outfit' : `${outfits.length} outfits`;
  return { palette, line: `${count}, mostly ${top.join(' and ')}. The mood was ${mood}.` };
}

function outfitTile(outfit) {
  const url = URL.createObjectURL(outfit.photo);
  const photo = element('img', { src: url, alt: `Outfit from ${DAY.format(outfit.savedAt)}` });
  photo.onload = () => URL.revokeObjectURL(url);
  const removeButton = element('button', { type: 'button', textContent: 'Remove' });
  removeButton.addEventListener('click', async () => {
    // Two taps, because there is no copy anywhere else.
    if (removeButton.dataset.sure) {
      await remove(outfit.id);
      await draw();
      return;
    }
    removeButton.dataset.sure = 'yes';
    removeButton.textContent = 'Tap again to remove';
  });
  return element(
    'li',
    {},
    photo,
    element('a', { href: outfit.song.url, target: '_blank', textContent: outfit.song.title }),
    element('span', { textContent: outfit.song.artist }),
    element('span', { textContent: DAY.format(outfit.savedAt) }),
    removeButton,
  );
}

function monthSection(title, outfits) {
  const { palette, line } = summarize(outfits);
  const bar = element(
    'div',
    { className: 'bar' },
    ...palette.map((color) => {
      const block = element('span', { title: color.name });
      block.style.cssText = `flex:${color.share};background:${color.hex}`;
      return block;
    }),
  );
  const share = element('button', { type: 'button', textContent: 'Make a card of this month' });
  share.addEventListener('click', async () => {
    const songs = [...new Map(outfits.map(({ song }) => [song.id, song])).values()];
    cardName = `stylesound ${title}`.toLowerCase().replaceAll(' ', '-');
    await drawMonthCard($('canvas'), {
      title,
      photos: outfits.map((outfit) => outfit.photo),
      palette,
      line,
      songs,
    });
    $('card').showModal();
  });
  return element(
    'section',
    {},
    element('h2', { textContent: title }),
    element('p', { textContent: line }),
    bar,
    share,
    element('ul', { className: 'outfits' }, ...outfits.map(outfitTile)),
  );
}

async function draw() {
  const saved = await list();
  const months = new Map();
  for (const outfit of saved) {
    const title = MONTH.format(outfit.savedAt);
    months.set(title, [...(months.get(title) ?? []), outfit]);
  }
  $('empty').hidden = saved.length > 0;
  $('months').replaceChildren(...[...months].map(([title, outfits]) => monthSection(title, outfits)));
}

$('send').addEventListener('click', () => sharePicture($('canvas'), cardName));
$('close').addEventListener('click', () => $('card').close());
draw().catch(() => {
  $('empty').textContent = 'This browser does not allow saving here. Private windows often block it.';
  $('empty').hidden = false;
});
