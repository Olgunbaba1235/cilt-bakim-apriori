import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import axe from "axe-core";
import { chromium } from "playwright-core";

const workspace = "https://127.0.0.1:5184";
const landing = "http://127.0.0.1:18007/tanitim";
assert.ok(["0008", "0009", "0010", "0011", "0012", "0013", "0014", "0015", "0016"].includes((await fetch(workspace + "/api/hazir").then((r) => r.json())).sema_surumu));
assert.equal((await fetch(workspace + "/api/session/ortam").then((r) => r.json())).mode, "demo");
const browser = await chromium.launch({ executablePath: process.env.DERMAAI_CHROMIUM || undefined });

async function audit(page, scope) {
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async (selector) => (await window.axe.run(document.querySelector(selector), {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
  })).violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]), scope);
  assert.deepEqual(violations, []);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
}

try {
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, ignoreHTTPSErrors: true });
    await page.goto(landing);
    await page.getByText("Rakibin kampanyasını nasıl izlerim?", { exact: true }).focus();
    await page.keyboard.press("Enter");
    await page.getByText(/Ürünü takibe alın ve bir fiyat eşiği/).waitFor();
    await audit(page, "body");
    if (width === 390) {
      await page.getByLabel("Ad soyad").fill("Sentetik Faz 6");
      await page.getByLabel("İş e-postası").fill(`landing-${randomBytes(5).toString("hex")}@example.invalid`);
      await page.getByRole("button", { name: "Demo talep et" }).click();
      await page.getByText("Teşekkürler, talebiniz alındı.").waitFor();
    }
    const nav = await page.evaluate(() => performance.getEntriesByType("navigation")[0].toJSON());
    console.log(`landing ${width}px DOMContentLoaded ${Math.round(nav.domContentLoadedEventEnd)} ms`);
    await page.goto(workspace);
    await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
    await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
    await page.getByLabel("Kuruluş", { exact: true }).fill("Sentetik Faz 6");
    await page.getByLabel("E-posta", { exact: true }).fill(`work-${randomBytes(5).toString("hex")}@example.invalid`);
    await page.getByLabel("Parola", { exact: true }).fill(randomBytes(18).toString("base64url"));
    const registration = page.waitForResponse((r) => r.url().endsWith("/api/auth/kayit"));
    await page.getByRole("button", { name: "Hesap oluştur" }).click();
    assert.equal((await registration).status(), 201, "İzole tarayıcı kaydı");
    await page.getByRole("heading", { name: "Çalışma alanınızı hazırlayın" }).waitFor();
    await page.getByRole("button", { name: "Sonraki adım" }).click();
    await page.reload();
    await page.getByRole("heading", { name: "İlk takibinizi oluşturun" }).waitFor();
    await page.getByRole("link", { name: "Bu adımı aç" }).click();
    await page.getByRole("heading", { name: "Takip listeniz" }).waitFor();
    await page.goto(workspace + "/hesap");
    await page.getByText("Kullanım ve kalan haklar").waitFor();
    await audit(page, "main");
    if (width === 390) {
      await page.getByText("Destek kayıtları", { exact: true }).click();
      await page.getByLabel("Konu", { exact: true }).fill("Rapor kapsamı");
      await page.getByLabel("Açıklama", { exact: true }).fill("Sentetik mobil destek isteği.");
      await page.getByRole("button", { name: "Destek kaydı oluştur" }).click();
      await page.getByText("Destek kaydı oluşturuldu.").waitFor();
    }
    if (width === 1440) {
      await page.goto(workspace + "/raporlar");
      const pending = page.waitForEvent("download");
      await page.getByRole("button", { name: "Excel indir" }).click();
      assert.match((await pending).suggestedFilename(), /\.xlsx$/);
      await page.getByText("Haftalık yönetici özeti", { exact: true }).click();
      const weeklySummary = page.getByText(/Son 7 gündeki en güncel uygun gözlemde/);
      const staleNotice = page.getByText("Son 7 günde uygun bir gözlem bulunamadı.", { exact: true });
      await weeklySummary.or(staleNotice).waitFor();
      if (await weeklySummary.isVisible()) {
        const weekly = page.waitForEvent("download");
        await page.getByRole("button", { name: "Haftalık Excel indir" }).click();
        assert.equal((await weekly).suggestedFilename(), "dermaai_haftalik_rapor.xlsx");
      } else {
        console.log("weekly summary: archive >7d old, honest empty state verified");
      }
      await page.goto(workspace + "/yonetim");
      await page.getByText("Platform yönetimi için yetki gerekiyor.").waitFor();
      assert.equal((await page.request.get(workspace + "/api/yonetim/ozet")).status(), 403);
    }
    console.log(`workspace ${width}px OK`);
    await page.close();
  }
} finally {
  await browser.close();
}
