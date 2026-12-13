import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_QUALITY_ORIGIN ?? "https://127.0.0.1:5184";
assert.equal(new URL(origin).hostname, "127.0.0.1");
assert.equal(new URL(origin).protocol, "https:");
assert.equal((await fetch(origin + "/api/session/ortam").then((r) => r.json())).mode, "demo");
assert.equal((await fetch(origin + "/api/hazir").then((r) => r.json())).sema_surumu, "0016");
const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });
const routes = ["/", "/kategoriler", "/rakipler", "/urunler", "/fiyat-takibi", "/firsatlar", "/satis",
  "/aksiyonlar", "/fiyat-kar", "/yorum-analizi", "/makine-ogrenmesi", "/danisman", "/teklifler", "/icerik-kutuphanesi", "/kaynaklar", "/veri-toplama", "/veri-isleme", "/gorsellestirme", "/raporlar", "/hesap", "/yonetim"];
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, ignoreHTTPSErrors: true });
  page.setDefaultTimeout(12000);
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
  await page.getByLabel("Kuruluş", { exact: true }).fill("Sentetik Faz 7");
  await page.getByLabel("E-posta", { exact: true }).fill(`quality-${randomBytes(5).toString("hex")}@example.invalid`);
  await page.getByLabel("Parola", { exact: true }).fill(randomBytes(18).toString("base64url"));
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  await page.getByRole("button", { name: "Profil" }).waitFor();
  const failures = [];
  for (const [width, theme, scope] of [[390, "light", routes], [1440, "dark", routes], [768, "light", ["/", "/urunler", "/hesap", "/raporlar"]]]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of scope) {
      await page.goto(origin + path);
      const toggle = page.getByRole("button", { name: theme === "dark" ? "Koyu temaya geç" : "Açık temaya geç" });
      if (await toggle.count()) await toggle.click();
      await page.getByRole("heading", { level: 1 }).waitFor();
      await page.waitForLoadState("networkidle");
      assert.notEqual(await page.getByRole("heading", { level: 1 }).innerText(), "Sayfa bulunamadı");
      await page.addScriptTag({ content: axe.source });
      const result = await page.evaluate(async () => {
        const result = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
        return { fits: document.documentElement.scrollWidth <= innerWidth, violations: result.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
      });
      if (!result.fits || result.violations.length) failures.push({ width, theme, path, ...result });
    }
    console.log(`${width}px ${theme}: ${scope.length} route checks`);
  }
  await page.goto(origin + "/urunler");
  const table = page.getByRole("table");
  const products = table.locator("tbody tr");
  await products.first().waitFor();
  assert.equal(await products.count(), 10);
  const before = await products.first().innerText();
  await page.getByRole("button", { name: "Sonraki", exact: true }).focus();
  await page.keyboard.press("Enter");
  await page.getByText("Sayfa 2", { exact: true }).waitFor();
  assert.notEqual(await products.first().innerText(), before);
  // ürün karşılaştırma: 2–4 seçim, uyarılar, en çok 4 ürün, temizle
  const picks = page.getByRole("checkbox", { name: /Karşılaştırmaya ekle/ });
  await picks.nth(0).check();
  await page.getByText("Karşılaştırma için bir ürün daha işaretleyin.").waitFor();
  await picks.nth(1).check();
  await page.getByRole("heading", { name: "Ürün karşılaştırma" }).waitFor();
  await page.getByRole("table", { name: /Seçilen ürünler/ }).waitFor();
  assert.match(await page.getByRole("table", { name: /Seçilen ürünler/ }).innerText(), /Birim fiyat[\s\S]*Puan[\s\S]*Ayırt edici içerik/);
  assert.match(await page.getByText(/Satış adedi ve ciro katalogda yoktur/).first().innerText(), /gösterilmez/);
  await picks.nth(2).check(); await picks.nth(3).check();
  assert.equal(await picks.nth(4).isDisabled(), true);                       // en çok 4 ürün
  await page.getByRole("button", { name: "Seçimi temizle" }).click();
  await page.getByRole("heading", { name: "Ürün karşılaştırma" }).waitFor({ state: "detached" });
  await page.goto(origin + "/raporlar");
  await page.getByText("Planlı raporlar", { exact: true }).click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı aç" }).click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı durdur" }).waitFor();
  await page.reload();
  await page.getByText("Planlı raporlar", { exact: true }).click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı durdur" }).click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı aç" }).waitFor();
  assert.deepEqual(failures, []);
} finally {
  await browser.close();
}
