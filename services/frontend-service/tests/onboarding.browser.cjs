// Uses playwright-core from the existing browserless/chromium test image.
// Run against a local Vite server; all API traffic is mocked and no real accounts are used.
const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');
let base = process.env.FRONTEND_TEST_URL || 'http://host.docker.internal:5188';
const empty = () => ({ preferred_name: '', country: '', currency: '', current_step: 0, schema_version: 1, revision: 0, completed_at: null, onboarding_status: 'not_started', preferences: { categories: [], frequent_products: [], favorite_brands: [], priorities: [], shopping_style: 'no_preference', discover_trending: null, recommendations: [], budget_min: null, budget_max: null } });

(async () => {
  // Vite permits IP hosts; avoid weakening its host allowlist for Docker tests.
  const url = new URL(base);
  if (url.hostname === 'host.docker.internal') {
    url.hostname = (await require('node:dns').promises.lookup(url.hostname)).address;
    base = url.origin;
  }
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    await context.addInitScript(() => sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null })));
    const page = await context.newPage();
    let profile = empty();
    let failSave = false;
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/v1/**', async route => {
      const url = route.request().url();
      let data = {};
      if (url.includes('/buyer/me')) data = { name: 'Alex Sample', username: 'alex', email: 'alex@example.com', is_verified: true };
      else if (url.endsWith('/buyer/preferences')) {
        if (route.request().method() === 'PUT') {
          if (failSave) return route.fulfill({ status: 503, json: { detail: 'Please try again' } });
          const { expected_revision, ...body } = route.request().postDataJSON();
          assert.equal(expected_revision, profile.revision);
          profile = { ...profile, ...body, revision: profile.revision + 1 };
        }
        data = profile;
      } else if (url.includes('/search/')) data = [];
      else if (url.includes('/wallets/')) data = { balance: 100 };
      return route.fulfill({ json: data });
    });
    await page.goto(base + '/shop');
    await page.getByRole('heading', { name: 'Welcome, Alex!' }).waitFor().catch(async error => {
      console.error('URL:', page.url(), 'Page errors:', errors, 'Content:', await page.locator('body').innerText());
      throw error;
    });
    assert.ok(page.url().endsWith('/onboarding'));
    await page.getByLabel('What should we call you?').fill('Al');
    await page.getByRole('button', { name: "Let's begin" }).click();
    await page.getByLabel('Country or region you shop from').fill('Nigeria');
    await page.getByLabel('Preferred currency', { exact: true }).fill('NGN');
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('button', { name: 'Electronics', exact: true }).click();
    await page.screenshot({ path: '/tmp/onboarding-desktop.png', fullPage: true });
    await page.getByLabel('Brands you love').fill('Sony, Samsung');
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('heading', { name: 'What makes it worth it?' }).waitFor();
    await page.reload();
    await page.getByRole('heading', { name: 'What makes it worth it?' }).waitFor();
    assert.deepEqual(profile.preferences.favorite_brands, ['Sony', 'Samsung']);
    await page.getByLabel('Minimum', { exact: true }).fill('1000');
    await page.getByLabel('Maximum', { exact: true }).fill('50000');
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    await page.getByRole('button', { name: 'Highly rated picks' }).click();
    failSave = true;
    await page.getByRole('button', { name: 'Save my preferences' }).click();
    await page.getByRole('alert').waitFor();
    assert.equal(profile.onboarding_status, 'in_progress');
    failSave = false;
    await page.getByRole('button', { name: 'Save my preferences' }).click();
    await page.getByRole('heading', { name: "You're all set, Al!" }).waitFor();
    assert.equal(profile.onboarding_status, 'completed');
    await page.getByRole('button', { name: 'Explore Cartord' }).click();
    await page.waitForURL('**/shop');
    await page.reload();
    await page.getByRole('link', { name: 'Cartord home' }).first().waitFor();
    assert.ok(page.url().endsWith('/shop'));
    await page.goto(base + '/buyer/profile');
    await page.getByRole('link', { name: 'Personalize Cartord' }).click();
    await page.getByLabel('Preferred name', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Preferred name', { exact: true }).inputValue(), 'Al');

    profile = empty();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(base + '/shop');
    await page.getByRole('heading', { name: 'Welcome, Alex!' }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    await page.screenshot({ path: '/tmp/onboarding-mobile.png', fullPage: true });
    await page.getByRole('button', { name: 'Dark mode' }).click();
    await page.waitForFunction(() => getComputedStyle(document.querySelector('[aria-label="Cartord home"] img:last-child')).opacity === '1');
    await page.screenshot({ path: '/tmp/onboarding-mobile-dark.png', fullPage: true });
    await page.getByRole('button', { name: 'Save & finish later' }).click();
    await page.waitForURL('**/shop');
    assert.equal(profile.onboarding_status, 'skipped');
    await page.reload();
    await page.getByRole('link', { name: 'Cartord home' }).first().waitFor();
    assert.ok(page.url().endsWith('/shop'));
    assert.deepEqual(errors, []);
    console.log('PASS: redirect, draft resume, save failure/retry, completion, settings editing, mobile layout, theme, skip persistence');
    await context.close();
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
