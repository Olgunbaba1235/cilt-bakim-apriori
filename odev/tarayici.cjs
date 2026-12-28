const {chromium}=require('../frontend/node_modules/playwright-core')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({timeout:15000})
 const page=await browser.newPage({viewport:{width:1440,height:1000}})
 const base='backups/odev2812/'
 page.setDefaultTimeout(15000)
 const text=s=>page.getByText(s,{exact:true}).first()
 const wait=async()=>{await page.waitForTimeout(1100);assert.equal(await page.locator('[data-testid=stException]').count(),0)}
 try {
 await page.goto('http://127.0.0.1:8654')
 await text('864').waitFor()
 for(const [i,title] of ['Genel Bakış','Ürün İnceleme','Marka Karşılaştırma','Veri Analizi ve Apriori','Raporlar'].entries()){
   if(i)await text(title).click()
   await page.getByRole('heading',{name:title,exact:true}).waitFor()
   await wait()
   await page.locator('.js-plotly-plot').first().waitFor()
   await page.locator('[data-testid=stDataFrame]').first().waitFor()
   console.log(title,await page.locator('.js-plotly-plot').evaluateAll(nodes=>nodes.map(n=>n.calcdata[0].length)))
   if(i===0){
     await page.screenshot({path:base+'ekran.png'})
     for(const [j,name,count] of [[0,'Cilt Bakım Seti','108'],[1,'NIVEA','31']]){
       const box=page.locator('input[role=combobox]').nth(j)
       await box.fill(name);await box.press('Enter');await wait();await text(count).waitFor()
       await box.press('Backspace');await box.press('Escape');await wait();await text('864').waitFor()
     }
     for(const [j,value,reset] of [[0,'10','8900'],[1,'90000','0']]){
       const box=page.getByRole('spinbutton').nth(j)
       await box.fill(value);await box.press('Enter');await wait()
       await page.getByText(/Eşleşen ürün yok/).waitFor()
       await box.fill(reset);await box.press('Enter');await wait();await text('864').waitFor()
     }
   }
   if(i===1){
     const box=page.getByRole('textbox',{name:/Ürün adında/})
     await box.fill('Atoderm AD Intensive Balm');await box.press('Enter');await wait()
     for(const s of ['Puan','Fayda','Fiyat']){await text(s).click();await wait()}
     assert.equal(await page.locator('.js-plotly-plot').first().evaluate(n=>n.data[0].y.length),2)
   }
   if(i===2){
     await page.locator('input[role=combobox]').last().click()
     await page.getByRole('option',{name:'Medyan'}).click();await wait()
   }
   if(i===3){
     await text('Kural eşikleri').click()
     for(const slider of await page.getByRole('slider').all()){await slider.press('ArrowRight');await wait()}
   }
   if(i===4)for(const label of ['PDF indir','Excel indir']){
     const event=page.waitForEvent('download')
     await text(label).click()
     const file=await event
     await file.saveAs(base+file.suggestedFilename())
     console.log(file.suggestedFilename())
   }
 }
 }catch(e){console.log((await page.locator('body').innerText()).slice(0,900));throw e}
 finally{await page.close();await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
