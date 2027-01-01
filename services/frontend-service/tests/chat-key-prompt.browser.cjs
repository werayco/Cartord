const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || '../node_modules/.checkout-browser/node_modules/playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => {
      sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null }));
      window.WebSocket = class { static OPEN = 1; readyState = 1; constructor() { setTimeout(() => this.onopen?.(), 30); } send() {} close() {} addEventListener() {} removeEventListener() {} };
    });
    await context.route('http://cartord.test/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      const filename = pathname.startsWith('/assets/') ? pathname.slice(1) : 'index.html';
      return route.fulfill({ body: fs.readFileSync(path.join(__dirname, '../dist', filename)), contentType: filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html' });
    });
    const page = await context.newPage();
    let configured = false;
    let failCheck = false;
    let failSave = true;
    let writes = 0;
    const dummyKey = 'test-only-not-a-real-provider-key';
    await page.route('**/api/v1/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      let data = [];
      if (pathname.endsWith('/buyer/me')) data = { name: 'Alex', username: 'preview', email: 'preview@example.com', is_verified: true };
      else if (pathname.includes('/preferences')) data = { preferred_name: 'Alex', currency: 'NGN', preferences: {}, onboarding_status: 'completed', revision: 1 };
      else if (pathname.endsWith('/profile/llm-api-key')) {
        if (route.request().method() === 'PUT') {
          writes++;
          assert.deepEqual(route.request().postDataJSON(), { provider: 'groq', api_key: dummyKey });
          if (failSave) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
          configured = true;
        } else if (failCheck) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
        data = { provider: 'groq', configured };
      }
      return route.fulfill({ json: data });
    });
    await page.goto('http://cartord.test/shop');
    await page.getByRole('link', { name: 'Open AI assistant' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.waitFor();
    assert.match(await dialog.innerText(), /some responses or features may be limited/);
    const field = page.getByLabel('Groq API key', { exact: true });
    assert.equal(await field.getAttribute('type'), 'password');
    await page.getByRole('button', { name: 'Continue without a key' }).click();
    await dialog.waitFor({ state: 'hidden' });
    await page.getByRole('textbox', { name: 'Message', exact: true }).fill('I can continue chatting');
    assert.equal(await page.getByText('Groq API key saved successfully.', { exact: true }).count(), 0);
    assert.equal(writes, 0);
    await page.reload();
    await dialog.waitFor();
    await field.fill('  ' + dummyKey + '  ');
    await page.getByRole('button', { name: 'Save API key', exact: true }).click();
    await dialog.getByRole('alert').waitFor();
    assert.equal(await page.getByText('Groq API key saved successfully.', { exact: true }).count(), 0);
    assert.equal(await dialog.isVisible(), true);
    failSave = false;
    await page.getByRole('button', { name: 'Save API key', exact: true }).click();
    await dialog.waitFor({ state: 'hidden' });
    await page.getByRole('status').filter({ hasText: 'Groq API key saved successfully.' }).waitFor();
    await page.getByRole('button', { name: 'Dismiss success message' }).click();
    assert.equal(await page.getByText('Groq API key saved successfully.', { exact: true }).count(), 0);
    assert.equal(await field.inputValue(), '');
    assert.equal(writes, 2);
    assert.ok(!(await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).includes(dummyKey));
    for (const failed of [false, true]) {
      failCheck = failed;
      const checked = page.waitForResponse(response => response.url().includes('/profile/llm-api-key'));
      await page.reload();
      await checked;
      await page.getByRole('textbox', { name: 'Message', exact: true }).waitFor();
      assert.equal(await dialog.isVisible(), false);
    }
    configured = false;
    failCheck = false;
    await page.reload();
    await dialog.waitFor();
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await dialog.waitFor();
    const bounds = await dialog.boundingBox();
    assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= 390);
    await page.getByRole('button', { name: 'Continue without a key' }).click();
    await page.goto('http://cartord.test/buyer/profile');
    const profileKey = page.getByLabel('Groq API key', { exact: true });
    await profileKey.waitFor();
    assert.equal(await profileKey.inputValue(), '');
    assert.equal(await profileKey.getAttribute('autocomplete'), 'new-password');
    assert.equal(await profileKey.getAttribute('data-lpignore'), 'true');
    assert.equal(await profileKey.evaluate(input => input.form.name), 'groq-api-key');
    assert.equal(await page.getByLabel('Shipping address', { exact: true }).getAttribute('autocomplete'), 'section-profile shipping street-address');
    assert.equal(await page.locator('form[name="change-password"] input[name="username"]').inputValue(), 'preview');
    console.log('Chat key prompt passed: shortcut, missing/saved key, dismissal, save failure/retry, masked input, no stored secret, failed status check, Escape.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
