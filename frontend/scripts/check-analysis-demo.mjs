import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import axe from "axe-core";
import { chromium, firefox, webkit } from "playwright-core";

const base = process.env.DERMAAI_TEST_DEMO_URL || "http://127.0.0.1:5174";
assert.match(base, /^http:\/\/127\.0\.0\.1:(5174|5176)$/);
assert.equal((await fetch(base + "/api/session/ortam").then((r) => r.json())).mode, "demo");
assert.ok(["0004", "0005", "0006", "0007", "0008", "0009", "0010", "0011", "0012", "0013", "0014", "0015", "0016"].includes((await fetch(base + "/api/hazir").then((r) => r.json())).sema_surumu));
const engine = process.env.DERMAAI_BROWSER || "chromium";
const browserType = { chromium, firefox, webkit }[engine];
assert.ok(browserType);
const browser = await browserType.launch({ executablePath: process.env.DERMAAI_BROWSER_PATH || process.env.DERMAAI_CHROMIUM || undefined });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.setDefaultTimeout(20_000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));

async function route(path, title) {
  await page.goto(base + path);
  await page.getByRole("heading", { name: title, level: 1 }).waitFor();
}

try {
  await route("/", "Pazar özeti");
  await page.getByRole("button", { name: "Giriş yap", exact: true }).click();
  await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
  await page.getByLabel("Kuruluş", { exact: true }).fill("Faz 4 demo testi");
  await page.getByLabel("E-posta", { exact: true }).fill("phase4-" + randomBytes(5).toString("hex") + "@example.invalid");
  await page.getByLabel("Parola", { exact: true }).fill(randomBytes(18).toString("base64url"));
  await page.getByRole("button", { name: "Hesap oluştur", exact: true }).click();
  await page.getByRole("button", { name: "Profil" }).waitFor();

  await route("/firsatlar", "Fırsat analizi");
  const reason = page.locator("summary").getByText("Bir skorun nasıl hesaplandığını incele", { exact: true }).first();
  await reason.focus();
  await page.keyboard.press("Enter");
  await page.getByLabel("Skoru açıklanacak kayıt").first().waitFor();
  await page.getByText("%50 ağırlık", { exact: false }).first().waitFor();
  await page.getByText("Ürün fırsatları", { exact: true }).click();
  await page.getByText("Bir skorun nasıl hesaplandığını incele", { exact: true }).nth(1).click();
  await page.getByText("Fiyat avantajı", { exact: true }).waitFor();

  await route("/urunler", "Ürün kataloğu");
  await page.getByText("Birim fiyatları karşılaştır", { exact: true }).click();
  await page.getByLabel("Ölçü birimi").selectOption("ml");
  await page.getByRole("columnheader", { name: "Emsal medyan (₺)" }).waitFor();
  const unit = await page.request.get(base + "/api/analiz/birim-fiyat?birim=ml&limit=8").then((r) => r.json());
  assert.ok(unit.satirlar.length && unit.satirlar.every((r) => r.birim === "ml" && r.emsal_urun >= 3));

  await route("/kategoriler", "Kategori analizi");
  await page.getByText("Rekabet yoğunluğu", { exact: true }).click();
  await page.getByRole("columnheader", { name: "Yoğunluk (0–10.000)" }).waitFor();
  await page.getByText("İçerik ifadelerinin değişimi", { exact: true }).click();
  await page.getByText("İçerik değişimini görmek için en az iki gözlem gerekir.").waitFor();
  const formulaReply = page.waitForResponse((response) => response.url().includes("tur=formulasyon"));
  await page.getByLabel("İçerik veri türü").selectOption("formulasyon");
  assert.equal((await (await formulaReply).json()).yeterli, false);

  await route("/fiyat-takibi", "Ürün ve fiyat takibi");
  await page.getByRole("heading", { name: "Bir sonraki fiyat endeksi tahmini" }).waitFor();
  await page.getByText("Tahmin için en az 12 düzenli ölçüm gerekir.").waitFor();
  assert.equal(await page.getByRole("columnheader", { name: "Tahmini endeks" }).count(), 0);
  await page.getByText("Olağan dışı fiyat değişimleri", { exact: true }).click();

  await route("/makine-ogrenmesi", "Makine öğrenmesi");
  await page.getByRole("button", { name: "Modelleri çalıştır" }).click();
  await page.getByRole("heading", { name: "Model doğrulaması" }).waitFor({ timeout: 45_000 });
  await page.getByText("Metrikler ve taban model karşılaştırması", { exact: true }).click();
  await page.getByText("Taban (ortalama)", { exact: true }).waitFor();
  await page.getByText("Ürün özellikleri, benzer gruplar ve fiyat sapmaları", { exact: true }).click();
  await page.getByText("Küme kalitesi", { exact: true }).click();
  await page.getByRole("columnheader", { name: "Davies–Bouldin" }).waitFor();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Koyu temaya geç" }).click();
  await route("/danisman", "AI danışmanı");
  await page.getByRole("heading", { name: "Kanıta dayalı içgörüler" }).waitFor();
  await page.getByText("Hesaplanan kanıt", { exact: true }).first().click();
  await page.getByText(/Kaynak Tarama #/).first().waitFor();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  if (process.env.DERMAAI_AXE === "1") {
    await page.addScriptTag({ content: axe.source });
    const { violations } = await page.evaluate(() => globalThis.axe.run({ runOnly: {
      type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
    } }));
    assert.deepEqual(violations.map((item) => ({ id: item.id, targets: item.nodes.map((node) => node.target) })), []);
    console.log("axe-core: mobil koyu danışman ekranında denetlenen WCAG kuralları geçti.");
  }
  assert.deepEqual(errors, []);
  console.log(engine + " PASS: fırsat açıklaması, birim fiyat, rekabet, INCI yeterliliği, tahmin engeli, ML kanıtı ve mobil danışman.");

  if (!process.env.DERMAAI_SKIP_BENCHMARK) {
  const sample = [];
  let scope;
  for (let i = 0; i < 21; i++) {
    const start = performance.now();
    const response = await page.request.get(base + "/api/analiz/genel");
    assert.equal(response.status(), 200);
    scope = await response.json();
    if (i) sample.push(performance.now() - start);
  }
  sample.sort((a, b) => a - b);
  console.log(JSON.stringify({ api: "/analiz/genel", n: sample.length, scope: scope.urun,
    p50_ms: Math.round(sample[9]), p95_ms: Math.round(sample[18]), max_ms: Math.round(sample[19]) }));
  const timed = [];
  for (let i = 0; i < 3; i++) {
    const start = performance.now();
    const result = await page.request.get(base + "/api/analiz/yz", { timeout: 45_000 });
    assert.equal(result.status(), 200);
    const data = await result.json();
    timed.push(Math.round(performance.now() - start));
    assert.ok(data.yontem_surumleri.regresyon && data.kapsam.kaynak.karantina);
  }
  console.log(JSON.stringify({ api: "/analiz/yz", scope: scope.urun, elapsed_ms: timed }));
  }
} finally {
  await browser.close();
}
