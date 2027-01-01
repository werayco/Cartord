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
   const data=url.endsWith('/buyer/me')?{name:'Alex',username:'preview',email:'preview@example.com',is_verified:true}:url.includes('/preferences')?{preferred_name:'Alex',currency:'NGN',preferences:{},onboarding_status:'completed',revision:1}:[];
   return route.fulfill({json:data});
  });
  await page.goto('http://localhost:8081/chat',{waitUntil:'domcontentloaded',timeout:60000});
  await page.locator('.chat-starter-card').first().waitFor();
  assert.equal(await page.locator('.chat-starter-card').count(),4);
  assert.equal(await page.getByRole('heading',{name:'AI Assistant',exact:true}).count(),0);
  await page.getByRole('button',{name:'Collapse chat sidebar',exact:true}).click();
  const railToggle=page.getByRole('button',{name:'Open sidebar',exact:true});
  await railToggle.waitFor();
  await railToggle.hover();
  assert.equal(await page.locator('.chat-rail-expand').evaluate(el=>getComputedStyle(el).opacity),'1');
  assert.equal(await page.locator('.chat-rail-mark').evaluate(el=>getComputedStyle(el).opacity),'0');
  await railToggle.click();
  await page.getByRole('button',{name:'Collapse chat sidebar',exact:true}).waitFor();
  await page.getByRole('button',{name:'Wallet & transfers I want to make a transfer'}).click();
  assert.equal(await page.getByRole('textbox',{name:'Message'}).inputValue(),'I want to make a transfer');
  await page.waitForFunction(()=>!document.querySelector('.chat-send-button').disabled);
  await page.evaluate(()=>document.documentElement.setAttribute('data-theme','dark'));
  await page.screenshot({path:path.join(os.tmpdir(),'cartord-chat-refresh.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.getByRole('button',{name:'Returns & help How do I return an item?'}).click();
  assert.equal(await page.getByRole('textbox',{name:'Message'}).inputValue(),'How do I return an item?');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.setViewportSize({width:1440,height:1000});
  await page.goto('http://localhost:8081/buyer',{waitUntil:'domcontentloaded',timeout:60000});
  await page.getByRole('button',{name:'Collapse sidebar',exact:true}).click();
  const dashboardToggle=page.getByRole('button',{name:'Open sidebar',exact:true});
  await dashboardToggle.hover();
  assert.equal(await page.locator('#dashboard-sidebar .chat-rail-expand').evaluate(el=>getComputedStyle(el).opacity),'1');
  await page.waitForFunction(()=>document.querySelector('#dashboard-sidebar').getBoundingClientRect().width===72);
  await page.locator('#dashboard-sidebar').getByRole('link',{name:'My Orders',exact:true}).click();
  await page.waitForURL('**/buyer/orders');
  await dashboardToggle.click();
  await page.getByRole('button',{name:'Collapse sidebar',exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('Four starter cards, draft selection, active send state, mobile layout and runtime checks passed. No messages sent.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
