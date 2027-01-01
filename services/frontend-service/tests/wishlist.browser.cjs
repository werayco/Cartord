const assert = require('node:assert/strict');
const { build } = require('esbuild');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
(async () => {
  const output = await build({
    stdin: { contents: `
      import React from 'react';
      import { createRoot } from 'react-dom/client';
      import { ShopProvider, useShop } from './src/context/ShopContext';
      const product = {sku:'CTD-1', name:'Chair', unit_price:'10.00', available_quantity:5, reserved_quantity:0, images:[], description:''};
      function View() {
        const shop = useShop();
        return <><span id="count">{shop.wishlist.length}</span><button disabled={shop.wishlistLoading} onClick={() => shop.toggleWish(product)}>Toggle</button><button onClick={shop.reloadWishlist}>Reload</button></>;
      }
      const root = createRoot(document.getElementById('root'));
      window.renderShop = () => root.render(<ShopProvider key={window.account}><View /></ShopProvider>);
      window.renderShop();
    `, resolveDir: process.cwd(), loader: 'tsx' },
    plugins: [{ name:'fixtures', setup(build) {
      build.onResolve({filter:/AuthContext$/}, () => ({path:'auth',namespace:'fixture'}));
      build.onResolve({filter:/api\/wishlist$/}, () => ({path:'wishlist',namespace:'fixture'}));
      build.onLoad({filter:/.*/,namespace:'fixture'}, args => ({contents: args.path === 'auth' ? `export const useAuth = () => ({user:{username:window.account},role:'buyer',status:'authed'});` : `
        export const wishlistApi = {
          list: async () => [...(window.saved[window.account] || [])],
          save: async sku => { if(window.fail) throw Error('Save failed'); window.saved[window.account] = [{sku,name:'Chair',unit_price:'10.00',available_quantity:5,images:[]}]; },
          remove: async sku => { if(window.fail) throw Error('Remove failed'); window.saved[window.account] = []; }
        };
      `}));
    }}],
    bundle:true,write:false,platform:'browser',format:'iife',jsx:'automatic',
    define:{'import.meta.env':'{}','process.env.NODE_ENV':'"test"'},
  });
  const browser = await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE});
  try {
    const page = await browser.newPage();
    await page.route('http://wishlist.test/', route => route.fulfill({contentType:'text/html',body:'<div id="root"></div>'}));
    await page.goto('http://wishlist.test/');
    await page.evaluate(() => { window.saved={}; window.account='buyer-a'; });
    await page.addScriptTag({content:output.outputFiles[0].text});
    const count = async value => page.waitForFunction(value => document.querySelector('#count')?.textContent === value, value);
    await count('0');
    await page.getByRole('button',{name:'Toggle',exact:true}).click();
    await count('1');
    await page.getByRole('button',{name:'Reload',exact:true}).click();
    await page.waitForFunction(() => !document.querySelector('button').disabled);
    await count('1');
    await page.evaluate(() => { window.account='buyer-b'; window.renderShop(); });
    await count('0');
    await page.evaluate(() => { window.account='buyer-a'; window.renderShop(); });
    await count('1');
    await page.evaluate(() => { window.fail=true; });
    await page.getByRole('button',{name:'Toggle',exact:true}).click();
    await page.getByRole('alert').waitFor();
    assert.equal(await page.locator('#count').textContent(),'1');
    await page.evaluate(() => { window.fail=false; });
    await page.getByRole('button',{name:'Toggle',exact:true}).click();
    await count('0');
    console.log('Wishlist save, reload persistence, account isolation, failure feedback and removal passed.');
  } finally { await browser.close(); }
})().catch(error => {console.error(error);process.exitCode=1;});

