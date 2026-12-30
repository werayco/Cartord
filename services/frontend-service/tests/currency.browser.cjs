// Run against local Vite. All backend traffic is intercepted; no real accounts.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const assert = require('node:assert/strict');
const base = process.env.FRONTEND_TEST_URL || 'http://127.0.0.1:5188';

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => {
      sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null }));
      localStorage.setItem('cartord.alex.cart', JSON.stringify([{ sku: 'A', name: 'Test product', unit_price: '3000.00', quantity: 1, max: 10, key: 'test' }]));
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    let currency = 'USD';
    let rate = { base: 'USD', quote: 'NGN', rate: '1500.00000000', available: true, expires_at: new Date(Date.now() + 3600000).toISOString() };
    let failRate = false;
    const preferences = { categories: [], frequent_products: [], favorite_brands: [], priorities: [], shopping_style: 'no_preference', discover_trending: null, recommendations: [], budget_min: null, budget_max: null };
    const product = { sku: 'A', name: 'Test product', unit_price: '3000.00', available_quantity: 10, reserved_quantity: 0, images: [] };
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      let data = {};
      if (path.endsWith('/buyer/me')) data = { name: 'Alex', username: 'alex', email: 'alex@example.com', is_verified: true };
      else if (path.endsWith('/buyer/preferences')) {
        if (route.request().method() === 'PUT') currency = route.request().postDataJSON().currency;
        data = { currency, preferences, current_step: 1, revision: 1, preferred_name: '', country: '', schema_version: 1, onboarding_status: 'completed', completed_at: null };
      } else if (path.endsWith('/exchange-rates')) {
        if (failRate) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
        data = rate;
      } else if (path.includes('/search/items') || path.includes('/inventory')) data = [product];
      else if (path.endsWith('/wallets/buyer')) {
        const requested = new URL(route.request().url()).searchParams.get('display_currency');
        const usd = requested === 'USD' && !failRate && Date.parse(rate.expires_at) >= Date.now();
        data = { current_balance: '3000.00', initial_amount: '3000.00', currency: 'NGN',
          display: { amount: usd ? '2.00' : '3000.00', currency: usd ? 'USD' : 'NGN', approximate: usd, expires_at: usd ? rate.expires_at : null } };
      }
      else if (path.endsWith('/order/summary')) data = { orders: [], total_spend: '0.00' };
      return route.fulfill({ json: data });
    });
    const expectText = async text => { await page.getByText(text, { exact: true }).first().waitFor(); };
    await page.goto(base + '/shop');
    await expectText('USD 2.00');
    await page.goto(base + '/buyer');
    await expectText('USD 2.00');
    await page.goto(base + '/buyer/cart');
    await expectText('USD 2.00');
    assert.match(await page.locator('body').innerText(), /wallet is charged in NGN/);
    // Change preference through the real UI, then navigate without reloading.
    await page.goto(base + '/onboarding');
    if (!(await page.getByLabel('Preferred currency', { exact: true }).count())) await page.locator('button[type="submit"]').click();
    await page.getByLabel('Preferred currency', { exact: true }).selectOption('NGN');
    await page.locator('button[type="submit"]').click();
    await page.waitForFunction(() => document.body.innerText.includes('What catches your eye') || !document.querySelector('input[list="onboarding-currencies"]'));
    await page.evaluate(() => { history.pushState({}, '', '/buyer/cart'); window.dispatchEvent(new PopStateEvent('popstate')); });
    await expectText('NGN 3,000.00');
    assert.doesNotMatch(await page.locator('body').innerText(), /≈ USD/);
    // A loaded page must stop using a quote when it expires.
    currency = 'USD';
    rate.expires_at = new Date(Date.now() + 5000).toISOString();
    await page.reload();
    await expectText('USD 2.00');
    await expectText('NGN 3,000.00');
    // Provider/service outage and empty preferences must preserve NGN display.
    failRate = true;
    await page.reload();
    await expectText('NGN 3,000.00');
    currency = '';
    await page.reload();
    await expectText('NGN 3,000.00');
    assert.equal(errors.length, 0, errors.join('\n'));
    console.log('Browser currency checks passed: product, wallet, cart, confirmation, live preference change, expiry, missing rate, empty preference.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
