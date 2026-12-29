import { $, drawOutfitCard, element, feeling, sentence, sharePicture, stripes } from './shared.js';
import { save } from './store.js';
import { artistsIn, forget, linesIn, plain, put, taste } from './taste.js';

const SAMPLES = [
  'black-puffer',
  'white-blazer',
  'red-blazer',
  'orange-jacket',
  'yellow-tracksuit',
  'green-blazer',
  'teal-blazer',
  'blue-suit',
  'purple-dress',
  'pink-fur',
];
const COVER = 'white-blazer';
const KINDS = { top: 'Top', bottom: 'Bottom', full: 'Full length' };

const state = { outfit: null, known: true, genre: null, vibe: null, genres: {}, seed: 0, soft: false, photo: null, url: null, song: null };
let chosen = null;
// Each photo or genre change makes earlier answers stale; only the newest may draw.
let latest = 0;

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (response.ok) return body;
  const detail = typeof body.detail === 'string' ? body.detail : 'Something went wrong. Try again.';
  throw new Error(detail);
}

function showProblem(error) {
  // fetch reports a lost connection as a TypeError with a different text in every browser.
  $('problem').textContent =
    error instanceof TypeError ? "Can't reach the server. Check your connection." : error.message;
  $('problem').hidden = false;
}

function press(group, button) {
  for (const other of group.querySelectorAll('button'))
    other.setAttribute('aria-pressed', String(other === button));
}

/** Search links, because no service lets a site look songs up without an account of its own. */
function elsewhere({ title, artist }) {
  const query = encodeURIComponent(`${title} ${artist}`);
  const places = {
    Spotify: `https://open.spotify.com/search/${query}`,
    'Apple Music': `https://music.apple.com/us/search?term=${query}`,
    'YouTube Music': `https://music.youtube.com/search?q=${query}`,
  };
  return element(
    'p',
    { className: 'elsewhere' },
    'Open in ',
    ...Object.entries(places).map(([textContent, href]) =>
      element('a', { textContent, href, target: '_blank', rel: 'noopener' }),
    ),
  );
}

/** Put the song on the photo, the way it would sit on a story. */
function stick(song) {
  state.song = song;
  $('sticker').querySelector('i').style.background = stripes(state.outfit.palette);
  $('sticker').querySelector('b').textContent = song.title;
  $('sticker').querySelector('span').textContent = song.artist;
  $('sticker').hidden = $('story').hidden = false;
}

/** One tap for "not this artist", where the thought comes up. */
function block({ artist, artists }) {
  const buttons = (artists.length ? artists : [artist]).map((name) => {
    const textContent = `Never play ${name}`;
    const button = element('button', { type: 'button', className: 'link', textContent });
    button.addEventListener('click', () => {
      put('never', name);
      drawTaste();
      loadSongs();
    });
    return button;
  });
  return element('div', { className: 'block' }, ...buttons);
}

function player(song) {
  const story = element('button', { type: 'button', textContent: 'Make a story with this' });
  story.addEventListener('click', openCard);
  if (!song.video) {
    const link = element('a', { href: song.url, target: '_blank', rel: 'noopener' });
    link.textContent = `Listen on Jamendo (CC ${song.license.toUpperCase()})`;
    return element(
      'div',
      { className: 'player' },
      element('p', { className: 'elsewhere' }, link),
      story,
      block(song),
    );
  }
  // YouTube's terms ask for its own player, visible and at least 200 pixels high.
  const frame = element('iframe', {
    src: `https://www.youtube.com/embed/${song.video}?autoplay=1&playsinline=1&rel=0&start=${song.start}`,
    title: `${song.title} on YouTube`,
    allow: 'autoplay; encrypted-media; picture-in-picture',
    allowFullscreen: true,
    referrerPolicy: 'strict-origin-when-cross-origin',
  });
  const { start } = song;
  const from = element('p', {
    className: 'small',
    textContent: `Starts at ${Math.floor(start / 60)}:${String(start % 60).padStart(2, '0')}, a third of the way in. Drag to find your own 15 seconds.`,
  });
  return element('div', { className: 'player' }, frame, from, elsewhere(song), story, block(song));
}

function choose(row, song) {
  const open = row.querySelector('.player');
  for (const other of $('songs').querySelectorAll('.player')) other.remove();
  for (const button of $('songs').querySelectorAll('.song')) button.setAttribute('aria-expanded', 'false');
  stick(song);
  if (open) return;
  row.querySelector('.song').setAttribute('aria-expanded', 'true');
  row.append(player(song));
}

/** The artist or vibe when asked for, the mood, and how the mood differs from the outfit. */
function why({ tags, comparison, vibe, liked }) {
  const asked = [liked.length && `You picked ${liked.join(' and ')}`, vibe].filter(Boolean);
  const mood = asked.map((reason) => `${reason}. `).join('') + sentence(tags.slice(0, 3).map(feeling).join(', '));
  return state.soft || comparison.startsWith('same') ? mood : `${mood} (${comparison.replace(' than your outfit', '')})`;
}

