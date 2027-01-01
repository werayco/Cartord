const assert = require('node:assert/strict');
const { buildSync } = require('esbuild');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');

(async () => {
  const output = buildSync({
    stdin: { contents: `
      import React from 'react';
      import { createRoot } from 'react-dom/client';
      import { readCard } from './src/api/ai';
      import { AssistantCards } from './src/components/chat/AssistantContent';
      const card = readCard({kind:'otp_actions', actions:[
        {label:'Cancel',value:'cancel'}, {label:'Resend OTP',value:'resend'},
        {value:'verify-otp'}, {value:'cancel'}
      ]});
      window.actions = [];
      window.parsedActions = card.actions;
      const root = createRoot(document.getElementById('root'));
      window.renderActions = (active) => root.render(<AssistantCards cards={[card]}
        onChoose={active ? (value) => {window.actions.push(value); window.renderActions(false);} : undefined}/>);
      window.renderActions(true);
    `, resolveDir: process.cwd(), loader: 'tsx' },
    bundle: true, write: false, platform: 'browser', format: 'iife', jsx: 'automatic',
    define: { 'import.meta.env': '{}', 'process.env.NODE_ENV': '"test"' },
  });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE });
  try {
    const page = await browser.newPage();
    await page.setContent('<div id="root"></div>');
    await page.addScriptTag({ content: output.outputFiles[0].text });
    assert.equal(await page.getByRole('button').count(), 2);
    assert.deepEqual(await page.evaluate(() => window.parsedActions.map(a => a.value)), ['cancel', 'resend']);
    await page.getByRole('button', {name:'Cancel', exact:true}).click();
    assert.deepEqual(await page.evaluate(() => window.actions), ['cancel']);
    await page.waitForFunction(() => [...document.querySelectorAll('button')].every(button => button.disabled));
    await page.evaluate(() => window.renderActions(true));
    await page.getByRole('button', {name:'Resend OTP', exact:true}).click();
    assert.deepEqual(await page.evaluate(() => window.actions), ['cancel', 'resend']);
    await page.waitForFunction(() => [...document.querySelectorAll('button')].every(button => button.disabled));
    console.log('OTP card parsing, both button actions, and disabled-state browser checks passed.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
