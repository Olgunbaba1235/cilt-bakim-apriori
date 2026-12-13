// Uçtan uca müşteri senaryosu (tek kesintisiz tarayıcı oturumu): kayıt → onboarding → CSV ile veri (API bağlantısı YOK) → maliyet → satış/kâr → reklam
// → bugün ne yapmalı → rakip (boş durum) → AI danışmanı → hakediş mutabakatı → yönetici raporu.
// Ortam: `python -m scripts.e2e_customer_env serve <geçici.db> 18011` + `DERMAAI_FRONTEND_API=http://127.0.0.1:18011 npm run dev` (gerçek mod, 5173).
// Tamamen sentetik ve izoledir; hiçbir dış API çağrılmaz. SQLITE yolu: E2E_DB.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import axe from "axe-core";
import { chromium } from "playwright-core";

const origin = process.env.DERMAAI_PREVIEW_ORIGIN ?? "http://127.0.0.1:5173";
const db = process.env.E2E_DB;
assert.ok(db, "E2E_DB (sqlite yolu) gerekli");
const email = `e2e-${randomBytes(4).toString("hex")}@example.invalid`;
const password = randomBytes(18).toString("base64url");
const py = (cmd) => execFileSync(process.env.PYTHON ?? "python", ["-m", "scripts.e2e_customer_env", cmd, db, email], { cwd: "..", encoding: "utf8" }).trim();

// --- sentetik dosyalar: 12 hafta sipariş (KREM reklamla büyür, ZARAR zarar eder), maliyet, haftalık reklam, hakediş
const HARCAMA = [200, 600, 300, 800, 250, 700, 400, 900, 350, 650, 450, 850];
const day = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
const orders = ["Sipariş Numarası;Sipariş Tarihi;Barkod;Ürün Adı;Adet;Birim Fiyat;Sipariş Durumu"];
let no = 0;
HARCAMA.forEach((h, k) => {
  const ago = HARCAMA.length - 1 - k;
  for (let j = 0; j < 10 + Math.round(h / 50); j++) { no++; orders.push(`A${no};${day(7 * ago + (j % 6))};KREM;E2E Krem 50 ml;1;120,00;Teslim Edildi`); }
});
for (let j = 0; j < 30; j++) { no++; orders.push(`Z${no};${day(j % 25)};ZARAR;E2E Zararlı Ürün;1;90,00;Teslim Edildi`); }
orders.push("BOZUK1;tarih-degil;KREM;E2E Krem 50 ml;1;120;Teslim Edildi");                 // hatalı satır raporlanmalı
const costs = "Barkod;Birim Maliyet;Komisyon;Kargo;KDV;Stok\nKREM;20;10;;;4000\nZARAR;100;10;;;500\n";
const spend = ["barkod;tur;bas;bit;harcama"];
HARCAMA.forEach((h, k) => { const ago = HARCAMA.length - 1 - k; spend.push(`KREM;reklam;${day(7 * ago + 6)};${day(7 * ago)};${h}`); });
spend.push(`ZARAR;reklam;${day(27)};${day(0)};400`);
const settlement = "siparis_no;tur;tutar\nA1;hakedis;120\nA1;komisyon;12\nZ1000;hakedis;90\n";   // A1: kargo girilmedi (beklenen=hesaplanabilir; kargo 0 girilmedi→ eksik parametre sayılır)
const file = (name, text) => ({ name, mimeType: "text/csv", buffer: Buffer.from(text, "utf8") });

