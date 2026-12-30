// Mocked endpoints: no real accounts, OTP delivery, or money movement.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const assert = require('node:assert/strict');
const base = process.env.FRONTEND_TEST_URL || 'http://127.0.0.1:5189';
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null })));
    const page = await context.newPage();
    let currency = 'USD';
    let expired = false;
    let confirms = 0;
    let quoteCalls = 0;
    const recipient = '00000000-0000-0000-0000-000000000002';
    const quoteId = '00000000-0000-0000-0000-000000000003';
    const transferId = '00000000-0000-0000-0000-000000000004';
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      let data = {};
      if (path.endsWith('/buyer/me')) data = { name: 'Alex', username: 'alex', email: 'alex@example.com', is_verified: true };
      else if (path.endsWith('/buyer/preferences')) data = { currency, preferences: { categories: [], frequent_products: [], favorite_brands: [], priorities: [], shopping_style: 'no_preference', discover_trending: null, recommendations: [], budget_min: null, budget_max: null }, current_step: 1, revision: 1, preferred_name: '', country: '', schema_version: 1, onboarding_status: 'completed', completed_at: null };
      else if (path.endsWith('/buyer/recipients')) data = { response: [{ id: recipient, name: 'Sam', username: 'sam' }] };
      else if (path.endsWith('/transfers')) {
        quoteCalls++;
        assert.equal(route.request().postDataJSON().currency, currency);
        assert.equal(route.request().postDataJSON().amount, '10');
        data = { id: transferId, status: 'awaiting_confirmation', quote_id: quoteId, amount: '10.00', currency, amount_ngn: currency === 'USD' ? '15000.00' : '10.00', rate: currency === 'USD' ? '1500.00000000' : '1.00000000', expires_at: new Date(Date.now() + (expired ? -1000 : 300000)).toISOString() };
      } else if (path.endsWith(`/transfers/${transferId}/confirm`)) {
        confirms++;
        assert.equal(route.request().postData(), null);
        data = { id: transferId, status: 'awaiting_otp' };
      } else if (path.endsWith('/verify-otp')) data = { id: transferId, status: 'processing' };
      else if (path.endsWith(`/transfers/${transferId}`)) data = { id: transferId, status: 'completed' };
      else if (path.endsWith('/wallets/buyer')) data = { current_balance: '100000.00', display: { amount: currency === 'USD' ? '66.67' : '100000.00', currency, expires_at: new Date(Date.now() + 3600000).toISOString() } };
      else if (path.includes('/search/')) data = [];
      else if (path.endsWith('/order/summary')) data = { orders: [] };
      return route.fulfill({ json: data });
    });
    const open = async () => {
      await page.goto(base + '/buyer');
      await page.getByRole('button', { name: 'Transfer money', exact: true }).click();
      await page.getByLabel('Username or email').fill('sam');
      await page.getByLabel(`Amount (${currency})`).fill(currency === 'USD' ? '100' : '100001');
      await page.getByText('Insufficient balance', { exact: true }).waitFor();
      assert.equal(await page.getByRole('button', { name: 'Review', exact: true }).isDisabled(), true);
      await page.getByLabel(`Amount (${currency})`).fill('10');
      await page.getByRole('button', { name: 'Review', exact: true }).click();
    };
    await open();
    await page.getByText('Send USD 10.00 to', { exact: false }).waitFor();
    assert.match(await page.getByRole('dialog').innerText(), /NGN 15,000.00/);
    await page.getByRole('button', { name: 'Confirm', exact: true }).click();
    await page.locator('input[pattern="[0-9]{6}"]').fill('123456');
    await page.getByRole('button', { name: 'Verify OTP', exact: true }).click();
    await page.getByText("All done! Your transfer went through.", { exact: false }).waitFor();
    assert.equal(confirms, 1);
    expired = true;
    await open();
    await page.getByText('This quote has expired.', { exact: false }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Confirm', exact: true }).isDisabled(), true);
    await page.getByRole('button', { name: 'Review new quote' }).click();
    await page.getByLabel('Amount (USD)').waitFor();
    currency = 'NGN'; expired = false;
    await open();
    await page.getByText('Send NGN 10.00 to', { exact: false }).waitFor();
    assert.match(await page.getByRole('dialog').innerText(), /NGN 10.00/);
    assert.equal(quoteCalls, 3);
    console.log('Transfer quote browser checks passed: USD and NGN inputs, exact debit review, quote-only confirmation, OTP, completion and expired-quote recovery.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