function songRow(song) {
  const button = element(
    'button',
    { type: 'button', className: 'song' },
    element('b', { textContent: song.title }),
    element('span', { textContent: [song.artist, song.year].filter(Boolean).join(', ') }),
    element('span', { className: 'why', textContent: why(song) }),
  );
  button.setAttribute('aria-expanded', 'false');
  const row = element('li', {}, button);
  button.addEventListener('click', () => choose(row, song));
  return row;
}

/** Halfway to the calmest music there is. */
const softer = (arousal) => (arousal - 1) / 2;

async function loadSongs() {
  const ticket = ++latest;
  const { valence } = state.outfit.mood;
  const arousal = state.soft ? softer(state.outfit.mood.arousal) : state.outfit.mood.arousal;
  const query = new URLSearchParams({ valence, arousal, known: state.known, seed: state.seed });
  if (state.genre) query.set('genre', state.genre);
  if (state.vibe) query.set('vibe', state.vibe);
  for (const list of ['more', 'never'])
    for (const name of taste[list]) query.append(list, name);
  try {
    const songs = await api(`api/songs?${query}`);
    if (ticket !== latest) return;
    $('songs').replaceChildren(...songs.map(songRow));
    if (songs.length) stick(songs[0]);
    $('problem').hidden = true;
  } catch (error) {
    if (ticket === latest) showProblem(error);
  }
}

const options = (names) => [
  element('option', { value: '', textContent: 'Any' }),
  ...names.map((name) => element('option', { textContent: name })),
];

function drawGenres() {
  $('genre').replaceChildren(...options(state.genres[state.known ? 'known' : 'independent']));
  $('genre').value = state.genre ?? '';
}

let known = [];

function tasteList(list, title) {
  const names = taste[list].map((name) => {
    const button = element('button', { type: 'button', textContent: name });
    button.setAttribute('aria-label', `Remove ${name}`);
    button.addEventListener('click', () => {
      forget(name);
      drawTaste();
    });
    return button;
  });
  return names.length ? [element('p', {}, element('b', { textContent: title }), ...names)] : [];
}

function drawTaste(note = '') {
  const count = taste.more.length + taste.never.length;
  $('artists').textContent = count ? `Your artists (${count})` : 'Pick or block artists';
  $('taste-note').textContent = note;
  $('lists').replaceChildren(...tasteList('more', 'More of'), ...tasteList('never', 'Never'));
}

async function openTaste() {
  drawTaste();
  $('taste').showModal();
  if (known.length) return;
  try {
    known = await api('api/artists');
    $('known').replaceChildren(...known.map((value) => element('option', { value })));
  } catch {
    drawTaste("Can't load the artists. Check your connection.");
  }
}

function addArtist(list) {
  const typed = plain($('artist').value);
  const name = known.find((artist) => plain(artist) === typed);
  if (!name) {
    drawTaste(typed ? "I don't have that artist yet." : '');
    return;
  }
  put(list, name);
  $('artist').value = '';
  drawTaste();
}

async function readRecap(file) {
  drawTaste('Reading your screenshot. This takes a few seconds.');
  try {
    const found = artistsIn(await linesIn(file), known);
    for (const name of found) put('more', name);
    drawTaste(
      found.length
        ? 'Got these. Tap a name to remove it.'
        : "I don't know any artist in there. You can type them instead.",
    );
  } catch {
    drawTaste("Couldn't read that picture. You can type the names instead.");
  }
}

function drawOutfit() {
  const { palette, garments, accessories, knit, words, mask } = state.outfit;
  $('clothes').src = state.url;
  $('clothes').style.webkitMaskImage = $('clothes').style.maskImage = `url(${mask})`;
  showSeen(false);
  const [first, second] = words.map(feeling);
  $('summary').textContent = sentence(second ? `${first}, a little ${second}` : first);
  const worn = [
    ...garments.map(({ kind, palette: colors }) => [KINDS[kind], colors]),
    ...accessories.map(({ kind, color }) => [sentence(kind), [color]]),
  ];
  $('worn').replaceChildren(
    ...worn.map(([kind, colors]) => {
      const names = [...new Set(colors.filter(({ share }) => share >= 0.16).map(({ name }) => name))];
      const swatch = element('i');
      swatch.style.background = stripes(colors);
      return element(
        'div',
        {},
        element('dt', { textContent: kind }),
        element('dd', {}, swatch, names.join(' and ')),
      );
    }),
  );
  $('soft').hidden = !knit;
  $('soft').setAttribute('aria-pressed', 'false');
  $('outcome').hidden = false;
}

/** Gray out everything but the clothes the model found. */
function showSeen(on) {
  $('photo').classList.toggle('seen', on);
  $('seen').setAttribute('aria-pressed', String(on));
}

