// Kabul senaryosu (SENTETİK veri, satıcı hesabı BAĞLI DEĞİL): giriş → pazar özeti → kategori → katalog filtre → karşılaştırma → ürün detayı
// → makine öğrenmesi (favori anahtarı, korelasyon) → içerik ısı haritası → AI danışmanı → veri kaynağı kontrol merkezi. Masaüstü + 390 px, axe.
// Çalıştırma: `python -m scripts.mi_preview serve 18030` + `DERMAAI_FRONTEND_API=http://127.0.0.1:18030 npm run dev` + MI_PREVIEW_PASSWORD_FILE=../backups/mi-qa/pw.txt
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const password = process.env.MI_PREVIEW_PASSWORD ?? readFileSync(process.env.MI_PREVIEW_PASSWORD_FILE, "utf8").trim();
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
const step = (m) => console.log("·", m);
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(20000);
  page.on("console", (m) => { if (m.type() === "error" && !/favicon|403|401/.test(m.text())) consoleErrors.push(m.text()); });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByLabel("E-posta", { exact: true }).fill("mi-preview@example.invalid");
  await page.getByLabel("Parola", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Giriş yap" }).last().click();
  await page.getByRole("button", { name: "Profil" }).waitFor();
  step("giriş");

  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // 1. pazar özeti: satıcı bağlamayı zorlamaz
    await page.goto(origin + "/");
    await page.getByRole("heading", { level: 1 }).first().waitFor();
    assert.ok(!(await page.locator("main").innerText()).match(/satıcı hesabınızı bağlayın/i), "pazar özeti satıcı bağlamayı zorunlu kılmamalı");
    await audit(page, `ozet-${width}`);

    // 2. kategori analizi + ısı haritası
    await page.goto(origin + "/kategoriler");
    await page.getByRole("heading", { name: "Kategori karşılaştırması" }).waitFor();
    await page.locator("summary", { hasText: "Ürün adlarında öne çıkan içerikler" }).click();
    await page.getByRole("heading", { name: "Bölge × içerik ısı haritası" }).waitFor();
    const heat = page.locator("table.heatmap");
    assert.ok((await heat.count()) + (await page.getByText("Isı haritası için yeterli veri yok").count()) >= 1, "ısı haritası veya veri yetersizliği mesajı");
    await audit(page, `kategori-${width}`);

    // 3. katalog: ürün detayına git
    await page.goto(origin + "/urunler");
    const link = page.locator("a[href^='/urun/']").first();
    await link.waitFor();
    const href = await link.getAttribute("href");
    await page.goto(origin + href);
    await page.getByRole("heading", { name: "Gözlenen fiyat aralığı ve değişim" }).waitFor();
    await page.getByRole("heading", { name: "Ürün özellikleri ve içerik" }).waitFor();
    await page.getByRole("heading", { name: "Kategori içindeki konum" }).waitFor();
    await page.getByText(/Veri modelinde henüz yok: ürün görseli, ürün açıklaması/).waitFor();
    await audit(page, `urun-detay-${width}`);
    step(`ürün detayı ${width}`);

    // 4. makine öğrenmesi: favori anahtarı + korelasyon
    await page.goto(origin + "/makine-ogrenmesi");
    const fav = page.getByLabel(/Favori sayısını modele kat/);
    await fav.check();
    await page.getByRole("button", { name: "Modelleri çalıştır" }).click();
    await page.getByRole("heading", { name: "Model doğrulaması" }).waitFor();
    const body = await page.locator("main").innerText();
    assert.ok(/Spearman korelasyonu/.test(body) || /en az \d+ uygun ürün|yetersiz/i.test(body), "korelasyon tablosu ya da veri yetersizliği gerekçesi");
    await audit(page, `ml-${width}`);
    step(`ML ${width}`);

    // 5. AI danışmanı
    await page.goto(origin + "/danisman");
    await page.getByRole("heading", { level: 1 }).first().waitFor();
    await page.waitForTimeout(800);
    await audit(page, `danisman-${width}`);

    // 6. veri kaynağı kontrol merkezi
    await page.goto(origin + "/veri-toplama");
    await page.getByRole("heading", { name: "Trendyol web toplayıcı durumu" }).waitFor();
    await page.getByRole("heading", { name: "Toplama kontrolü" }).waitFor();
    await page.getByRole("heading", { name: "Bağımsız Trendyol motoru aktarımı" }).waitFor();
    await page.getByText("Sentetik (test)").first().waitFor();
    await page.getByRole("heading", { name: "Görev geçmişi" }).waitFor();
    // Bağımsız motorun status.json paneli: DERMAAI_MOTOR_KLASOR tanımlıysa canlı alanlar, değilse "bağlı değil".
    await page.getByRole("heading", { name: "Bağımsız Trendyol motoru durumu" }).waitFor();
    if (process.env.MI_EXPECT_ENGINE) {
      await page.getByText("Sentetik test verisi (gerçek Trendyol verisi değil)").waitFor();
      for (const label of ["Çalışma durumu", "Son tarama", "Sonraki görev", "Ürün sayısı"]) await page.getByText(label, { exact: true }).waitFor();
      await page.getByRole("heading", { name: "Motor hata kayıtları" }).waitFor();
    }
    await page.getByRole("heading", { name: "Hata geçmişi" }).waitFor();
    await page.getByRole("heading", { name: "Kategori kapsamı" }).waitFor();
    assert.match(await page.locator("main").innerText(), /Kapalı \(izin bekliyor\)/, "canlı izin kapalı görünmeli");
    await audit(page, `kontrol-merkezi-${width}`);
    step(`kontrol merkezi ${width}`);
  }
} finally {
  await browser.close();
}
assert.deepEqual(consoleErrors, [], "konsol hataları");
assert.deepEqual(failures, [], JSON.stringify(failures, null, 1));
console.log("Kabul senaryosu geçti (sentetik veri; gerçek Trendyol verisi DEĞİL).");
