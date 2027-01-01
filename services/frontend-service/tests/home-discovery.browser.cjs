const assert = require('node:assert/strict');
const { chromium } = require('../node_modules/.checkout-browser/node_modules/playwright');
(async () => {
 const browser = await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  await page.route('**/api/v1/search/**',route=>route.fulfill({json:[{sku:'SOFA-DEMO',name:'Oak Sofa',unit_price:'50000',available_quantity:2}]}));
  await page.goto('http://localhost:8081/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.getByRole('heading',{name:'Find pieces that fit the way you live'}).waitFor();
  await page.getByRole('button',{name:'Explore sofas',exact:true}).click();
  await page.getByRole('link',{name:'Browse Oak Sofa',exact:true}).waitFor();
  await page.keyboard.press('Escape');
  await page.evaluate(()=>window.scrollTo(0,600));
  await page.waitForFunction(()=>document.querySelector('.home-navbar')?.classList.contains('is-scrolled'));
  await page.setViewportSize({width:390,height:844});
  await page.evaluate(()=>{document.documentElement.setAttribute('data-theme','dark');window.scrollTo(0,0)});
  await page.waitForTimeout(300);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.getByRole('link',{name:'Lighting',exact:true}).click();
  await page.waitForURL('**/shop?q=lamp');
  console.log('Homepage hotspot, sticky navigation, mobile overflow and quick-filter navigation passed.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
