import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import axe from "axe-core";
import { chromium, webkit } from "playwright-core";

const base = process.env.DERMAAI_TEST_DEMO_URL || "http://127.0.0.1:5174";
assert.ok(["http://127.0.0.1:5174", "https://127.0.0.1:5184"].includes(base));
assert.equal((await fetch(base + "/api/session/ortam").then((r) => r.json())).mode, "demo");
const schema = (await fetch(base + "/api/hazir").then((r) => r.json())).sema_surumu;
assert.ok(["0005", "0006", "0007", "0008", "0009", "0010", "0011", "0012", "0013", "0014", "0015", "0016"].includes(schema));
const engine = process.env.DERMAAI_BROWSER || "chromium";
const browserType = { chromium, webkit }[engine];
assert.ok(browserType);
const browser = await browserType.launch({ executablePath: engine === "chromium" ? process.env.DERMAAI_CHROMIUM : undefined });
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, ignoreHTTPSErrors: base.startsWith("https:") });
  const email = "p5-" + randomBytes(6).toString("hex") + "@example.invalid";
  const password = randomBytes(20).toString("base64url");
  await page.goto(base + "/hesap");
  await page.locator("header.topbar").getByRole("button", { name: "Giriş yap" }).click();
  await page.getByRole("button", { name: "Deneme hesabı oluştur" }).click();
  await page.getByLabel("Kuruluş", { exact: true }).fill("Faz 5 Test");
  await page.getByLabel("E-posta", { exact: true }).fill(email);
  await page.getByLabel("Parola", { exact: true }).fill(password);
  const registration = page.waitForResponse((r) => r.url().endsWith("/api/auth/kayit"));
  const login = page.waitForResponse((r) => r.url().endsWith("/api/auth/giris"), { timeout: 15000 }).catch(() => null);
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  const registered = await registration;
  const origin = await registered.request().headerValue("origin");
  assert.equal(registered.status(), 201, `Browser registration (request origin ${origin})`);
  const loggedIn = await login;
  assert.equal(loggedIn?.status(), 200, "Browser sign-in");
  const returned = await loggedIn.json();
  assert.ok(!("access_token" in returned) && !("refresh_token" in returned));
  await page.getByRole("button", { name: "Profil" }).waitFor();
  const context = page.context();
  const all = await context.cookies();
  const access = all.find((c) => c.name === "dermaai_demo_session");
  const refresh = all.find((c) => c.name === "dermaai_demo_refresh");
  assert.ok(access?.httpOnly && refresh?.httpOnly && refresh.secure, "Stored secure HttpOnly cookies");
  const setCookies = await loggedIn.headerValues("set-cookie");
  assert.equal(setCookies.length, 2);
  assert.ok(setCookies.every((header) => /;\s*SameSite=Strict(?:;|$)/i.test(header)), "SameSite=Strict emitted");
  assert.equal(refresh.path, "/api/session");
  await context.clearCookies({ name: access.name });
  await page.reload();
  await page.getByRole("button", { name: "Profil" }).waitFor();
  const rotated = (await context.cookies()).find((c) => c.name === refresh.name);
  assert.notEqual(rotated.value, refresh.value);
  const csrf = await page.request.post(base + "/api/session/cikis", { headers: { Origin: "http://127.0.0.1:5173" } });
  assert.equal(csrf.status(), 403);
  await page.getByText("Aktif oturumlar", { exact: true }).click();
  await page.getByRole("columnheader", { name: "Bu oturum" }).waitFor();
  if (schema !== "0005") {
    await page.getByText("İki adımlı doğrulama", { exact: true }).focus();
    await page.keyboard.press("Enter");
    await page.getByLabel("Parolanız").waitFor();
    if (process.env.DERMAAI_AXE === "1") {
      await page.addScriptTag({ content: axe.source });
      const check = () => page.evaluate(async () => (await window.axe.run(document.querySelector("main"), {
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
        })).violations.map(({ id, nodes }) => [id, nodes.map((node) => node.target)]));
      const theme = page.getByRole("button", { name: /(?:Açık|Koyu) temaya geç/ });
      assert.deepEqual(await check(), []);
      await theme.click();
      assert.deepEqual(await check(), []);
    }
    await page.getByLabel("Parolanız").fill(password);
    await page.getByRole("button", { name: "Kurulumu başlat" }).click();
    await page.getByLabel("Doğrulama uygulamanıza ekleyeceğiniz anahtar").waitFor();
  }
  await page.getByRole("button", { name: "Profil" }).click();
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await page.getByText("Bu modülü kullanmak için giriş yapın.").waitFor();
  assert.ok(!(await context.cookies()).some((c) => [access.name, refresh.name].includes(c.name)));
  const revokedSession = await page.request.get(base + "/api/ben", { headers: { Cookie: `${access.name}=${access.value}` } });
  assert.equal(revokedSession.status(), 401);
  console.log(`${engine} PASS: kayıt, HttpOnly çerezleri, rotasyon, CSRF, oturum listesi, sunucu iptali. Şema ${schema}, axe ${process.env.DERMAAI_AXE === "1"}.`);
} finally {
  await browser.close();
}
