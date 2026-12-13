// Pazar istihbaratı uçtan uca kabul (SENTETİK veri, satıcı hesabı BAĞLI DEĞİL): `python -m scripts.mi_preview serve` + `npm run dev` (gerçek mod, 5173).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const password = process.env.MI_PREVIEW_PASSWORD ?? readFileSync(process.env.MI_PREVIEW_PASSWORD_FILE, "utf8").trim();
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
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(15000);
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByLabel("E-posta", { exact: true }).fill("mi-preview@example.invalid");
  await page.getByLabel("Parola", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Giriş yap" }).last().click();
  await page.getByRole("button", { name: "Profil" }).waitFor();

  // MI7: menü pazar istihbaratı odaklı, satış analitiği isteğe bağlı ayrı bölüm
  await page.goto(origin + "/");
  const nav = page.getByRole("navigation", { name: "Ana navigasyon" });
  await nav.waitFor();
  const labels = await nav.locator(".nav-label").allInnerTexts();
  assert.deepEqual(labels.slice(0, 2), ["Pazar istihbaratı", "Satış analitiği (isteğe bağlı)"], `menü grupları: ${labels}`);
  assert.equal((await nav.locator(".nav-label").first().evaluate((el) => el.nextElementSibling?.textContent ?? "")).startsWith("Pazar özeti"), true);

  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // Satıcı hesabı OLMADAN pazar özeti ve kalite şeridi
    await page.goto(origin + "/");
    await page.getByRole("heading", { level: 1, name: "Pazar özeti" }).waitFor();
    await page.getByText(/kalite skoru \d+([.,]\d+)?\/100/).first().waitFor();
    assert.ok(await page.getByText("Gözlenen katalog pazarın tamamı değildir").first().isVisible());
    await audit(page, `pazar-ozeti-${width}`);

    // MI2/MI6: kategori gezgini
    await page.goto(origin + "/kategoriler");
    await page.getByRole("heading", { level: 1, name: "Kategori analizi" }).waitFor();
    const secim = page.getByLabel("Kategori seç");
    await secim.waitFor();
    const secenekler = await secim.locator("option").allInnerTexts();
    assert.ok(secenekler.some((x) => x.startsWith("Yüz Bakımı (")) && secenekler.some((x) => x.includes("Serum")), `ağaç seçenekleri: ${secenekler.slice(0, 6)}`);
    await secim.selectOption({ index: secenekler.findIndex((x) => x.startsWith("Yüz Bakımı (")) });
    await page.getByRole("heading", { name: "Marka rekabeti" }).waitFor();
    for (const baslik of ["Popüler ürünler", "Fırsat", "Fiyat değişimi ve yeni ürünler", "Müşteri şikâyetleri"]) await page.getByRole("heading", { name: baslik }).waitFor();
    assert.ok(await page.getByText("Koku").first().isVisible(), "şikâyet teması görünmeli");
    await audit(page, `kategori-${width}`);

    // Ürün detayı: Trendyol bağlantısı, teklifler, geçmiş, benzer ürünler
    const ac = page.getByRole("link", { name: "Aç", exact: true }).first();
    await ac.scrollIntoViewIfNeeded();
    await ac.click();
    await page.waitForURL(/\/urun\/\d+$/);
    await page.getByRole("heading", { name: "Satıcı teklifleri" }).waitFor();
    for (const baslik of ["Fiyat geçmişi", "Müşteri yorumları", "Kategori içindeki konum", "Benzer ürünler"]) await page.getByRole("heading", { name: baslik }).waitFor();
    assert.ok(await page.getByRole("link", { name: "Trendyol'da aç" }).getAttribute("href").then((h) => h?.startsWith("https://www.trendyol.com/")));
    assert.ok(await page.getByText(/son güncelleme 2026-12-03/).first().isVisible(), "son güncelleme görünmeli");
    await audit(page, `urun-detay-${width}`);

    // Karşılaştırma satıcı hesabı gerektirmez
    await page.goto(origin + "/urunler");
    await page.getByRole("heading", { level: 1, name: "Ürün kataloğu" }).waitFor();
    const kutular = page.getByRole("checkbox", { name: /Karşılaştırmaya ekle/ });
    await kutular.nth(0).check();
    await kutular.nth(1).check();
    await page.getByRole("heading", { name: "Ürün karşılaştırma" }).waitFor();
    await audit(page, `katalog-karsilastirma-${width}`);

    // Rakip / Marka analizi
    await page.goto(origin + "/rakipler");
    await page.getByRole("heading", { level: 1, name: "Rakip analizi" }).waitFor();
    await page.getByLabel("Marka 1").selectOption({ index: 1 });
    await page.getByLabel("Marka 2").selectOption({ index: 2 });
    await page.getByRole("heading", { name: "Seçilen markalar" }).waitFor();
    await audit(page, `rakipler-${width}`);

    // Makine öğrenmesi (Apriori, K-Means, Regresyon)
    await page.goto(origin + "/makine-ogrenmesi");
    await page.getByRole("heading", { level: 1, name: "Makine öğrenmesi" }).waitFor();
    await page.getByRole("button", { name: "Modelleri çalıştır" }).click();
    await page.getByRole("heading", { name: "Model doğrulaması" }).waitFor();
    await page.getByRole("heading", { name: /Benzer ürün grupları/ }).waitFor();
    await audit(page, `ml-${width}`);

    // AI pazar danışmanı (satıcı hesabı olmadan soru/odak + pazar karar soruları)
    await page.goto(origin + "/danisman");
    await page.getByRole("heading", { level: 1, name: "AI danışmanı" }).waitFor();
    await page.getByRole("heading", { name: "Pazar karar soruları" }).waitFor();
    await page.getByLabel("Pazar sorunuz").fill("Pazarda fiyat ve kampanya durumu nasıl?");
    await page.getByRole("button", { name: "Analiz et" }).click();
    await page.getByRole("heading", { name: "Kanıta dayalı içgörüler" }).waitFor();
    await audit(page, `danisman-${width}`);

    // Yorum ve duygu analizi
    await page.goto(origin + "/yorum-analizi");
    await page.getByRole("heading", { level: 1, name: "Yorum analizi" }).waitFor();
    await page.getByLabel("Yorumlar").fill("5 | Harika nemlendiriyor, hızlı emiliyor\n3 | Normal ürün\n1 | Cildimi tahriş etti ve kargo geç geldi");
    await page.getByRole("button", { name: "Analiz et" }).click();
    await page.getByRole("heading", { name: "Duygu dağılımı" }).waitFor();
    await page.getByRole("heading", { name: "Öncelikli sorunlar" }).waitFor();
    await audit(page, `yorum-duygu-${width}`);

    // Veri toplama: Trendyol web toplayıcı durumu
    await page.goto(origin + "/veri-toplama");
    await page.getByRole("heading", { level: 1, name: "Veri toplama" }).waitFor();
    await page.getByRole("heading", { name: "Trendyol web toplayıcı durumu" }).waitFor();
    await page.getByText(/Kapalı \(izin bekliyor\)/).first().waitFor();
    await audit(page, `veri-toplama-${width}`);
  }
} finally {
  await browser.close();
}
assert.deepEqual(failures, [], JSON.stringify(failures, null, 1));
console.log("check-market-intel: tamam");
