const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' });
  const token = ['eyJhbGciOiJIUzI1NiJ9', Buffer.from(JSON.stringify({ sub: 'buyer-test', role: 'buyer', exp: 2100000000 })).toString('base64url'), 'test'].join('.');
  try {
    for (const scenario of ['view', 'cart', 'google', 'sold-out']) {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
      await context.route('http://cartord.test/**', route => {
        const pathname = new URL(route.request().url()).pathname;
        const filename = pathname.startsWith('/assets/') ? pathname.slice(1) : 'index.html';
        return route.fulfill({ body: fs.readFileSync(path.join(__dirname, '../dist', filename)), contentType: filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html' });
      });
      await context.route('**/api/v1/**', route => {
        const p = new URL(route.request().url()).pathname;
        if (p.endsWith('/google/login')) return route.fulfill({ status: 302, headers: { location: `http://cartord.test/auth/google/callback#access_token=${token}&refresh_token=test` } });
        if (p.endsWith('/login')) return route.fulfill({ json: { access_token: token, refresh_token: 'test' } });
        if (p.includes('/search/')) return route.fulfill({ json: [{ sku: 'CTD-0022', name: 'Shoe Rack 4-Tier', unit_price: 638.57, available_quantity: scenario === 'sold-out' && p.endsWith('/all') ? 0 : 5, images: [] }] });
        if (p.includes('preferences')) return route.fulfill({ json: { currency: 'NGN', preferences: {}, onboarding_status: 'completed', revision: 1 } });
        return route.fulfill({ json: { name: 'Alex', username: 'alex', email: 'alex@example.com', is_verified: true } });
      });
      const page = await context.newPage();
      await page.goto('http://cartord.test/shop?q=shoe');
      if (scenario === 'view') await page.getByRole('link', { name: 'View Shoe Rack 4-Tier', exact: true }).click();
      else await page.getByRole('button', { name: 'Add to cart', exact: true }).click();
      await page.waitForURL('**/signin?redirect=*');
      const destination = new URL(page.url()).searchParams.get('redirect');
      assert.equal(destination, '/product/CTD-0022' + (scenario === 'view' ? '' : '?addToCart=1'));
      if (scenario === 'view') {
        await page.getByRole('link', { name: /Register now/ }).click();
        assert.equal(new URL(page.url()).searchParams.get('redirect'), destination);
        await page.goto(`http://cartord.test/signin?redirect=${encodeURIComponent(destination)}`);
      }
      await page.reload();
      if (scenario === 'google') await page.getByRole('button', { name: 'Continue with Google' }).click();
      else {
        await page.getByLabel('Username', { exact: true }).fill('alex');
        await page.getByLabel('Password', { exact: true }).fill('test-password');
        await page.getByRole('button', { name: 'Sign in', exact: true }).click();
      }
      await page.waitForURL('**/product/CTD-0022');
      await page.getByRole('heading', { name: 'Shoe Rack 4-Tier', exact: true }).waitFor();
      if (scenario === 'sold-out') await page.getByRole('alert').filter({ hasText: 'now out of stock' }).waitFor();
      else if (scenario !== 'view') await page.getByText('Saved to your cart on this device for later.', { exact: true }).waitFor();
      const quantity = () => page.evaluate(() => JSON.parse(localStorage.getItem('cartord.alex.cart') || '[]').reduce((sum, line) => sum + line.quantity, 0));
      assert.equal(await quantity(), ['cart', 'google'].includes(scenario) ? 1 : 0);
      await page.reload();
      await page.getByRole('heading', { name: 'Shoe Rack 4-Tier', exact: true }).waitFor();
      assert.equal(await quantity(), ['cart', 'google'].includes(scenario) ? 1 : 0);
      console.log(`Passed: ${scenario}`);
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
