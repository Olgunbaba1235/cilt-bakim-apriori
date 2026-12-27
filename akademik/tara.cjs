const {chromium}=require(require.resolve('playwright-core',{paths:[__dirname,__dirname+'/../frontend']}));
const {spawn}=require('node:child_process');
const assert=require('node:assert');
(async()=>{
const port=18746;
const app=spawn(process.env.PYTHON||'.venv/Scripts/python.exe',['-m','streamlit','run','akademik/merkez.py','--server.address=127.0.0.1','--server.port='+port,'--server.headless=true','--browser.gatherUsageStats=false'],{stdio:'inherit',windowsHide:true});
let browser;
try{
browser=await chromium.launch({headless:true});
const p=await browser.newPage({viewport:{width:1400,height:950}});
p.setDefaultTimeout(60000);
const errors=[];
p.on('pageerror',e=>errors.push(e.message));
for(let i=0;i<60;i++){
try{await p.goto('http://127.0.0.1:'+port);break}catch{await p.waitForTimeout(1000)}
}
const labels=p.locator('[data-testid=stSidebar] [role=radiogroup] label');
await labels.first().waitFor();
assert.equal(await labels.count(),10);
async function check(){
await p.waitForTimeout(550);
if(await p.locator('[data-testid=stException]').count())throw Error(await p.locator('[data-testid=stException]').first().innerText());
assert.deepEqual(errors,[]);
}
for(let i=0;i<10;i++){
const title=(await labels.nth(i).innerText()).trim();
await labels.nth(i).click();
await p.getByRole('heading',{name:title,exact:true}).waitFor();
await check();
if(i===0){
await p.getByRole('textbox').first().fill('balea');
await p.keyboard.press('Enter');
await check();
}
if(i===3){
for(let j=1;j<10;j++){
await p.locator('[data-testid=stSelectbox]').first().click();
const opt=p.getByRole('option').nth(j);
const q=(await opt.innerText()).replace(/^\d+\.\s*/,'').trim();
await opt.click();
await p.getByRole('heading',{name:q,exact:true}).waitFor();
await check();
console.log('Q',j+1);
}
}
if(i>=2){await p.locator('canvas, [data-testid*=ECharts] svg').first().waitFor();await check()}
if(i===8)await p.getByText('Aynı kategorideki en yakın ürünler',{exact:true}).waitFor();
if(i===9){
const download=p.waitForEvent('download');
await p.getByText('Rapor.pdf',{exact:true}).click();
assert.equal((await download).suggestedFilename(),'Rapor.pdf');
console.log('PDF OK');
}
console.log('OK',title);
}
await p.close();
}finally{if(browser)await browser.close();app.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})