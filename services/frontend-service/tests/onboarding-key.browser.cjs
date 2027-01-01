// Mocked auth endpoints only. No real credentials or provider requests.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const assert = require('node:assert/strict');
const base = process.env.FRONTEND_TEST_URL || 'http://127.0.0.1:5189';

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null })));
    const page = await context.newPage();
    let configured = false;
    let failSave = true;
    let keyWrites = 0;
    let preferenceWrites = 0;
    const dummyKey = 'test-only-not-a-real-provider-key';
    const profile = { currency: 'NGN', preferences: { categories: [], frequent_products: [], favorite_brands: [], priorities: [], shopping_style: 'no_preference', discover_trending: null, recommendations: [], budget_min: null, budget_max: null }, current_step: 1, revision: 1, preferred_name: '', country: '', schema_version: 1, onboarding_status: 'completed', completed_at: null };
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      let data = {};
      if (path.endsWith('/buyer/me')) data = { name: 'Alex', username: 'alex', email: 'alex@example.com', is_verified: true };
      else if (path.endsWith('/buyer/preferences')) {
        if (route.request().method() === 'PUT') {
          preferenceWrites++;
          assert.ok(!route.request().postData().includes(dummyKey));
        }
        data = profile;
      } else if (path.endsWith('/profile/llm-api-key')) {
        if (route.request().method() === 'PUT') {
          keyWrites++;
          assert.equal(route.request().postDataJSON().provider, 'groq');
          assert.equal(route.request().postDataJSON().api_key, dummyKey);
          if (failSave) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
          configured = true;
        }
        data = { provider: 'groq', configured };
      }
      return route.fulfill({ json: data });
    });
    await page.goto(base + '/onboarding');
    const field = page.getByLabel('Groq API key', { exact: true });
    await field.waitFor();
    assert.equal(await field.getAttribute('type'), 'password');
    assert.equal(await page.getByRole('link', { name: 'Groq Console' }).getAttribute('href'), 'https://console.groq.com/keys');
    assert.match(await page.locator('body').innerText(), /encrypted before storage and never shown again/);
    await field.fill(dummyKey);
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('alert').waitFor();
    assert.equal(preferenceWrites, 0);
    failSave = false;
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('heading', { name: 'What catches your eye?' }).waitFor();
    await page.getByRole('button', { name: 'Back', exact: true }).click();
    await field.waitFor();
    assert.equal(await field.inputValue(), '');
    assert.equal(keyWrites, 2);
    const storage = await page.evaluate(() => JSON.stringify({ local: { ...localStorage }, session: { ...sessionStorage } }));
    assert.ok(!storage.includes(dummyKey));
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('heading', { name: 'What catches your eye?' }).waitFor();
    assert.equal(keyWrites, 2);
    console.log('Onboarding key checks passed: optional field, link, masked entry, separate save, failure/retry, cleared value, no browser storage.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
