const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' });
  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
    await context.addInitScript(() => sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'seller', refresh: null })));
    let profile = { preferred_name: '', country: '', currency: '', preferences: {}, onboarding_status: 'skipped', current_step: 0, revision: 0 };
    await context.route('http://cartord.test/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      const filename = pathname.startsWith('/assets/') ? pathname.slice(1) : 'index.html';
      const file = path.join(__dirname, '../dist', filename);
      const contentType = filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html';
      return route.fulfill({ body: fs.readFileSync(file), contentType });
    });
    const page = await context.newPage();
    await page.route('**/api/v1/**', async route => {
      const url = new URL(route.request().url()).pathname;
      let data = {};
      if (url.endsWith('/seller/me')) data = { name: 'Test Seller', username: 'seller', email: 'seller@example.com', role: 'seller', is_verified: true };
      if (url.endsWith('/seller/preferences')) {
        if (route.request().method() === 'PUT') { const body = route.request().postDataJSON(); profile = { ...profile, ...body, revision: profile.revision + 1 }; }
        data = profile;
      }
      return route.fulfill({ json: data });
    });
    await page.goto(`${process.env.TEST_BASE_URL || 'http://cartord.test'}/seller/profile`, { waitUntil: 'domcontentloaded' });
    await page.getByRole('link', { name: 'Personalize Cartord' }).click({ timeout: 30000 });
    await page.getByLabel('What should we call you?').fill('Ray');
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByLabel('Country or region').fill('Nigeria');
    await page.getByLabel('City or area (optional)').fill('Lagos');
    await page.getByLabel('Preferred currency').selectOption('USD');
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    const newsletter = page.getByRole('checkbox', { name: /Cartord newsletter/ });
    assert.equal(await newsletter.isChecked(), false);
    await newsletter.check();
    await page.getByRole('button', { name: 'Save preferences', exact: true }).click();
    await page.waitForURL('**/seller/profile');
    assert.equal(profile.preferred_name, 'Ray');
    assert.equal(profile.currency, 'USD');
    assert.equal(profile.preferences.newsletter, true);
    await page.reload();
    await page.getByRole('link', { name: 'Personalize Cartord' }).click();
    assert.equal(await page.getByLabel('What should we call you?').inputValue(), 'Ray');
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    console.log('Seller onboarding saves, reloads, defaults to opt-out, and fits mobile.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