const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });
const failures = [];
async function audit(page, label) {
  await page.mouse.move(0, 0); await page.waitForTimeout(400);
  await page.addScriptTag({ content: axe.source });
  const r = await page.evaluate(async () => {
    const x = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
    return { fits: document.documentElement.scrollWidth <= innerWidth, v: x.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
  });
  if (!r.fits || r.v.length) failures.push({ label, ...r });
}
async function upload(page, type, f, expectSave) {
  await page.getByText("Dosyadan veri aktar (CSV / Excel)").click();
  await page.getByLabel("Veri türü").selectOption(type);
  await page.locator('input[type="file"]').setInputFiles(f);
  await page.getByText("Geçerli satır").first().waitFor();                                  // önizleme (henüz kayıt yok)
}
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(15000);
  const external = [];
  page.on("request", (r) => { const u = new URL(r.url()); if (!["127.0.0.1", "localhost"].includes(u.hostname)) external.push(r.url()); });

  // 1) Kayıt
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
  await page.getByLabel("Kuruluş", { exact: true }).fill("E2E Kozmetik");
  await page.getByLabel("E-posta", { exact: true }).fill(email);
  await page.getByLabel("Parola", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  await page.getByRole("button", { name: "Profil" }).waitFor();

  // 2) Onboarding: rehber görünür; başlangıç planında satıcı özellikleri kapalı ve nedeni söylenir
  await page.getByText("Çalışma alanınızı hazırlayın").waitFor();
  await page.goto(origin + "/aksiyonlar");
  await page.getByRole("heading", { level: 1, name: "Bugün ne yapmalı" }).waitFor();
  await page.getByText(/Professional/).first().waitFor();                                     // plan yetkisi yok → açık açıklama, çökme yok

  // 3) Plan: ödeme sağlayıcısı yok; test hesabı arka planda Professional'a geçirilir (billing.odeme_onayla), sonra oturum yenilenir
  assert.equal(py("upgrade"), "ok");
  await page.goto(origin + "/");
  await page.waitForURL(/\/aksiyonlar$/);                                                    // satıcı planı → ilk ekran "Bugün ne yapmalı"
  await page.getByText(/Gerçek satış verisi yok/).waitFor();                                 // veri yok: uydurma sonuç yok
  await page.getByRole("link", { name: /Satıcı hesabını bağla ve senkronla/ }).waitFor();   // sonraki adım gösterilir

  // 4) Veri: API bağlantısı OLMADAN CSV — önce hatalı satır raporu, sonra kayıt
  await upload(page, "siparis", file("siparisler.csv", orders.join("\n")));
  await page.getByText("Hatalı satırlar (atlanır)").waitFor();
  await page.getByText(/tarih okunamadı/).waitFor();
  await audit(page, "import-onizleme 1440");
  assert.ok(await page.getByText(/Tekrar|Dosyada tekrar/).first().isVisible());
  await page.getByRole("button", { name: /geçerli satırı kaydet/ }).click();
  await page.getByText(/Aktarıldı: eklenen \d+/).waitFor();
  assert.ok(await page.getByRole("button", { name: "Kaydedildi" }).isDisabled());          // aynı önizleme iki kez yazılamaz
  // maliyet (Excel TR biçimi: noktalı virgül, yüzde komisyon)
  await page.getByLabel("Veri türü").selectOption("maliyet");
  await page.locator('input[type="file"]').setInputFiles(file("maliyet.csv", costs));
  await page.getByRole("button", { name: /geçerli satırı kaydet/ }).click();
  await page.getByText(/Aktarıldı: eklenen 2/).waitFor();
  // reklam harcaması
  await page.getByLabel("Veri türü").selectOption("harcama");
  await page.locator('input[type="file"]').setInputFiles(file("harcama.csv", spend.join("\n")));
  await page.getByRole("button", { name: /geçerli satırı kaydet/ }).click();
  await page.getByText(/Aktarıldı: eklenen 13/).waitFor();

  // 5) Satış analizi + kârlılık + reklam optimizasyonu + bugün ne yapmalı (aynı sayfada, aynı veriden)
  await page.goto(origin + "/aksiyonlar");
  const top3 = page.getByRole("list", { name: "Önce bu üçü" });
  await top3.waitFor();
  assert.match(await page.locator("main").innerText(), /Zarar ediyor: E2E Zararlı Ürün/);
  await page.getByText("Reklam bütçesi ve portföy").click();
  await page.getByText("Kalibre (gerçek veri)").first().waitFor();                          // 12 hafta değişken harcama → veriyle kalibre
  await page.getByText(/Kalibrasyon: E2E Krem/).waitFor();
  await audit(page, "aksiyonlar-e2e");
  await page.goto(origin + "/satis");
  await page.getByRole("heading", { level: 1, name: "Satış analitiği" }).waitFor();
  await page.goto(origin + "/fiyat-kar");
  await page.getByLabel(/Ürün maliyeti/).fill("20");
  await page.getByLabel(/Satış fiyatı/).fill("120");
  await page.getByRole("button", { name: "Hesapla" }).click();
  await page.getByText("Net kâr / adet").waitFor();

  // 6) Rakip analizi: katalog/pazar verisi yok → dürüst boş durum, hata yok
  await page.goto(origin + "/rakipler");
  await page.getByRole("heading", { level: 1, name: "Rakip analizi" }).waitFor();
  assert.equal(await page.getByRole("alert").count(), 0);

  // 7) AI danışmanı: aksiyon motorunun sonuçlarını okur, eksik veriyi söyler (dış model yok)
  await page.goto(origin + "/danisman");
  await page.getByText("Aksiyon motoru (hesaplanmış)").first().waitFor();
  await page.getByText("Dönem katkı kârı").first().waitFor();
  await page.getByText(/Rakip fiyat verisi yok/).first().waitFor();                          // eksik veri açıkça söylenir
  await audit(page, "danisman-e2e");

  // 8) Mutabakat: hakediş yükle (kaydedilmez); eksik parametre sıfır sayılmaz
  await page.goto(origin + "/aksiyonlar");
  await upload(page, "hakedis", file("hakedis.csv", settlement));
  await page.getByRole("button", { name: "Mutabakatı hesapla" }).click();
  await page.getByText("Mutabakat sonucu").waitFor();
  await page.getByText(/Trendyol finans raporuyla doğrulanmamıştır/).waitFor();

  // 9) Yönetici raporu: haftalık hazırlamayı aç (sahip) → zamanlanmış iş (arka plan) → indir
  await page.goto(origin + "/raporlar");
  await page.getByText("Planlı raporlar").click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı aç" }).click();
  await page.getByRole("button", { name: "Haftalık hazırlamayı durdur" }).waitFor();
  assert.equal(py("weekly"), "hazirlandi");
  await page.goto(origin + "/raporlar");
  await page.getByText("Planlı raporlar").click();
  const week = page.getByRole("list").filter({ has: page.getByRole("button", { name: /^\d{4}-/ }) }).getByRole("button").first();
  const [download] = await Promise.all([page.waitForEvent("download"), week.click()]);
  const bytes = readFileSync(await download.path());
  assert.ok(bytes.length > 1500 && bytes.subarray(0, 2).toString() === "PK", "XLSX bekleniyordu");
  assert.ok(bytes.includes(Buffer.from("xl/worksheets/sheet4.xml")), "4 sayfalı satıcı raporu bekleniyordu");

  // mobil görünümde aynı sayfalar
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(origin + "/aksiyonlar");
  await upload(page, "siparis", file("siparisler.csv", orders.join("\n")));                // hatalı satır tablosu + eşleştirme mobilde
  await page.getByText("Hatalı satırlar (atlanır)").waitFor();
  await audit(page, "import-onizleme 390");
  for (const path of ["/aksiyonlar", "/danisman"]) {
    await page.goto(origin + path);
    await page.getByRole("heading", { level: 1 }).waitFor();
    await audit(page, `${path} 390`);
  }
  assert.deepEqual(external, [], `Dış istek yapılmamalı: ${external}`);
  if (failures.length) { console.error(JSON.stringify(failures, null, 1)); process.exitCode = 1; }
  else console.log("Uçtan uca müşteri senaryosu geçti (kayıt→rapor, dış istek yok, axe temiz)");
} finally { await browser.close(); }
