// Checks the main page in a real browser against the real models and songs.
//   BASE=http://127.0.0.1:8000 ENGINE=webkit node tests/browser/main_page.cjs
const assert = require('node:assert/strict');
const path = require('node:path');
const playwright = require('playwright');

const base = process.env.BASE ?? 'http://127.0.0.1:8000';
const engine = process.env.ENGINE ?? 'chromium';
const PHOTO = path.join(__dirname, '../photos/orange-jacket.jpg');

const checks = {
  async 'a slow example photo does not replace the one a person uploaded'(page) {
    let release;
    const held = new Promise((done) => (release = done));
    await page.route('**/samples/white-blazer.jpg', async (route) => {
      await held;
      await route.continue();
    });
    const asked = page.waitForRequest('**/samples/white-blazer.jpg');
    await page.goto(base);
    await asked;
    await page.setInputFiles('#file', PHOTO);
    await page.waitForSelector('#songs li');
    const uploaded = await page.getAttribute('#full', 'src');
    const arrived = page.waitForResponse('**/samples/white-blazer.jpg');
    release();
    await (await arrived).finished();
    await page.waitForTimeout(500);
    assert.equal(await page.getAttribute('#full', 'src'), uploaded);
    assert.match(await page.textContent('#worn'), /orange/);
  },

  async 'an artist is found without typing the accent'(page) {
    await page.goto(base);
    await page.waitForSelector('#songs li');
    await page.click('.filters summary');
    const listed = page.waitForResponse('**/api/artists');
    await page.click('#artists');
    await (await listed).finished();
    await page.waitForSelector('#known option', { state: 'attached' });
    await page.fill('#artist', 'beyonce');
    // Not Enter: WebKit can spend it on closing the list of suggestions.
    await page.click('#add [value=more]');
    assert.match(await page.textContent('#lists'), /Beyoncé/);
  },
};

(async () => {
  const browser = await playwright[engine].launch();
  for (const [name, check] of Object.entries(checks)) {
    const page = await browser.newPage({ viewport: { width: 375, height: 667 } });
    page.on('pageerror', (error) => assert.fail(error));
    await check(page);
    await page.close();
    console.log(`ok  ${name}`);
  }
  await browser.close();
})();