async function analyze(blob) {
  const ticket = ++latest;
  if (state.url) URL.revokeObjectURL(state.url);
  const url = URL.createObjectURL(blob);
  Object.assign(state, { url, photo: blob });
  $('full').src = url;
  $('clothes').removeAttribute('src');
  $('photo').classList.remove('seen');
  $('sticker').hidden = $('story').hidden = true;
  $('problem').hidden = true;
  $('outcome').hidden = true;
  $('busy').hidden = false;
  try {
    const form = new FormData();
    form.append('photo', blob, 'photo');
    const outfit = await api('api/outfits', { method: 'POST', body: form });
    if (ticket !== latest) return;
    state.outfit = outfit;
    Object.assign(state, { seed: 0, soft: false });
    drawOutfit();
    await loadSongs();
  } catch (error) {
    if (ticket === latest) showProblem(error);
  } finally {
    // loadSongs took a newer ticket, so compare photos and not tickets.
    if (url === state.url) $('busy').hidden = true;
  }
}

/** A copy small enough to keep dozens of, and turned upright for the canvas. */
async function smaller(blob, side = 1280) {
  const image = await createImageBitmap(blob, { imageOrientation: 'from-image' });
  const scale = Math.min(1, side / Math.max(image.width, image.height));
  const canvas = element('canvas', {
    width: Math.round(image.width * scale),
    height: Math.round(image.height * scale),
  });
  canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.85));
}

async function openCard() {
  const { palette, words } = state.outfit;
  const { id, title, artist, url } = state.song;
  try {
    const photo = await smaller(state.photo);
    chosen = { photo, palette, words, song: { id, title, artist, url } };
    await drawOutfitCard($('canvas'), chosen);
  } catch (error) {
    showProblem(error);
    return;
  }
  $('keep').disabled = false;
  $('keep').textContent = 'Add to saved outfits';
  $('card').showModal();
}

async function useSample(name, button) {
  press($('samples'), button);
  const ticket = ++latest;
  const photo = await (await fetch(`samples/${name}.jpg`)).blob();
  // On a slow connection another photo may have been chosen in the meantime.
  if (ticket === latest) await analyze(photo);
}

for (const name of SAMPLES) {
  const button = element(
    'button',
    { type: 'button', onclick: () => useSample(name, button).catch(showProblem) },
    element('img', { src: `samples/small/${name}.jpg`, alt: name.replace('-', ' ') }),
  );
  $('samples').append(button);
}
$('full').addEventListener('load', ({ target }) =>
  $('photo').style.setProperty('--ratio', target.naturalWidth / target.naturalHeight),
);
$('file').addEventListener('change', ({ target }) => {
  const [file] = target.files;
  if (!file) return;
  press($('samples'), null);
  analyze(file);
  target.value = ''; // Choosing the same file again should run again.
});
for (const button of $('kinds').children) {
  button.addEventListener('click', () => {
    Object.assign(state, { known: button.dataset.known === 'true', genre: null, seed: 0 });
    press($('kinds'), button);
    drawGenres();
    loadSongs();
  });
}
$('soft').addEventListener('click', () => {
  state.soft = !state.soft;
  $('soft').setAttribute('aria-pressed', String(state.soft));
  loadSongs();
});
for (const id of ['vibe', 'genre'])
  $(id).addEventListener('change', ({ target }) => {
    state[id] = target.value || null;
    state.seed = 0;
    loadSongs();
  });
$('artists').addEventListener('click', openTaste);
$('add').addEventListener('submit', (event) => {
  event.preventDefault();
  addArtist(event.submitter?.value === 'never' ? 'never' : 'more');
});
$('recap').addEventListener('change', ({ target }) => {
  if (target.files[0]) readRecap(target.files[0]);
  target.value = '';
});
$('done').addEventListener('click', () => $('taste').close());
$('taste').addEventListener('close', loadSongs);
$('seen').addEventListener('click', () => showSeen(!$('photo').classList.contains('seen')));
$('story').addEventListener('click', openCard);
$('more').addEventListener('click', () => {
  state.seed += 1;
  loadSongs();
});
$('send').addEventListener('click', () => sharePicture($('canvas'), 'stylesound'));
$('close').addEventListener('click', () => $('card').close());
$('keep').addEventListener('click', async () => {
  $('keep').disabled = true;
  try {
    await save({ ...chosen, savedAt: Date.now() });
    $('keep').textContent = 'Added';
  } catch {
    $('kept').textContent = 'This browser does not allow saving. Private windows often block it.';
  }
});

try {
  state.genres = await api('api/genres');
  drawGenres();
  drawTaste();
  $('vibe').replaceChildren(...options(state.genres.vibes));
  if (latest === 0) await useSample(COVER, $('samples').children[SAMPLES.indexOf(COVER)]);
} catch (error) {
  showProblem(error);
}
