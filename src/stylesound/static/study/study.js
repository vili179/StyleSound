const $ = (id) => document.getElementById(id);
const sides = [...document.querySelectorAll('[data-side]')];
const section = (side) => sides.find((node) => node.dataset.side === side);

// One element for every clip: phones allow sound only on an element the visitor has started.
const player = new Audio();
// Without this an iPhone in silent mode moves the progress bar but makes no sound.
if (navigator.audioSession) navigator.audioSession.type = 'playback';
// A tenth of a second of silence: 800 samples, 8 kHz, 8 bits.
const SILENCE = `data:audio/wav;base64,${btoa(
  `RIFF\x44\x03\0\0WAVEfmt \x10\0\0\0\x01\0\x01\0\x40\x1f\0\0\x40\x1f\0\0\x01\0\x08\0data\x20\x03\0\0${'\x80'.repeat(800)}`,
)}`;
let rounds = [];
let current = null;
let playing = null;
let heard = new Set();
let saving = false;

// A new edition of the test gives everyone a new id, so earlier votes stay stored untouched.
const EDITION = 'voter-3';

function voter() {
  // Opened with ?check, the page uses one of the ids that are never counted.
  if (location.search === '?check') {
    const id = 16 + crypto.getRandomValues(new Uint8Array(1))[0] % 240;
    return `00000000-0000-0000-0000-${id.toString(16).padStart(12, '0')}`;
  }
  try {
    const saved = localStorage.getItem(EDITION);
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
    localStorage.setItem(EDITION, id);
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

function show(id) {
  for (const screen of document.querySelectorAll('main')) screen.hidden = screen.id !== id;
}

const NOT_SAVED = "Your pick wasn't saved. Check your connection and tap it again.";
const OFFLINE = "Can't reach the server. Check your connection and reload the page.";

function fail(message) {
  $('problem').textContent = message;
  $('problem').hidden = false;
}

async function load(round) {
  // Fetch ahead, so the next songs start without a pause.
  if (round.ready) return;
  round.ready = {};
  new Image().src = round.photo;
  for (const side of ['a', 'b']) {
    try {
      const response = await fetch(round[side]);
      if (!response.ok) continue;
      // Safari refuses a clip whose type it does not know.
      const clip = new Blob([await response.arrayBuffer()], { type: 'audio/mp4' });
      round.ready[side] = URL.createObjectURL(clip);
    } catch {
      // The clip is streamed instead.
    }
  }
}

function play(side) {
  // No waiting here: phones allow sound only while they are still handling the tap.
  checkHeard();
  playing = side;
  for (const node of sides) node.style.setProperty('--played', 0);
  label();
  start(current.ready?.[side] ?? new URL(current[side], location.href).href);
}

const IDLE = { false: 'Tap to play', true: 'Play again' };

// Only the song that is playing offers the choice, so there is never more than one to weigh up.
function label() {
  const choosing = heard.size === 2 && !saving;
  for (const node of sides) {
    const [song, choice] = node.children;
    const active = node.dataset.side === playing;
    node.classList.toggle('playing', active);
    choice.hidden = !(active && choosing);
    const text = choice.hidden ? (active && !player.paused ? 'Playing' : IDLE[heard.has(node.dataset.side)]) : '';
    // Rewriting the same text would make a screen reader repeat it.
    if (song.lastChild.textContent !== text) song.lastChild.textContent = text;
    choice.setAttribute('aria-label', `Pick song ${node.dataset.side.toUpperCase()}`);
  }
}

let watch = 0;

function start(source) {
  player.src = source;
  player.play().catch((error) => {
    if (error.name !== 'NotAllowedError') return;
    clearTimeout(watch);
    $('ask').textContent = `Tap ${playing.toUpperCase()} to listen`;
  });
  // Browsers inside chat apps can stop without reporting an error.
  clearTimeout(watch);
  watch = setTimeout(stuck, 6000);
}

function stuck() {
  clearTimeout(watch);
  if (!playing) return;
  // The copy in memory failed, so stream the file itself, and say so if that fails too.
  const file = new URL(current[playing], location.href).href;
  if (player.src !== file) {
    start(file);
    return;
  }
  fail(
    navigator.userAgent.includes('MicroMessenger')
      ? "WeChat can't play the songs. Tap ··· at the top right and open this page in your browser."
      : "The songs can't play here. Open this page in Safari or Chrome.",
  );
}

function next() {
  current = rounds.find((round) => !round.answered) ?? null;
  heard = new Set();
  playing = null;
  saving = false;
  $('problem').hidden = true;
  if (!current) {
    playing = null;
    clearTimeout(watch);
    player.pause();
    show('end');
    return;
  }
  const at = rounds.indexOf(current);
  $('photo').src = current.photo;
  $('photo').alt = 'The outfit to match';
  $('count').textContent = `Outfit ${at + 1} of ${rounds.length}`;
  $('ask').textContent = 'Listen to both';
  show('round');
  play('a');
  if (rounds[at + 1]) load(rounds[at + 1]);
}

// Also asked on every tap, because some phones report progress only now and then.
function checkHeard() {
  if (!playing || (player.currentTime < 3 && !player.ended)) return;
  heard.add(playing);
  if (heard.size === 2 && !saving) $('ask').textContent = 'Which one fits better?';
  label();
}

player.addEventListener('timeupdate', () => {
  if (!playing) return;
  if (player.currentTime > 0) {
    clearTimeout(watch);
    if (![OFFLINE, NOT_SAVED].includes($('problem').textContent)) $('problem').hidden = true;
    if ($('ask').textContent.startsWith('Tap')) $('ask').textContent = 'Listen to both';
  }
  // Some browsers never report how long a clip is. Every clip here is 15 seconds.
  const length = Number.isFinite(player.duration) && player.duration > 0 ? player.duration : 15;
  section(playing).style.setProperty('--played', Math.min(1, player.currentTime / length));
  checkHeard();
});
player.addEventListener('error', stuck);
player.addEventListener('ended', () => {
  // The event can arrive after a tap has already moved on to the other song.
  if (!playing || !player.ended) return;
  checkHeard();
  if (!heard.has('b')) play('b');
});

async function pick(side) {
  saving = true;
  label();
  try {
    await send('PUT', `../api/study/${me}/${current.place}`, { choice: side });
    current.answered = true;
    next();
  } catch {
    saving = false;
    label();
    fail(NOT_SAVED);
  }
}

for (const event of ['play', 'pause']) player.addEventListener(event, label);

for (const node of sides) {
  const { side } = node.dataset;
  const [song, choice] = node.children;
  choice.addEventListener('click', () => pick(side));
  song.addEventListener('click', () => {
    if (saving) return;
    if (side !== playing || player.ended || player.error || !player.currentTime) play(side);
    else if (player.paused) player.play().catch(() => {});
    else player.pause();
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
opened.catch(() => fail(OFFLINE));

$('start').addEventListener('click', async () => {
  $('start').disabled = true;
  $('start').textContent = 'Loading';
  // Must happen inside the tap itself, before any waiting, or iPhones keep it silent.
  const first = rounds.find((round) => !round.answered);
  player.src = first ? first.a : SILENCE;
  player.play().catch(() => {});
  await opened.then(next, () => {});
});
