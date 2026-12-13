// Teklifler sayfası kabulü (SENTETİK motor çıktısı). EXPECT_MODE=gercek → sentetik veri GÖRÜNMEMELİ (boş durum); EXPECT_MODE=demo → ürün/varyant/satıcı/geçmiş görünür.
// Çalıştırma: mi_preview API (18030) + `DERMAAI_FRONTEND_ENV=demo|gercek DERMAAI_FRONTEND_API=http://127.0.0.1:18030 npm run dev`; MI_PREVIEW_PASSWORD_FILE=../backups/mi-qa/pw.txt
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const expect = process.env.EXPECT_MODE ?? "demo";
const password = process.env.MI_PREVIEW_PASSWORD ?? readFileSync(process.env.MI_PREVIEW_PASSWORD_FILE, "utf8").trim();
const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });
const failures = [], consoleErrors = [];
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(20000);
  page.on("console", (m) => { if (m.type() === "error" && !/favicon|403|401|404/.test(m.text())) consoleErrors.push(m.text()); });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  if (expect === "demo") {                                                           // demo ortamı deneme hesabıyla açılır (izole sentetik kayıt)
    await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
    await page.getByLabel("Kuruluş", { exact: true }).fill("Sentetik Teklif");
    await page.getByLabel("E-posta", { exact: true }).fill(`offers-${randomBytes(5).toString("hex")}@example.invalid`);
    await page.getByLabel("Parola", { exact: true }).fill(randomBytes(18).toString("base64url"));
    await page.getByRole("button", { name: "Hesap oluştur" }).click();
  } else {
    await page.getByLabel("E-posta", { exact: true }).fill("mi-preview@example.invalid");
    await page.getByLabel("Parola", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Giriş yap" }).last().click();
  }
  await page.getByRole("button", { name: "Profil" }).waitFor();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(origin + "/teklifler");
    await page.getByRole("heading", { name: "Trendyol teklifleri" }).first().waitFor();
    if (expect === "gercek") {
      await page.getByText(/Henüz izinli canlı toplama verisi yok/).waitFor();
      assert.equal(await page.getByText("Sentetik Ürün").count() + await page.getByText("Sentetik serum").count(), 0, "sentetik veri gerçek modda görünmemeli");
    } else {
      await page.getByRole("heading", { name: "Kategori ve alt kategori" }).waitFor();
      await page.getByRole("heading", { name: "Marka ve rakipler" }).waitFor();
      await page.getByRole("heading", { name: "Fiyat değişimleri" }).waitFor();
      await page.getByText("Satıcı fiyat aralığı (₺)").first().waitFor();
      await page.getByRole("button", { name: /Ayrıntı: .* F2-L/ }).click();            // ikinci SKU: varyantlar ezilmedi
      await page.getByRole("heading", { name: "Varyant F2", exact: true }).waitFor();
      await page.getByRole("heading", { name: "Varyant F2-L" }).waitFor();
      await page.getByText("Yorum sayısı (reviewCount)").first().waitFor();
      await page.getByText("Değerlendirme sayısı (ratingCount)").first().waitFor();
      await page.getByRole("button", { name: /Ayrıntı: .* F1$/ }).click();             // çok satıcılı: iki satıcı ayrı satır
      await page.getByRole("cell", { name: "Örnek B" }).first().waitFor();
      await page.getByText("Sentetik (test)").first().waitFor().catch(() => {});
    }
    await page.mouse.move(0, 0);
    await page.waitForTimeout(400);
    await page.addScriptTag({ content: axe.source });
    const r = await page.evaluate(async () => {
      const x = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
      return { fits: document.documentElement.scrollWidth <= innerWidth, v: x.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
    });
    if (!r.fits || r.v.length) failures.push({ width, ...r });
    console.log("·", expect, width);
  }
} finally {
  await browser.close();
}
assert.deepEqual(failures, [], JSON.stringify(failures));
assert.deepEqual(consoleErrors, []);
console.log(`Teklifler kabulü geçti (${expect}; sentetik veri).`);
