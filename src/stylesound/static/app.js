const SAMPLES = ['orange-jacket', 'burgundy-sweater', 'velvet-skirt', 'red-coat'];
const KINDS = { top: 'Top', bottom: 'Bottom', full: 'Full length' };
const ANY = 'Any genre';

const $ = (id) => document.getElementById(id);
const state = { outfit: null, genre: null, seed: 0, trial: null, photoUrl: null };
// Each photo or genre change makes earlier answers stale; only the newest may draw.
let latest = 0;

function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (response.ok) return body;
  const detail = typeof body.detail === 'string' ? body.detail : 'Something went wrong. Try again.';
  throw new Error(detail);
}

const postJson = (path, body) =>
  api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

function textOn(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const c = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  // 0.179 is where black and white text have equal WCAG contrast.
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? '#16110d' : '#ffffff';
}

/** The liveliest colour that covers a real part of the outfit, for the page background. */
function accent(palette) {
  const vividness = ({ hex }) => {
    const channels = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
    return Math.max(...channels) - Math.min(...channels);
  };
  const large = palette.filter((color) => color.share >= 0.15);
  return (large.length ? large : palette).toSorted((p, q) => vividness(q) - vividness(p))[0].hex;
}

function showProblem(error) {
  $('problem').textContent = error.message;
  $('problem').hidden = false;
}

function songList(target, songs) {
  target.replaceChildren(
    ...songs.map((song) => {
      const details = [song.artist, ...(song.tags ? [song.tags.join(', ')] : [])].join(' · ');
      const link = element(
        'a',
        { href: song.url, target: '_blank', rel: 'noopener' },
        element('b', { textContent: song.title }),
        element('span', { textContent: `${details} · CC ${song.license.toUpperCase()}` }),
      );
      return element('li', {}, link);
    }),
  );
}

function drawOutfit() {
  const { palette, garments, words, mask } = state.outfit;
  const background = accent(palette);
  document.documentElement.style.setProperty('--main', background);
  document.documentElement.style.setProperty('--on-main', textOn(background));
  $('clothes').src = state.photoUrl;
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
          block.style.cssText = `width:${color.share * 100}%;background:${color.hex};color:${textOn(color.hex)}`;
          return block;
        }),
      );
      return element('div', { className: 'garment' }, element('span', { textContent: KINDS[kind] }), bar);
    }),
  );
  $('outcome').hidden = false;
}

async function loadSongs() {
  const ticket = ++latest;
  const query = new URLSearchParams({ ...state.outfit.mood, seed: state.seed });
  if (state.genre) query.set('genre', state.genre);
  try {
    const songs = await api(`api/songs?${query}`);
    if (ticket !== latest) return;
    songList($('songs'), songs);
    $('problem').hidden = true;
  } catch (error) {
    if (ticket === latest) showProblem(error);
  }
}

function closeTrial() {
  state.trial = null;
  $('trial').hidden = true;
  $('matches').hidden = false;
}

async function analyze(blob) {
  const ticket = ++latest;
  if (state.photoUrl) URL.revokeObjectURL(state.photoUrl);
  const photoUrl = URL.createObjectURL(blob);
  state.photoUrl = photoUrl;
  $('full').src = state.photoUrl;
  $('clothes').removeAttribute('src');
  $('photo').classList.remove('found');
  $('problem').hidden = true;
  $('outcome').hidden = true;
  $('busy').hidden = false;
  closeTrial();
  try {
    const form = new FormData();
    form.append('photo', blob, 'photo');
    const outfit = await api('api/outfits', { method: 'POST', body: form });
    if (ticket !== latest) return;
    state.outfit = outfit;
    state.seed = 0;
    drawOutfit();
    await loadSongs();
  } catch (error) {
    if (ticket === latest) showProblem(error);
  } finally {
    // loadSongs took a newer ticket, so compare photos and not tickets.
    if (photoUrl === state.photoUrl) $('busy').hidden = true;
  }
}

function press(group, chosen) {
  for (const button of group.children) button.setAttribute('aria-pressed', String(button === chosen));
}

async function useSample(name, button) {
  press($('samples'), button);
  await analyze(await (await fetch(`samples/${name}.jpg`)).blob());
}

function rater() {
  // Lets the report count people, not only votes. It is random and tied to nothing else.
  try {
    let id = localStorage.getItem('rater');
    if (!id) localStorage.setItem('rater', (id = crypto.randomUUID()));
    return id;
  } catch {
    return crypto.randomUUID();
  }
}

async function startTrial() {
  try {
    const { mood } = state.outfit;
    state.trial = await postJson('api/trials', { mood, genre: state.genre, rater: rater() });
  } catch (error) {
    showProblem(error);
    return;
  }
  songList($('side-a'), state.trial.a);
  songList($('side-b'), state.trial.b);
  $('answer').textContent = '';
  for (const button of $('trial').querySelectorAll('[data-choice]')) button.disabled = false;
  $('matches').hidden = true;
  $('trial').hidden = false;
}

async function vote(choice) {
  for (const button of $('trial').querySelectorAll('[data-choice]')) button.disabled = true;
  try {
    const { matched_side: side } = await postJson(`api/trials/${state.trial.id}/vote`, { choice });
    $('answer').textContent = `List ${side.toUpperCase()} was the matched one.`;
  } catch (error) {
    $('answer').textContent = error.message;
  }
}

for (const name of SAMPLES) {
  const button = element(
    'button',
    { type: 'button', onclick: () => useSample(name, button) },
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
$('more').addEventListener('click', () => {
  state.seed += 1;
  loadSongs();
});
$('blind').addEventListener('click', startTrial);
$('back').addEventListener('click', closeTrial);
$('trial').addEventListener('click', ({ target }) => {
  if (target.dataset.choice) vote(target.dataset.choice);
});

try {
  for (const name of [ANY, ...(await api('api/genres'))]) {
    const button = element('button', { type: 'button', textContent: name });
    button.addEventListener('click', () => {
      state.genre = name === ANY ? null : name;
      press($('genres'), button);
      closeTrial();
      loadSongs();
    });
    $('genres').append(button);
  }
  press($('genres'), $('genres').firstElementChild);
  await useSample(SAMPLES[0], $('samples').firstElementChild);
} catch (error) {
  showProblem(error);
}
