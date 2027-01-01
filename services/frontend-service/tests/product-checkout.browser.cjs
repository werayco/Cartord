// All service calls are mocked; this never places a real order.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null })));
    const page = await context.newPage();
    const calls = [];
    let currency = 'USD';
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      let data = {};
      if (path.endsWith('/buyer/me')) data = { name: 'Alex', username: 'alex', email: 'alex@example.com', is_verified: true };
      else if (path.endsWith('/buyer/preferences')) data = { currency, preferences: {}, onboarding_status: 'completed', revision: 1 };
      else if (path.endsWith('/exchange-rates')) data = { available: true, base: 'USD', quote: 'NGN', rate: '1500', expires_at: new Date(Date.now() + 3600000).toISOString() };
      else if (path.includes('/search/')) data = [{ sku: 'TEST', name: 'Test item', unit_price: '3000.00', available_quantity: 5 }, { sku: 'EMPTY', name: 'Empty item', unit_price: '1000', available_quantity: 0 }];
      else if (path.includes('/order/place/')) {
        calls.push({ path, body: route.request().postDataJSON() });
        if (calls.length === 1) return route.fulfill({ status: 503, json: { detail: 'Please retry' } });
        await new Promise(resolve => setTimeout(resolve, 300));
        data = [{ order_id: 'test-order', quantity: 2, total_amount: '6000.00', order_items: [], status: 'created' }];
      }
      await route.fulfill({ json: data });
    });
    const base = process.env.FRONTEND_TEST_URL || 'http://127.0.0.1:5189';
    await page.goto(base + '/product/TEST', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: 'Save to cart', exact: true }).click();
    await page.getByText('Saved to your cart on this device for later.').waitFor();
    assert.equal(calls.length, 0);
    await page.getByRole('button', { name: 'Increase quantity', exact: true }).click();
    await page.getByRole('button', { name: 'Checkout now', exact: true }).click();
    const review = page.getByRole('region', { name: 'Review checkout' });
    await review.getByText('USD 4.00', { exact: false }).waitFor();
    assert.match(await review.innerText(), /NGN 6,000.00/);
    await review.getByRole('button', { name: 'Cancel' }).click();
    assert.equal(calls.length, 0);
    await page.getByRole('button', { name: 'Checkout now', exact: true }).click();
    await review.getByRole('button', { name: 'Confirm order' }).click();
    await page.getByRole('alert').filter({ hasText: 'Please retry' }).waitFor();
    await review.getByRole('button', { name: 'Confirm order' }).click();
    await page.getByText('Order submitted.', { exact: false }).waitFor();
    assert.equal(calls.length, 2);
    assert.equal(calls[0].path, calls[1].path);
    assert.deepEqual(calls[1].body, [{ sku: 'TEST', quantity: 2 }]);
    assert.equal(new URL(page.url()).pathname, '/product/TEST');
    const cart = await page.evaluate(() => JSON.parse(localStorage.getItem('cartord.alex.cart')));
    assert.equal(cart[0].quantity, 1);
    currency = 'NGN';
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: 'Checkout now', exact: true }).click();
    assert.match(await review.innerText(), /NGN 3,000.00/);
    await page.goto(base + '/product/EMPTY', { waitUntil: 'domcontentloaded' });
    assert.equal(await page.getByRole('button', { name: 'Checkout now', exact: true }).isDisabled(), true);
    console.log('PASS: save, inline review, cancel, USD/NGN, retry idempotency, cart preservation, out of stock');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
