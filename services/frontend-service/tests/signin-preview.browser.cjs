const assert = require('node:assert/strict');
const path = require('node:path');
const os = require('node:os');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');
(async () => {
 const browser = await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://localhost:8081/signin',{waitUntil:'domcontentloaded'});
  await page.getByRole('heading',{name:'Welcome back to Cartord'}).waitFor();
  await page.getByRole('tab',{name:'Seller',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.signin-copy.is-active')?.textContent.includes('Grow your business'));
  assert.equal(await page.getByText('YOUR EVERYDAY MARKETPLACE',{exact:true}).count(),0);
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('.signin-dashboard img')).every(img=>img.complete && img.naturalWidth>0 && img.src.includes('seller-dashboard')));
  await page.getByRole('tab',{name:'Buyer',exact:true}).click();
  await page.getByLabel('Username',{exact:true}).fill('demo');
  await page.getByLabel('Password',{exact:true}).fill('example-only');
  await page.getByRole('button',{name:'Show password'}).click();
  assert.equal(await page.getByLabel('Password',{exact:true}).getAttribute('type'),'text');
  await page.screenshot({path:path.join(os.tmpdir(),'signin-desktop-check.png'),fullPage:true});
  await page.evaluate(()=>document.documentElement.setAttribute('data-theme','dark'));
  await page.waitForFunction(()=>getComputedStyle(document.querySelector('.signin-hero')).color === 'rgb(20, 35, 56)');
  await page.screenshot({path:path.join(os.tmpdir(),'signin-dark-check.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  await page.screenshot({path:path.join(os.tmpdir(),'signin-mobile-check.png'),fullPage:true});
  assert.deepEqual(errors,[]);
  console.log('Role preview sync, password visibility, mobile overflow and browser runtime checks passed.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
