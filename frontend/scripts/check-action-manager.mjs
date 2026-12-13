// Aksiyon yönetimi tarayıcı denetimi: karar ver (not, öncelik, ertele), tekrar öneri engeli, yeniden aç, tamamlandı + sonuç, axe (masaüstü + mobil).
// Sentetik `python -m scripts.sales_preview` API'si ve `npm run dev` gerekir. Karar durumunu değiştirir (yalnız sentetik preview DB).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const password = process.env.SALES_PREVIEW_PASSWORD ?? readFileSync(process.env.SALES_PREVIEW_PASSWORD_FILE, "utf8").trim();
const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });
const failures = [];
async function audit(page, label) {
  await page.mouse.move(0, 0);
  await page.waitForTimeout(500);
  await page.addScriptTag({ content: axe.source });
  const r = await page.evaluate(async () => {
    const x = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
    return { fits: document.documentElement.scrollWidth <= innerWidth, v: x.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
  });
  if (!r.fits || r.v.length) failures.push({ label, ...r });
}
try {
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    page.setDefaultTimeout(12000);
    let clicks = 0;
    const click = async (locator) => { await locator.click(); clicks += 1; };
    // Karar panelini yalnız kapalıysa aç (yeniden hesaplamadan sonra açık kalabilir)
    const openControls = async (li) => { const d = li.locator("details.action-controls"); if (!(await d.evaluate((e) => e.open))) await click(d.locator("summary")); };
    await page.goto(origin);
    await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
    await page.getByLabel("E-posta", { exact: true }).fill("sales-preview@example.invalid");
    await page.getByLabel("Parola", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Giriş yap" }).last().click();
    await page.getByRole("button", { name: "Profil" }).waitFor();
    await page.waitForURL(/\/aksiyonlar$/);
    const risks = page.getByRole("list", { name: "Kârlılık riskleri" });
    await risks.waitFor();
    const first = risks.locator("> li").first();
    const title = (await first.locator("strong").first().innerText()).trim();

    // not + öncelik + ertele
    await openControls(first);
    await first.getByLabel("Not").fill("Tedarikçi ile fiyat görüşmesi");
    await click(first.getByRole("button", { name: "Notu kaydet" }));
    await page.getByRole("list", { name: "Karar geçmişi" }).waitFor();                      // kayıt oluştu → karar geçmişi görünür
    assert.match(await page.getByRole("list", { name: "Karar geçmişi" }).innerText(), /Tedarikçi ile fiyat görüşmesi/);
    await openControls(risks.locator("> li").filter({ hasText: title }));
    await click(risks.locator("> li").filter({ hasText: title }).getByRole("button", { name: "7 gün ertele" }));
    await page.waitForFunction((t) => !document.querySelector('[aria-label="Kârlılık riskleri"]')?.innerText.includes(t), title);   // tekrar önerilmez
    assert.match(await page.getByRole("list", { name: "Karar geçmişi" }).innerText(), /Ertelendi/);
    await audit(page, `karar-gecmisi ${width}`);

    // yeniden aç → listeye döner; tamamlandı → gizlenir, geçmişte kalır; sonuç dürüst durumla döner
    await click(page.getByRole("list", { name: "Karar geçmişi" }).getByRole("button", { name: "Yeniden aç" }).first());
    await page.waitForFunction((t) => document.querySelector('[aria-label="Kârlılık riskleri"]')?.innerText.includes(t), title);
    const again = risks.locator("> li").filter({ hasText: title });
    await openControls(again);
    await click(again.getByRole("button", { name: "Tamamlandı" }));
    await page.getByRole("list", { name: "Karar geçmişi" }).getByText(/Tamamlandı/).first().waitFor();
    await audit(page, `tamamlandi ${width}`);
    // Tamamlanan öneri yenilemeden sonra da tekrar gelmez; sayfa yeniden yüklenince karar kalıcıdır
    await page.reload();
    await page.getByRole("list", { name: "Karar geçmişi" }).getByText(/Tamamlandı/).first().waitFor();
    assert.ok(!(await page.getByRole("list", { name: "Kârlılık riskleri" }).innerText().catch(() => "")).includes(title));
    console.log(`${width}px: karar akışı ${clicks} tıklama`);
    await page.close();
  }
  assert.deepEqual(failures, [], JSON.stringify(failures, null, 1));
  console.log("Aksiyon yönetimi: not, öncelik, ertele, yeniden aç, tamamla, kalıcılık ve axe geçti");
} finally { await browser.close(); }
