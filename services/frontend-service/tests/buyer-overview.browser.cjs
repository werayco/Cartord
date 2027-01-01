const assert=require('node:assert/strict');
const {chromium}=require('../node_modules/.checkout-browser/node_modules/playwright');
const path=require('node:path');
const os=require('node:os');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  await context.addInitScript(()=>{
   sessionStorage.setItem('cartord.session',JSON.stringify({access:'test-only',role:'buyer',refresh:null}));
   window.WebSocket=class {static OPEN=1;readyState=1;constructor(){setTimeout(()=>this.onopen?.(),30)}send(){}close(){this.readyState=3}addEventListener(){}removeEventListener(){}};
  });
  const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/api/v1/**',route=>{
   const url=new URL(route.request().url()).pathname;
   const data=url.endsWith('/buyer/me')?{name:'Alex',username:'preview',email:'preview@example.com',is_verified:true}:url.includes('/preferences')?{preferred_name:'Alex',currency:'NGN',preferences:{},onboarding_status:'completed',revision:1}:url.endsWith('/items/all')?[{sku:'test-hoodie',name:'Test hoodie',unit_price:'35.00',available_quantity:2,images:[]}]:[];
   return route.fulfill({json:data});
  });
  await page.goto('http://localhost:8081/buyer',{waitUntil:'domcontentloaded',timeout:60000});
  await page.getByRole('heading',{name:'Buy it again'}).waitFor({timeout:60000});
  assert.equal(await page.getByRole('heading',{name:'Shopping activity'}).count(),0);
  await page.getByRole('button',{name:'Add to cart',exact:true}).click();
  await page.getByText('1 in cart',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Increase quantity of Test hoodie'}).click();
  await page.getByText('2 in cart',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Increase quantity of Test hoodie'}).isDisabled(),true);
  await page.getByRole('button',{name:'Decrease quantity of Test hoodie'}).click();
  await page.getByRole('button',{name:'Decrease quantity of Test hoodie'}).click();
  await page.getByRole('button',{name:'Add to cart',exact:true}).waitFor();
  await page.getByRole('button',{name:'Collapse sidebar',exact:true}).click();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.deepEqual(errors,[]);
  console.log('Buyer overview, quantity limits/removal and responsive checks passed.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
