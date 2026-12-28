// Walks through the voting page in a real browser, in the ways that once went wrong on phones.
//   BASE=http://127.0.0.1:8000 ENGINE=webkit node tests/browser/voting.cjs
const assert = require('node:assert/strict');
const playwright = require('playwright');

const base = process.env.BASE ?? 'http://127.0.0.1:8000';
// These votes would be counted, so never run this against the live site.
assert.match(base, /^http:\/\/(127\.0\.0\.1|localhost):/);
const engine = process.env.ENGINE ?? 'chromium';
const autoplay = { args: ['--autoplay-policy=no-user-gesture-required'] };

const song = (side) => `[data-side=${side}] .song`;
const pick = (side) => `[data-side=${side}] .pick`;

async function open(browser, prepare = () => {}) {
  // Each run needs a voter that has not answered yet. "?check" ids are few, so storage sets one.
  const voter = `00000000-0000-4000-8000-${String(Date.now()).slice(-12)}`;
  const page = await browser.newPage({ viewport: { width: 375, height: 667 } });
  page.on('pageerror', (error) => assert.fail(error));
  await page.addInitScript((id) => localStorage.setItem('voter-3', id), voter);
  page.votes = 0;
  page.on('request', (request) => (page.votes += request.method() === 'PUT'));
  await page.addInitScript(prepare);
  await page.goto(`${base}/study/`);
  await page.click('#start');
  await page.waitForSelector('#round:not([hidden])');
  return page;
}

const checks = {
  async 'half of each song is enough, and pausing never votes'(browser) {
    const page = await open(browser);
    await page.waitForTimeout(4000);
    await page.click(song('b'));
    await page.waitForSelector(pick('b'), { timeout: 8000 });
    await page.click(song('b'), { position: { x: 20, y: 20 } });
    assert.equal(await page.evaluate(() => document.querySelector('#count').textContent), 'Outfit 1 of 5');
    assert.equal(page.votes, 0);
    await page.click(pick('b'));
    await page.waitForFunction(() => document.querySelector('#count').textContent === 'Outfit 2 of 5');
    assert.equal(page.votes, 1);
  },
  async 'songs too short to count still offer a way on'(browser) {
    const page = await open(browser);
    for (const side of ['b', 'a', 'b']) {
      await page.waitForTimeout(1500);
      await page.click(song(side));
    }
    assert.equal(await page.textContent('#ask'), 'Listen to both');
    assert.equal(await page.isVisible(pick('b')), false);
    await page.waitForTimeout(4000);
    await page.click(song('a'));
    await page.waitForSelector(pick('a'), { timeout: 8000 });
  },
  async 'a browser that never reports a duration'(browser) {
    const page = await open(browser, () =>
      Object.defineProperty(HTMLMediaElement.prototype, 'duration', { get: () => NaN }),
    );
    await page.waitForTimeout(4000);
    await page.click(song('b'));
    await page.waitForSelector(pick('b'), { timeout: 8000 });
  },
  async 'a pick that is not saved can be tapped again'(browser) {
    const page = await open(browser);
    let offline = true;
    await page.route('**/api/study/*/*', (route) => (offline ? route.abort() : route.continue()));
    await page.waitForTimeout(4000);
    await page.click(song('b'));
    await page.click(pick('b'), { timeout: 8000 });
    await page.waitForSelector('#problem:not([hidden])', { timeout: 40000 });
    offline = false;
    await page.click(pick('b'));
    await page.waitForFunction(() => document.querySelector('#count').textContent === 'Outfit 2 of 5');
    assert.equal(await page.isVisible('#problem'), false);
  },
};

(async () => {
  const browser = await playwright[engine].launch(engine === 'chromium' ? autoplay : {});
  for (const [name, check] of Object.entries(checks)) {
    await check(browser);
    console.log(`${engine}: ${name}`);
  }
  await browser.close();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
