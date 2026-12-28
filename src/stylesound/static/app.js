import { $, accent, drawOutfitCard, element, sentence, sharePicture, textOn } from './shared.js';
import { save } from './store.js';

const SAMPLES = ['orange-jacket', 'burgundy-sweater', 'velvet-skirt', 'red-coat'];
const KINDS = { top: 'Top', bottom: 'Bottom', full: 'Full length' };

const state = { outfit: null, known: true, genre: null, genres: {}, seed: 0, soft: false, photo: null, url: null };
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

function openPlayer(row, song) {
  const open = row.querySelector('.player');
  for (const player of $('songs').querySelectorAll('.player')) player.remove();
  for (const button of $('songs').querySelectorAll('.play'))
    button.setAttribute('aria-expanded', 'false');
  if (open) return;
  row.querySelector('.play').setAttribute('aria-expanded', 'true');
  // YouTube's terms ask for its own player, visible and at least 200 pixels high.
  const frame = element('iframe', {
    src: `https://www.youtube.com/embed/${song.video}?autoplay=1&playsinline=1&rel=0`,
    title: `${song.title} on YouTube`,
    allow: 'autoplay; encrypted-media; picture-in-picture',
    allowFullscreen: true,
    referrerPolicy: 'strict-origin-when-cross-origin',
  });
  row.append(element('div', { className: 'player' }, frame, elsewhere(song)));
}

function songRow(song) {
  const about = element(
    'span',
    { className: 'about' },
    element('b', { textContent: song.title }),
    element('span', { textContent: [song.artist, song.year].filter(Boolean).join(', ') }),
    element('span', {
      className: 'why',
      textContent: sentence(song.tags.slice(0, 3).join(', ')) + (state.soft ? '' : `: ${song.comparison}`),
    }),
  );
  const use = element('button', { type: 'button', className: 'use', textContent: 'Use this' });
  use.setAttribute('aria-label', `Use ${song.title} for a story card`);
  use.addEventListener('click', () => openCard(song));
  const row = element('li');
  if (song.video) {
    const play = element('button', { type: 'button', className: 'play' }, about);
    play.setAttribute('aria-expanded', 'false');
    play.addEventListener('click', () => openPlayer(row, song));
    row.append(play, use);
  } else {
    about.append(
      element('span', { textContent: `CC ${song.license.toUpperCase()}, plays on Jamendo` }),
    );
    row.append(
      element('a', { className: 'play', href: song.url, target: '_blank', rel: 'noopener' }, about),
      use,
    );
  }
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
  try {
    const songs = await api(`api/songs?${query}`);
    if (ticket !== latest) return;
    $('songs').replaceChildren(...songs.map(songRow));
    $('problem').hidden = true;
  } catch (error) {
    if (ticket === latest) showProblem(error);
  }
}

function drawGenres() {
  $('genres').replaceChildren(
    ...['Any genre', ...state.genres[state.known ? 'known' : 'independent']].map((name, i) => {
      const button = element('button', { type: 'button', textContent: name });
      const genre = i === 0 ? null : name;
      button.setAttribute('aria-pressed', String(genre === state.genre));
      button.addEventListener('click', () => {
        state.genre = genre;
        press($('genres'), button);
        loadSongs();
      });
      return button;
    }),
  );
}

function drawOutfit() {
  const { palette, garments, words, mask } = state.outfit;
  const background = accent(palette);
  document.documentElement.style.setProperty('--main', background);
  document.documentElement.style.setProperty('--on-main', textOn(background));
  $('clothes').src = state.url;
  $('clothes').style.webkitMaskImage = $('clothes').style.maskImage = `url(${mask})`;
  $('photo').classList.add('found');
  $('summary').textContent = `Mostly ${palette[0].name}. Sounds ${words.join(' and ')}.`;
  $('garments').replaceChildren(
    ...garments.map(({ kind, palette: colors }) => {
      const bar = element(
        'div',
        { className: 'bar' },
        ...colors.map((color) => {
          const block = element('span', {
            title: `${color.name}, ${Math.round(color.share * 100)}%`,
            textContent: color.share >= 0.16 ? color.name : '',
          });
          block.style.cssText = `flex:${color.share};background:${color.hex};color:${textOn(color.hex)}`;
          return block;
        }),
      );
      return element('div', { className: 'garment' }, element('span', { textContent: KINDS[kind] }), bar);
    }),
  );
  const { accessories, knit } = state.outfit;
  $('wearing').textContent = `With ${accessories.map(({ kind, color }) => `${color.name} ${kind}`).join(', ')}`;
  $('wearing').hidden = accessories.length === 0;
  $('soft').hidden = !knit;
  $('soft').setAttribute('aria-pressed', 'false');
  $('outcome').hidden = false;
}

async function analyze(blob) {
  const ticket = ++latest;
  if (state.url) URL.revokeObjectURL(state.url);
  const url = URL.createObjectURL(blob);
  Object.assign(state, { url, photo: blob });
  $('full').src = url;
  $('clothes').removeAttribute('src');
  $('photo').classList.remove('found');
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

async function openCard(song) {
  const { palette, words } = state.outfit;
  const { id, title, artist, url } = song;
  try {
    const photo = await smaller(state.photo);
    chosen = { photo, palette, words, song: { id, title, artist, url } };
    await drawOutfitCard($('canvas'), chosen);
  } catch (error) {
    showProblem(error);
    return;
  }
  $('keep').disabled = false;
  $('keep').textContent = 'Add to My outfits';
  $('card').showModal();
}

async function useSample(name, button) {
  press($('samples'), button);
  await analyze(await (await fetch(`samples/${name}.jpg`)).blob());
}

for (const name of SAMPLES) {
  const button = element(
    'button',
    { type: 'button', onclick: () => useSample(name, button).catch(showProblem) },
    element('img', { src: `samples/${name}.jpg`, alt: name.replace('-', ' ') }),
  );
  $('samples').append(button);
}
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
  await useSample(SAMPLES[0], $('samples').firstElementChild);
} catch (error) {
  showProblem(error);
}
