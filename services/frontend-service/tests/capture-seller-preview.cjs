const {chromium}=require('../node_modules/.checkout-browser/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  const context=await browser.newContext({viewport:{width:1440,height:1080},deviceScaleFactor:1});
  await context.addInitScript(()=>sessionStorage.setItem('cartord.session',JSON.stringify({access:'preview-only',role:'seller',refresh:null})));
  const page=await context.newPage();
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;
   let data={};
   if(path.endsWith('/seller/me')) data={name:'Alex',username:'alex',email:'preview@example.com',is_verified:true};
   else if(path.includes('/preferences')) data={currency:'NGN',preferences:{},onboarding_status:'completed',revision:1};
   else if(path.includes('/inventory/')) data=['Oversized Hoodie Fleece','Organic Whole Bean Coffee','Kids Bunk Bed Twin','Green Tea Bags','Canvas Tote Bag','Wireless Headphones'].map((name,i)=>({sku:'CTD-00'+(i+1),name,unit_price:String([28000,12500,249000,8000,9500,35000][i]),available_quantity:[32,48,4,64,0,18][i],reserved_quantity:[3,2,1,4,0,2][i],images:[]}));
   else if(path.includes('/wallets/seller')) data={balance:'485000.00'};
   await route.fulfill({json:data});
  });
  await page.goto('http://localhost:8081/seller', {waitUntil:'domcontentloaded',timeout:60000});
  await page.getByText('Stock by product',{exact:true}).waitFor();
  await page.evaluate(()=>document.fonts.ready);
  for(const [theme,file] of [['light','auth-seller-dashboard-preview.png'],['dark','auth-seller-dashboard-preview-dark.png']]) {
   await page.evaluate(theme=>document.documentElement.setAttribute('data-theme',theme),theme);
   await page.waitForTimeout(500);
   await page.screenshot({path:'public/'+file});
  }
  console.log('Captured seller dashboard previews using sample data only.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
