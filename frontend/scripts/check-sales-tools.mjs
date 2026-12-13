// Satış araçları tarayıcı denetimi: sentetik `python -m scripts.sales_preview` API'si ve `npm run dev` (gerçek mod, 5173).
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
  await page.waitForTimeout(500); // hover geçişi bitsin
  await page.addScriptTag({ content: axe.source });
  const r = await page.evaluate(async () => {
    const x = await window.axe.run(document.querySelector("main"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } });
    return { fits: document.documentElement.scrollWidth <= innerWidth, v: x.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]) };
  });
  if (!r.fits || r.v.length) failures.push({ label, ...r });
}
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(12000);
  await page.goto(origin);
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByLabel("E-posta", { exact: true }).fill("sales-preview@example.invalid");
  await page.getByLabel("Parola", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Giriş yap" }).last().click();
  await page.getByRole("button", { name: "Profil" }).waitFor();
  await page.waitForURL(/\/aksiyonlar$/);                                                      // satıcı planı: ilk açılış "Bugün ne yapmalı"
  await page.getByRole("heading", { level: 1, name: "Bugün ne yapmalı" }).waitFor();

  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // --- Bugün ne yapmalı
    await page.goto(origin + "/aksiyonlar");
    await page.getByRole("heading", { level: 1, name: "Bugün ne yapmalı" }).waitFor();
    const risks = page.getByRole("list", { name: "Kârlılık riskleri" });
    await risks.waitFor();                                  // sayfa açılınca otomatik hesaplanır
    assert.match(await risks.innerText(), /Zarar ediyor: Sentetik Nemlendirici/);
    assert.match(await page.getByRole("list", { name: "Stok" }).innerText(), /Stok .* gün yeter: Sentetik Güneş Kremi/);
    // gerekçe, kaynak, veri tarihi ve belirsizlik açılır detayda; etiket gerçek satış / varsayım ayrımını gösterir
    await risks.getByText(/Gerçek satış verisi · kaynak ve belirsizlik/).first().click();
    await risks.getByText("Satıcı siparişleri + girdiğiniz maliyet").first().waitFor();
    await risks.getByText(/Düşük güven|Örneklem \d+ adet/).first().waitFor();
    // ilk üç aksiyon özeti (en fazla 3, zarar kritik olduğu için ilk sırada)
    const top3 = page.getByRole("list", { name: "Önce bu üçü" });
    await top3.waitFor();
    assert.ok((await top3.locator("> li").count()) <= 3 && /Zarar ediyor/.test(await top3.locator("> li").first().innerText()));
    await page.getByRole("heading", { name: "İş soruları" }).waitFor();
    const q1 = page.getByRole("list", { name: "İş soruları" }).locator("> li").first();
    await q1.locator("summary").click();
    await q1.getByText("Belirsizlik", { exact: true }).waitFor();
    assert.match(await q1.innerText(), /Kaynak[\s\S]*Belirsizlik/);
    await page.getByRole("heading", { name: "Rakip hareketleri" }).waitFor();
    await page.getByText(/en az iki gözlem|Gözlem verisi yok|önemli değişim yok/).waitFor();   // sentetik ortamda katalog gözlemi yok: dürüst boş durum
    await audit(page, `aksiyonlar ${width}`);
    // maliyet yükleme: geçersiz satır hiçbir şey kaydetmez
    await page.getByText("Maliyet ve stok tablosu").click();
    await page.getByLabel(/barkod;maliyet/).fill("SENT-IYI;65;300\nbozuk satir");
    await page.getByRole("button", { name: "Kaydet" }).click();
    await page.getByText(/okunamadı/).waitFor();
    await page.getByLabel(/barkod;maliyet/).fill("SENT-IYI;65,5;300");
    await page.getByRole("button", { name: "Kaydet" }).click();
    await page.getByText(/1 güncellenen maliyet kaydedildi/).waitFor();

    // reklam bütçesi ve portföy: açılır bölüm, varsayım uyarısı, senaryolar ve kendi bütçesi
    await page.getByText("Reklam bütçesi ve portföy").click();
    await page.getByText(/Geçmiş ROAS gelecekteki getirinin garantisi değildir/).waitFor();
    await page.getByRole("heading", { name: "Alternatif bütçe senaryoları" }).waitFor();
    await page.getByRole("heading", { name: "Ürün portföyü" }).waitFor();
    assert.match(await page.locator("body").innerText(), /Reklamı durdur|Sentetik Nemlendirici/);
    await page.getByText("Kalibre (gerçek veri)").first().waitFor();                     // 14 haftalık sentetik veri → kalibre
    await page.getByText(/Kalibrasyon: Sentetik Kalibre Krem · 1 TL reklam ≈ /).click();
    await page.getByText(/Zaman sıralı doğrulamada hata/).waitFor();
    await page.getByText("Harcamasız tahmin", { exact: true }).first().waitFor();       // tahmin ↔ gerçekleşen tablosu
    await page.getByLabel(/Kendi bütçenizi deneyin/).fill("700");
    await page.getByRole("button", { name: "Bu bütçeyle hesapla" }).click();
    await page.getByText(/Mevcut harcama/).first().waitFor();
    await audit(page, `aksiyonlar-butce ${width}`);
    // reklam harcaması: geçersiz satır hiçbir şey kaydetmez; geçerli satır kaydedilir ve ROAS'lı sonuç gelir
    await page.getByText("Reklam ve kampanya harcaması").click();
    await page.getByLabel(/barkod;tür;başlangıç/).fill("SENT-IYI;reklam;2026-13-99;2026-12-01;100\nbozuk");
    await page.getByRole("button", { name: "Kaydet" }).last().click();
    await page.getByText(/okunamadı|Geçerli satır yok/).first().waitFor();
    const today = new Date(), iso = (d) => d.toISOString().slice(0, 10), from = new Date(today.getTime() - 20 * 864e5);
    await page.getByLabel(/barkod;tür;başlangıç/).fill(`SENT-IYI;reklam;${iso(from)};${iso(today)};900`);
    await page.getByRole("button", { name: "Kaydet" }).last().click();
    await page.getByText(/harcama kaydedildi/).waitFor();
    // pazar eşleşmesi: onay bekleyen eşleşme görünür ve onaylanabilir
    if (width === 1440) {
      await page.getByText(/Pazar eşleşmeleri · 1 onay bekliyor/).waitFor();
      await page.getByRole("button", { name: "Onayla" }).click();
      await page.getByText("Eşleşme onaylandı.").waitFor();
      await page.getByText(/Pazar eşleşmeleri$/).waitFor();
    }
    await audit(page, `aksiyonlar-harcama ${width}`);

    // --- Veri bağlantıları (Hesap): kaydet → hazır → sil. Test/senkron düğmeleri gerçek Trendyol isteği atar; burada kullanılmaz.
    await page.goto(origin + "/hesap");
    await page.getByRole("heading", { name: "Veri bağlantıları" }).waitFor();
    await page.getByLabel("Satıcı ID").fill("000000");
    await page.getByLabel("API Key").fill("sentetik-anahtar");
    await page.getByLabel("API Secret").fill("sentetik-sir");
    await page.getByRole("button", { name: "Bağlantıyı kaydet" }).click();
    await page.getByText(/Bağlantı kaydedildi/).waitFor();
    await page.getByRole("button", { name: "Bağlantıyı test et" }).waitFor();             // hazır olunca yönetim düğmeleri görünür
    assert.equal(await page.getByLabel("API Secret").inputValue(), "");                     // anahtar formda kalmaz
    assert.ok(!(await page.locator("body").innerText()).includes("sentetik-sir"));          // ve ekranda tekrar gösterilmez
    await audit(page, `hesap-baglanti ${width}`);
    await page.getByRole("button", { name: "Bağlantıyı sil" }).click();
    await page.getByRole("button", { name: "Silmeyi onayla" }).click();
    await page.getByText(/Bağlantı ve saklanan anahtarlar silindi/).waitFor();
    await page.getByRole("button", { name: "Bağlantıyı test et" }).waitFor({ state: "detached" });

    // --- Fiyat ve kâr
    await page.goto(origin + "/fiyat-kar");
    await page.getByRole("heading", { level: 1, name: "Fiyat ve kâr" }).waitFor();
    await page.getByLabel(/Ürün maliyeti/).fill("100");
    await page.getByLabel(/Satış fiyatı/).fill("250");
    await page.getByLabel("Kargo (TL)").fill("20");
    await page.getByLabel(/Rakip fiyatları/).fill("200 230 260 300");
    await page.getByRole("button", { name: "Hesapla" }).click();
    await page.getByText("Önerilen fiyat").first().waitFor();
    await page.getByText("Net kâr / adet").waitFor();
    // kategori verilince lansman puanı: katalog yoksa rekabet "veri yok", skor yalnız kanıtlı bileşenlerden
    await page.getByLabel(/Katalog kategorisi/).fill("Serum");
    await page.getByRole("button", { name: "Hesapla" }).click();
    await page.getByText(/Lansman hazırlık puanı: \d+ \/ 100/).waitFor();
    await page.getByRole("cell", { name: "veri yok" }).first().waitFor();
    // gerçek siparişlerde kâr dökümü + genel gider dağıtımı
    await page.getByRole("heading", { name: "Gerçek siparişlerde kâr dökümü" }).waitFor();
    await page.getByRole("table", { name: /Gelir-gider dökümü/ }).waitFor();
    assert.match(await page.getByRole("table", { name: /Gelir-gider dökümü/ }).innerText(), /Net ciro[\s\S]*Komisyon[\s\S]*Ürün maliyeti[\s\S]*Katkı kârı \(doğrudan\)/);
    await page.getByLabel(/28 günlük genel gider/).fill("1000");
    await page.getByRole("button", { name: "Dağıt" }).click();
    await page.getByText(/Genel gider sonrası kâr:/).waitFor();
    await page.getByRole("columnheader", { name: "Genel gider payı" }).waitFor();
    await audit(page, `fiyat-kar ${width}`);

    // --- Yorum analizi
    await page.goto(origin + "/yorum-analizi");
    await page.getByRole("heading", { level: 1, name: "Yorum analizi" }).waitFor();
    await page.getByLabel("Yorumlar").fill("1 | Cildimi tahriş etti, kargo geç geldi\n5 | Harika\n2 | Kutu ezik geldi");
    await page.getByRole("button", { name: "Analiz et" }).click();
    await page.getByText("Öncelikli sorunlar").waitFor();
    await page.getByText("Tahriş / alerji").waitFor();
    await audit(page, `yorum-analizi ${width}`);
  }
  assert.deepEqual(failures, [], JSON.stringify(failures, null, 1));
  console.log("Satış araçları: 3 sayfa x 2 görünüm, işlevler ve axe geçti");
} finally { await browser.close(); }
