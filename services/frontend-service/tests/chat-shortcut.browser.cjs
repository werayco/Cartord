const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => {
      sessionStorage.setItem('cartord.session', JSON.stringify({ access: 'test-only', role: 'buyer', refresh: null }));
      if (!localStorage.getItem('cartord.preview.chats')) localStorage.setItem('cartord.preview.chats', JSON.stringify([{ id: 'old', title: 'Previous conversation', updatedAt: Date.now(), messages: [{ id: 'message', from: 'user', text: 'Previous message content' }] }]));
      window.WebSocket = class { static OPEN=1; readyState=1; constructor(){setTimeout(()=>this.onopen?.(),30)} send(){} close(){} addEventListener(){} removeEventListener(){} };
    });
    await context.route('http://cartord.test/**', route => {
      const pathname = new URL(route.request().url()).pathname;
      const filename = pathname.startsWith('/assets/') ? pathname.slice(1) : 'index.html';
      return route.fulfill({ body: fs.readFileSync(path.join(__dirname, '../dist', filename)), contentType: filename.endsWith('.js') ? 'text/javascript' : filename.endsWith('.css') ? 'text/css' : 'text/html' });
    });
    const page = await context.newPage();
    await page.route('**/api/v1/**', route => {
      const url = new URL(route.request().url()).pathname;
      const data = url.endsWith('/buyer/me') ? { name: 'Alex', username: 'preview', email: 'preview@example.com', is_verified: true } : url.includes('/preferences') ? { preferred_name: 'Alex', currency: 'NGN', preferences: {}, onboarding_status: 'completed', revision: 1 } : [];
      return route.fulfill({ json: data });
    });
    await page.goto('http://cartord.test/chat');
    await page.getByText('Previous message content', { exact: true }).waitFor();
    for (let i=0; i<2; i++) {
      await page.goto('http://cartord.test/shop');
      await page.getByRole('link', { name: 'Open AI assistant' }).click();
      await page.locator('.chat-starter-card').first().waitFor();
      assert.equal(await page.getByText('Previous message content', { exact: true }).count(), 0);
      assert.equal(await page.getByRole('textbox', { name: 'Message' }).inputValue(), '');
      await page.getByRole('button', { name: 'Previous conversation', exact: true }).click();
      await page.getByText('Previous message content', { exact: true }).waitFor();
    }
    console.log('Chat shortcut opens a fresh conversation on every click and preserves history.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode=1; });
