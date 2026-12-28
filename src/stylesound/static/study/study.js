const $ = (id) => document.getElementById(id);
const sides = [...document.querySelectorAll('[data-side]')];
const section = (side) => sides.find((node) => node.dataset.side === side);

// One element for every clip: phones allow sound only on an element the visitor has started.
const player = new Audio();
const SILENCE =
  'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=';
let rounds = [];
let current = null;
let playing = null;
let heard = new Set();
let saving = false;

function voter() {
  try {
    const saved = localStorage.getItem('voter');
    if (saved) return saved;
  } catch {
    // Private windows can refuse storage; the test then works for this visit only.
  }
  // randomUUID exists only on https and localhost, so build the id by hand.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const id = [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  try {
    localStorage.setItem('voter', id);
  } catch {
    // See above.
  }
  return id;
}
const me = voter();

async function send(method, path, body) {
  // The free server sleeps when idle and a phone can lose signal, so try more than once.
  for (let attempt = 0; ; attempt += 1) {
    try {
      const response = await fetch(path, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (response.ok) return response;
      throw new Error(String(response.status));
    } catch (error) {
      if (attempt === 4) throw error;
      await new Promise((done) => setTimeout(done, 1000 * 2 ** attempt));
    }
  }
}

/** Light the page with the photo's own colours: a few pixels of it, stretched and blurred. */
function shine() {
  const { width, height } = $('light');
  $('light').getContext('2d').drawImage($('photo'), 0, 0, width, height);
}
$('photo').addEventListener('load', shine);
if ($('photo').complete) shine();

function show(id) {
  for (const screen of document.querySelectorAll('main')) screen.hidden = screen.id !== id;
}

function fail() {
  $('problem').textContent = "Can't reach the server. Check your connection and reload the page.";
  $('problem').hidden = false;
}

function load(round) {
  // Fetch ahead, so the next songs start without a pause.
  round.clips ??= Object.fromEntries(
    ['a', 'b'].map((side) => [
      side,
      fetch(round[side])
        .then((response) => (response.ok ? response.blob() : Promise.reject(new Error())))
        .then((blob) => URL.createObjectURL(blob))
        // Streaming still works when loading ahead fails.
        .catch(() => round[side]),
    ]),
  );
  new Image().src = round.photo;
  return round.clips;
}

async function play(side) {
  const round = current;
  const source = await load(round)[side];
  if (round !== current) return;
  playing = side;
  for (const node of sides) {
    node.style.setProperty('--played', 0);
    node.classList.toggle('playing', node.dataset.side === side);
  }
  player.src = source;
  await player.play().catch(() => {
    // Blocked or interrupted: the visitor can still tap A or B.
  });
}

function next() {
  current = rounds.find((round) => !round.answered) ?? null;
  heard = new Set();
  saving = false;
  if (!current) {
    player.pause();
    show('end');
    return;
  }
  const at = rounds.indexOf(current);
  $('photo').src = current.photo;
  $('photo').alt = 'The outfit to match';
  $('count').textContent = `Outfit ${at + 1} of ${rounds.length}`;
  $('ask').textContent = 'Listen to both';
  for (const node of sides) node.querySelector('.pick').disabled = true;
  show('round');
  play('a');
  if (rounds[at + 1]) load(rounds[at + 1]);
}

player.addEventListener('timeupdate', () => {
  if (!playing || !player.duration) return;
  section(playing).style.setProperty('--played', player.currentTime / player.duration);
  if (player.currentTime < 3) return;
  heard.add(playing);
  if (heard.size === 2 && !saving) {
    $('ask').textContent = 'Which one fits better?';
    for (const node of sides) node.querySelector('.pick').disabled = false;
  }
});
player.addEventListener('ended', () => {
  if (playing === 'a' && !heard.has('b')) play('b');
});

for (const node of sides) {
  const { side } = node.dataset;
  node.querySelector('.play').addEventListener('click', () => play(side));
  node.querySelector('.pick').addEventListener('click', async () => {
    saving = true;
    for (const other of sides) other.querySelector('.pick').disabled = true;
    try {
      await send('PUT', `../api/study/${me}/${current.place}`, { choice: side });
      current.answered = true;
      next();
    } catch {
      fail();
    }
  });
}

// Asked for as soon as the page opens, so a sleeping server is awake by the time of the tap.
const opened = send('POST', '../api/study', { voter: me })
  .then((response) => response.json())
  .then((list) => {
    rounds = list;
    const first = rounds.find((round) => !round.answered);
    if (first) load(first);
    else next();
  });
opened.catch(fail);

$('start').addEventListener('click', async () => {
  $('start').disabled = true;
  $('start').textContent = 'Loading';
  // Must happen inside the tap itself, before any waiting, or iPhones keep it silent.
  player.src = SILENCE;
  player.play().catch(() => {});
  await opened.then(next, () => {});
});

$('share').addEventListener('click', async () => {
  const url = new URL('.', location.href).href;
  try {
    if (navigator.share) await navigator.share({ title: document.title, url });
    else {
      await navigator.clipboard.writeText(url);
      $('share').textContent = 'Link copied';
    }
  } catch {
    // The visitor closed the share sheet.
  }
});
