// Motor kaynaklı varyantlı katalog akışı (SENTETİK içerik; yalnız izole test DB'sinde "izinli canlı" etiketli): teklifler → katalog → ürün detayı
// → ML (ratingCount yok bildirimi, segment çalışır, regresyon sınırlı) → danışman. Masaüstü + 390 px, axe, konsol hatası.
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });
const failures = [], consoleErrors = [];
async function audit(page, label) {
  await page.mouse.move(0, 0);
  await page.waitForTimeout(400);
  await page.addScriptTag({ content: axe.source });
  const r = await page.evaluate(async () => {
    const x = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
    return { fits: document.documentElement.scrollWidth <= innerWidth, v: x.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
  });
  if (!r.fits || r.v.length) failures.push({ label, ...r });
}
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(25000);
  page.on("console", (m) => { if (m.type() === "error" && !/favicon|403|401|404/.test(m.text())) consoleErrors.push(m.text()); });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
  await page.getByLabel("Kuruluş", { exact: true }).fill("Sentetik Motor");
  await page.getByLabel("E-posta", { exact: true }).fill(`motor-${randomBytes(5).toString("hex")}@example.invalid`);
  await page.getByLabel("Parola", { exact: true }).fill(randomBytes(18).toString("base64url"));
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  await page.getByRole("button", { name: "Profil" }).waitFor();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // 1. teklifler: gerçek modda yalnız izinli-etiketli satırlar; sentetik fixture (F0…) GÖRÜNMEZ
    await page.goto(origin + "/teklifler");
    await page.getByRole("heading", { name: "Marka ve rakipler" }).waitFor();
    await page.getByRole("button", { name: /Ayrıntı: Sentetik Ürün/ }).first().click();
    await page.getByRole("heading", { name: "Varyant V0" }).waitFor();
    await page.getByRole("heading", { name: "Varyant V1" }).waitFor();
    assert.equal(await page.getByText("Sentetik serum").count(), 0, "test fixture'ı gerçek modda görünmemeli");
    const link = page.getByRole("link", { name: /Ürün kataloğunda aç/ }).first();
    await link.waitFor();
    await audit(page, `teklifler-${width}`);
    // 2. katalog: varyantlar ayrı satır; ürün detayı
    await link.click();
    await page.getByRole("heading", { level: 1 }).waitFor();
    assert.match(page.url(), /\/urun\/\d{16}$/);
    await page.getByText(/Sentetik Ürün/).first().waitFor();
    // kardeş varyant: aynı grup_id altındaki diğer varyant listelenir, fiyatlar birleştirilmez
    await page.getByRole("heading", { name: "Aynı ürünün diğer varyantları" }).waitFor();
    const siblingHref = await page.getByRole("heading", { name: "Aynı ürünün diğer varyantları" }).locator('xpath=following::a[contains(@class,"inline-link")][1]').getAttribute("href");
    assert.match(siblingHref ?? "", /^\/urun\/\d{16}$/);
    assert.notEqual(`${origin}${siblingHref}`, page.url(), "kardeş varyant kendisi olmamalı");
    await audit(page, `urun-detay-${width}`);
    await page.goto(origin + "/urunler");
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.getByText("Sentetik Ürün").first().waitFor();
    await audit(page, `katalog-${width}`);
    // Streamlit paritesi: kategori verisi CSV indirme (BOM'lu UTF-8, başlık satırı)
    await page.goto(origin + "/kategoriler");
    await page.getByLabel("Kategori seç").waitFor();
    await page.getByLabel("Kategori seç").selectOption({ index: 1 });
    await page.getByRole("heading", { name: "Popüler ürünler" }).waitFor();
    const [indirme] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "CSV indir" }).first().click()]);
    assert.equal(indirme.suggestedFilename(), "kategori_populer_urunler.csv");
    const csv = (await import("node:fs")).readFileSync(await indirme.path(), "utf8");
    assert.ok(csv.startsWith('\ufeff"Ürün","Marka"'), "CSV BOM + başlık satırı");
    assert.ok(csv.split("\r\n").length >= 2, "CSV veri satırı");
    // 3. ML: ratingCount yok bildirimi, regresyon sınırlı, segmentasyon çalışır
    await page.goto(origin + "/makine-ogrenmesi");
    await page.getByRole("button", { name: /Modelleri çalıştır/ }).first().click();
    await page.getByText(/Eksik alan: değerlendirme sayısı \(ratingCount\)/).waitFor();
    await page.getByText(/reviewCount/).first().waitFor();
    await page.getByText(/Regresyon \(ilgi göstergesi\): sınırlı/).waitFor();
    await page.getByText(/K-Means segmentasyonu: çalışır/).waitFor();
    await audit(page, `ml-${width}`);
    // 4. danışman
    await page.goto(origin + "/danisman");
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForLoadState("networkidle");
    await audit(page, `danisman-${width}`);
    console.log("·", width);
  }
} finally {
  await browser.close();
}
assert.deepEqual(failures, [], JSON.stringify(failures));
assert.deepEqual(consoleErrors, []);
console.log("Motor katalog akışı geçti (sentetik içerik, izole test DB).");
