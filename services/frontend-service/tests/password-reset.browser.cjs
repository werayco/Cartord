const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' });
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    await context.route('http://cartord.test/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      const filename = pathname.startsWith('/assets/') ? pathname.slice(1) : 'index.html';
      return route.fulfill({ body: fs.readFileSync(path.join(__dirname, '../dist', filename)), contentType: filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html' });
    });
    const page = await context.newPage();
    let writes = 0;
    let fail = true;
    await page.route('**/api/v1/**', route => {
      const p = new URL(route.request().url()).pathname;
      if (p.endsWith('/request-password-reset')) {
        assert.deepEqual(route.request().postDataJSON(), { email: 'test@example.com', role: 'seller' });
        return route.fulfill({ json: { message: 'If an account exists for that email, reset instructions will be sent.' } });
      }
      if (p.endsWith('/reset-password')) {
        writes++;
        assert.deepEqual(route.request().postDataJSON(), { token: 'test-reset-token', new_password: 'new-password-123' });
        return route.fulfill({ status: fail ? 400 : 200, json: fail ? { detail: 'This reset link is invalid or expired. Request a new one.' } : { message: 'Your password has been reset. Sign in with your new password.' } });
      }
      return route.fulfill({ json: [] });
    });
    await page.goto('http://cartord.test/forgot-password');
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      for (const theme of ['light', 'dark']) {
        await page.evaluate(value => document.documentElement.dataset.theme = value, theme);
        await page.getByRole('tab', { name: 'Buyer', exact: true }).waitFor();
        assert.equal(await page.locator('.signin-revamp .signin-form').count(), 1);
        assert.equal(await page.locator('.signin-form.card').count(), 0);
        assert.equal(await page.locator('.signin-hero').isVisible(), width >= 768);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole('tab', { name: 'Seller', exact: true }).click();
    await page.getByLabel('Email address').fill('test@example.com');
    await page.getByRole('button', { name: 'Send reset link' }).click();
    await page.getByText('If an account exists for that email, reset instructions will be sent.', { exact: true }).waitFor();
    await page.goto('http://cartord.test/reset-password');
    await page.getByRole('alert').waitFor();
    assert.equal(await page.getByRole('button', { name: 'Reset password', exact: true }).count(), 0);
    await page.goto('http://cartord.test/reset-password?token=test-reset-token');
    await page.getByLabel('New password', { exact: true }).fill('new-password-123');
    await page.getByLabel('Confirm password', { exact: true }).fill('different-password');
    await page.getByRole('button', { name: 'Reset password', exact: true }).click();
    await page.getByText('Passwords do not match.').waitFor();
    assert.equal(writes, 0);
    await page.getByLabel('Confirm password', { exact: true }).fill('new-password-123');
    await page.getByRole('button', { name: 'Reset password', exact: true }).click();
    await page.getByText('This reset link is invalid or expired. Request a new one.').waitFor();
    fail = false;
    await page.getByRole('button', { name: 'Reset password', exact: true }).click();
    await page.getByRole('status').waitFor();
    assert.equal(new URL(page.url()).search, '');
    assert.equal(await page.getByLabel('New password', { exact: true }).count(), 0);
    await page.getByRole('link', { name: 'Sign in', exact: true }).click();
    await page.waitForURL('**/signin');
    console.log('Password reset browser checks passed: account type, missing token, mismatch, expired link, retry, success and token removal');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
