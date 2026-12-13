import { DataStatus, SettlementCheck } from "./data-center";
import { useState, type FormEvent, useEffect } from "react";
import { Link } from "react-router-dom";
import { request, type Mode, type Profile } from "./api";
import { DataTable, Empty, Panel, Resource, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";
import { LoadDetails } from "./components/analysis-evidence";

type Workspace = { mode: Mode; profile: Profile };

function TwoFactor({ enabled }: { enabled: boolean }) {
  const [uri, setUri] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const setup = !enabled && !uri;
    const endpoint = setup ? "kurulum" : enabled ? "kurtarma-kodlari" : "etkinlestir";
    setBusy(true); setError("");
    try {
      const result = await request<{ kurulum_uri?: string; kurtarma_kodlari?: string[] }>(`/auth/mfa/${endpoint}`, {
        method: "POST", body: JSON.stringify(setup ? { sifre: fields.get("sifre") } : { kod: fields.get("kod") }),
      });
      if (result.kurulum_uri) setUri(result.kurulum_uri);
      if (result.kurtarma_kodlari) { setCodes(result.kurtarma_kodlari); setUri(""); }
    } catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  return <LoadDetails title="İki adımlı doğrulama">
    {!!codes.length ? <><p role="status">Kodlarınızı güvenli bir yerde saklayın. Her kod bir kez kullanılabilir.</p>
      <ul aria-label="Kurtarma kodları">{codes.map((code) => <li key={code}><code>{code}</code></li>)}</ul>
      {!enabled && <p>Kurulum tamamlandı. Devam etmek için yeniden giriş yapın.</p>}</> :
      <form className="table-filters" onSubmit={submit}>
        {!enabled && !uri ? <label>Parolanız<input required type="password" name="sifre" autoComplete="current-password" /></label> :
          <>{uri && <label>Doğrulama uygulamanıza ekleyeceğiniz anahtar<input readOnly value={new URL(uri).searchParams.get("secret") ?? ""} /></label>}
          <label>Doğrulama kodu<input required name="kod" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} /></label></>}
        <Button disabled={busy}>{enabled ? "Yeni kurtarma kodları oluştur" : uri ? "Doğrulamayı etkinleştir" : "Kurulumu başlat"}</Button>
      </form>}
    {error && <p className="error" role="alert">{error}</p>}
  </LoadDetails>;
}

function ActiveSessions() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function revoke(id: string, reload: () => void) {
    setPending(true); setError("");
    try {
      await request("/auth/oturumlar/" + encodeURIComponent(id), { method: "DELETE" });
      reload();
    } catch (failure) { setError(errorText(failure)); }
    finally { setPending(false); }
  }
  return <LoadDetails title="Aktif oturumlar">
    <p className="muted mt-3">Diğer tarayıcı ve cihazlardaki oturumları kapatabilirsiniz.</p>
    {error && <p className="error" role="alert">{error}</p>}
    <Resource<Row[]> path="/auth/oturumlar" empty={<Empty>Oturum yönetimi bu sunucu sürümünde kullanılamıyor.</Empty>}>
      {(data, reload) => <DataTable data={data} columns={[["olusturma", "Açılış"], ["bitis", "Geçerlilik sonu"], ["mevcut", "Bu oturum"]]}
        action={(row) => row.mevcut ? "—" : <Button variant="outline" disabled={pending} onClick={() => void revoke(String(row.id), reload)}>Oturumu kapat</Button>} />}
    </Resource>
  </LoadDetails>;
}

const sellerWelcome = [
  { title: "Satıcı hesabınızı bağlayın", text: "Trendyol API bilgilerinizi Hesap sayfasında girin ve son 30 günü senkronlayın. Satış, kâr ve aksiyonlar yalnız bu verinizden hesaplanır.", path: "/hesap" },
  { title: "Maliyetlerinizi girin", text: "Ürün maliyetlerini ve (varsa) haftalık reklam harcamanızı girin. Maliyeti olmayan ürün için kâr hesaplanmaz, uydurulmaz.", path: "/aksiyonlar" },
  { title: "Bugün ne yapmalı sayfasını izleyin", text: "En önemli üç aksiyonu her gün görün; her önerinin kaynağı, tarihi ve belirsizliği açılır detayda.", path: "/aksiyonlar" },
] as const;

const marketWelcome = [
  { title: "Veri kaynağını öğrenin", text: "Hangi kaynakların kullanılabildiğini ve analizin hangi tarihe ait olduğunu kontrol edin.", path: "/veri-toplama" },
  { title: "İlk takibinizi oluşturun", text: "Sizin için önemli bir marka veya ürünü, bir sonraki görüşmede kolayca bulmak üzere takip listesine ekleyin.", path: "/fiyat-takibi" },
  { title: "Kararınızı paylaşın", text: "Ekibinize göndereceğiniz raporda veri kaynağını, kapsamı ve tarihi kontrol edin.", path: "/raporlar" },
] as const;

const connectedWelcome = { title: "Satıcı bağlantınız hazır — verinizi kontrol edin", text: "Trendyol hesabınız bağlı. Son senkronun sonucunu ve eksik verileri Hesap sayfasındaki Veri durumu bölümünden görün; sipariş yoksa nedeni orada yazar.", path: "/hesap" } as const;

const optionalSellerWelcome = { title: "İsteğe bağlı: satış verinizi ekleyin", text: "Kendi mağazanız varsa Trendyol satıcı API'sini bağlayın veya CSV/Excel yükleyin. Pazar analizleri bunlar olmadan çalışır; satış, kâr ve aksiyonlar yalnız sizin verinizden hesaplanır.", path: "/hesap" } as const;

export function GettingStarted({ mode, profile }: Workspace) {
  const key = `dermaai-welcome-${mode}-${profile.organizasyon.id}-${profile.id}`;
  const sellerFlow = mode === "gercek" && !!profile.organizasyon.etkin_plan && profile.organizasyon.etkin_plan !== "baslangic";
  const [sellerConnected, setSellerConnected] = useState(false);
  useEffect(() => {
    if (!sellerFlow) return;
    let alive = true;
    request<Row>("/veri/baglanti-merkezi").then((data) => { if (alive) setSellerConnected(record(data.satici).bagli === true); }).catch(() => undefined);
    return () => { alive = false; };
  }, [sellerFlow]);
  const welcome = sellerFlow && sellerConnected ? [connectedWelcome, ...sellerWelcome.slice(1)] : sellerFlow ? [...marketWelcome, optionalSellerWelcome] : marketWelcome;
  const [step, setStep] = useState(() => Math.min(welcome.length, Math.max(0, Number(localStorage.getItem(key)) || 0)));
  const active = welcome[step];
  if (!active) return null;
  function advance(value: number) { localStorage.setItem(key, String(value)); setStep(value); }
  return <Panel title="Çalışma alanınızı hazırlayın" note={`Başlangıç rehberi · ${step + 1} / ${welcome.length}`}>
    <h3>{active.title}</h3><p className="muted">{active.text}</p>
    <div className="table-filters"><Link className="inline-link" to={active.path}>Bu adımı aç</Link>
    <Button variant="outline" onClick={() => advance(step + 1)}>{step + 1 === welcome.length ? "Rehberi tamamla" : "Sonraki adım"}</Button>
    <Button variant="ghost" onClick={() => advance(welcome.length)}>Rehberi kapat</Button></div>
  </Panel>;
}

export function AdminPage() {
  const [organization, setOrganization] = useState("");
  const [error, setError] = useState("");
  const [closing, setClosing] = useState(false);
  async function close(id: number, reload: () => void) {
    setClosing(true); setError("");
    try { await request(`/yonetim/kuruluslar/${organization}/destek/${id}/kapat`, { method: "POST" }); reload(); }
    catch (failure) { setError(errorText(failure)); }
    finally { setClosing(false); }
  }
  return <><Panel title="Platform yönetimi"><Resource<Row> path="/yonetim/ozet">{(data) => <>
    <DataTable data={rows(data.abonelikler)} columns={[["durum", "Abonelik durumu"], ["adet", "Kuruluş"]]} />
    <h3>Son demo talepleri</h3>
    <DataTable data={rows(data.demo_talepleri)} columns={[["sirket", "Şirket"], ["eposta", "E-posta"], ["olusturma", "Talep tarihi"]]} empty="Demo talebi bulunamadı." />
    <label>Kuruluş işlemleri<select value={organization} onChange={(event) => { setOrganization(event.currentTarget.value); setError(""); }}>
      <option value="">Son 50 kuruluştan seçin</option>
      {rows(data.kuruluslar).map((org) => <option key={String(org.id)} value={String(org.id)}>{display(org.ad)} · {display(org.plan)}</option>)}
    </select></label>
  </>}</Resource></Panel><Panel title="Sistem sağlığı"><Resource<Row> path="/hazir">{(data) =>
    <dl className="profile"><div><dt>API durumu</dt><dd>{display(data.durum)}</dd></div><div><dt>Veritabanı</dt><dd>{display(data.veritabani)}</dd></div></dl>
  }</Resource></Panel>{organization && <Panel title="Kuruluşun operasyon kayıtları"><Resource<Row> path={`/yonetim/kuruluslar/${organization}/operasyon`}>{(data, reload) => <>
    {error && <p className="error" role="alert">{error}</p>}
    <h3>Destek</h3><DataTable data={rows(data.destek)} columns={[["konu", "Konu"], ["mesaj", "Açıklama"], ["durum", "Durum"]]}
      action={(row) => row.durum === "acik" ? <Button variant="outline" disabled={closing} onClick={() => void close(Number(row.id), reload)}>Kaydı kapat</Button> : "—"} />
    <LoadDetails title="Veri kaynakları ve güvenlik olayları">
      <DataTable data={rows(data.saglayicilar)} columns={[["ad", "Sağlayıcı"], ["hazir", "Hazır"]]} />
      <DataTable data={rows(data.olaylar)} columns={[["olay", "Olay"], ["zaman", "Zaman"]]} />
    </LoadDetails>
    <LoadDetails title="Dil modeli kullanımı ve maliyeti">
      <DataTable data={Object.entries(record(record(data.kullanim).durumlar)).map(([durum, deger]) => ({ durum, ...record(deger) }))}
        columns={[["durum", "Durum"], ["cagri", "Çağrı"], ["maliyet_usd", "Ölçülen maliyet (USD)"]]} empty="Bu ay dil modeli kullanımı kaydedilmedi." />
    </LoadDetails>
  </>}</Resource></Panel>}</>;
}

function SupportRequests() {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [saved, setSaved] = useState(false);
  async function send(event: FormEvent<HTMLFormElement>, reload: () => void) {
    event.preventDefault(); setPending(true); setError(""); setSaved(false);
    const form = event.currentTarget;
    try {
      await request("/destek", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
      form.reset(); setSaved(true); reload();
    } catch (failure) { setError(errorText(failure)); }
    finally { setPending(false); }
  }
  return <LoadDetails title="Destek kayıtları"><Resource<Row[]> path="/destek">{(data, reload) => <>
    <form className="stack" onSubmit={(event) => void send(event, reload)}>
      <label>Konu<input name="konu" required minLength={4} maxLength={120} /></label>
      <label>Açıklama<textarea name="mesaj" required minLength={10} maxLength={3000} /></label>
      <Button disabled={pending}>Destek kaydı oluştur</Button>
    </form>
    {saved && <p role="status">Destek kaydı oluşturuldu.</p>}{error && <p role="alert" className="error">{error}</p>}
    <DataTable data={data} columns={[["konu", "Konu"], ["durum", "Durum"], ["olusturma", "Tarih"]]} empty="Destek kaydı bulunamadı." />
  </>}</Resource></LoadDetails>;
}

function TeamInvite() {
  const [link, setLink] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setPending(true); setError(""); setLink("");
    const fields = new FormData(event.currentTarget);
    try {
      const data = await request<{ kod: string }>("/kullanicilar/davet", { method: "POST", body: JSON.stringify(Object.fromEntries(fields)) });
      const url = new URL("/", window.location.origin);
      url.hash = new URLSearchParams({ davet: data.kod }).toString();
      setLink(url.href);
    } catch (failure) { setError(errorText(failure)); }
    finally { setPending(false); }
  }
  return <LoadDetails title="Ekip üyesi davet et"><form className="table-filters" onSubmit={submit}>
    <label>Ekip üyesinin e-postası<input name="eposta" type="email" required maxLength={254} /></label>
    <label>Rol<select name="rol"><option value="analist">Analist</option><option value="izleyici">İzleyici</option><option value="yonetici">Yönetici</option></select></label>
    <Button disabled={pending}>Davet bağlantısı oluştur</Button>
  </form>{error && <p className="error" role="alert">{error}</p>}
  {link && <label>Bu bağlantıyı yalnız davet ettiğiniz kişiyle paylaşın. Bağlantı 24 saat geçerlidir.
    <input readOnly value={link} onFocus={(event) => event.currentTarget.select()} />
  </label>}</LoadDetails>;
}

function DataConnections({ mode }: { mode: Mode }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  async function run(label: string, action: () => Promise<string>, reload: () => void) {
    setBusy(true); setError(""); setNote("");
    try { setNote(await action()); reload(); }
    catch (failure) { setError(`${label}: ${errorText(failure)}`); }
    finally { setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>, reload: () => void) {
    event.preventDefault();
    const form = event.currentTarget, f = new FormData(form);
    await run("Kaydedilemedi", async () => {
      await request("/satici/baglanti", { method: "POST", body: JSON.stringify({ satici_id: String(f.get("satici_id") ?? "").trim(), api_anahtari: String(f.get("api_anahtari") ?? "").trim(), api_sirri: String(f.get("api_sirri") ?? "").trim() }) });
      form.reset();
      return "Bağlantı kaydedildi (anahtarlar şifreli saklanır ve bir daha gösterilmez). Şimdi bağlantıyı test edin.";
    }, reload);
  }
  if (mode !== "gercek") return <Panel title="Veri bağlantıları"><Empty>Demo ortamında satıcı hesabı bağlanmaz. Gerçek ortama geçin.</Empty></Panel>;
  return <Panel title="Veri bağlantıları" note="Satış, kâr ve aksiyonlar yalnız bağladığınız kendi Trendyol satıcı hesabınızdan ve girdiğiniz maliyetlerden hesaplanır.">
    <DataStatus />
    <Resource<Row[]> path="/veri/saglayicilar">{(data, reload) => {
      const seller = data.find((row) => row.kod === "trendyol_seller_api");
      const ready = seller?.hazir === true;
      return <>
        <DataTable data={data.map((row) => ({ ...row, durum: row.hazir ? "Hazır" : "Kapalı / eksik", eksik: Array.isArray(row.eksikler) ? row.eksikler.join(" ") : "", son: display(row.son_veri) }))}
          columns={[["ad", "Kaynak"], ["durum", "Durum"], ["son", "Son veri"], ["eksik", "Eksik / not"]]} />
        {note && <p className="demo-note" role="status">{note}</p>}{error && <p className="error" role="alert">{error}</p>}
        <form className="stack" onSubmit={(event) => void save(event, reload)}>
          <h3>Trendyol satıcı API bağlantısı</h3>
          <label>Satıcı ID<input required name="satici_id" autoComplete="off" maxLength={32} /></label>
          <label>API Key<input required name="api_anahtari" type="password" autoComplete="off" maxLength={200} /></label>
          <label>API Secret<input required name="api_sirri" type="password" autoComplete="off" maxLength={200} /></label>
          <p className="muted">Bilgileri Trendyol satıcı panelinizdeki entegrasyon bölümünden alın. Yalnız okuma amaçlı kullanılır; yönetici yetkisi ve Professional plan gerekir.</p>
          <Button disabled={busy}>Bağlantıyı kaydet</Button>
        </form>
        {ready && <SettlementCheck />}
        {ready && <div className="table-filters">
          <Button variant="outline" disabled={busy} onClick={() => void run("Test başarısız", async () => { const r = await request<{ basarili: boolean; mesaj: string }>("/satici/test", { method: "POST" }); if (!r.basarili) throw new Error(r.mesaj); return r.mesaj; }, reload)}>Bağlantıyı test et</Button>
          <Button variant="outline" disabled={busy} onClick={() => void run("Senkron başarısız", async () => { const r = await request<{ durum: string; satir: number; urun: number; aciklama?: string }>("/satici/senkron?gun=30&artimli=true", { method: "POST" }); return r.satir ? `Senkron ${r.durum}: ${r.satir} sipariş satırı, ${r.urun} ürün alındı. Aksiyonlar bu veriyle yeniden hesaplanır.` : `Senkron ${r.durum}: bağlantı çalışıyor ancak 0 sipariş ve ${r.urun} satıştaki ürün alındı. ${r.aciklama ?? ""}`; }, reload)}>Son 30 günü senkronla</Button>
          {confirmDelete ? <><Button disabled={busy} onClick={() => void run("Silinemedi", async () => { await request("/satici/baglanti", { method: "DELETE" }); setConfirmDelete(false); return "Bağlantı ve saklanan anahtarlar silindi."; }, reload)}>Silmeyi onayla</Button>
            <Button variant="ghost" onClick={() => setConfirmDelete(false)}>Vazgeç</Button></>
            : <Button variant="outline" onClick={() => setConfirmDelete(true)}>Bağlantıyı sil</Button>}
        </div>}
        <details><summary>Gerçek veri için kontrol listesi</summary><ol>
          <li>Trendyol API Key, API Secret ve Satıcı ID (yukarıdaki form).</li>
          <li>Ürün maliyetleri: “Bugün ne yapmalı” sayfasındaki Maliyet ve stok tablosu.</li>
          <li>Reklam ve kampanya harcaması: aynı sayfadaki harcama formu (haftalık girerseniz model gerçek veriye kalibre olur).</li>
          <li>Rakip/pazar verisi: üçüncü taraf sağlayıcılar (Roketfy, MaviAPI) kullanım hakkı yazılı doğrulanana ve anahtar eklenene kadar kapalıdır.</li>
        </ol></details>
      </>;
    }}</Resource>
  </Panel>;
}

export function AccountPage({ mode, profile }: Workspace) {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  async function apply(plan: string | null, reload: () => void) {
    setSending(true); setMessage(""); setError("");
    try {
      if (plan === null) {
        await request("/abonelik/iptal", { method: "POST" });
        setMessage("İptal kaydedildi. Kalan erişim sürenizi aşağıda görebilirsiniz."); setConfirmCancel(false);
      } else {
        const result = await request<{ test?: boolean }>("/abonelik/talep", { method: "POST", body: JSON.stringify({ plan_kodu: plan }) });
        setMessage(result.test ? "Test ödeme talebi kaydedildi. Para tahsil edilmez." : "Plan talebi alındı. Ödeme onayı sonrası etkinleşir.");
      }
      reload();
    } catch (failure) { setError(errorText(failure)); }
    finally { setSending(false); }
  }
  return <>
    <Panel title="Profil ve kuruluş"><dl className="profile">
      <div><dt>Ad</dt><dd>{profile.ad_soyad || "—"}</dd></div><div><dt>E-posta</dt><dd>{profile.eposta}</dd></div>
      <div><dt>Kuruluş</dt><dd>{profile.organizasyon.ad}</dd></div><div><dt>Rol</dt><dd>{profile.rol}</dd></div>
    </dl></Panel>
    <Panel title="Abonelik"><Resource<Row> path="/abonelik">{(data, reload) =>
      <><dl><div><dt>Etkin plan</dt><dd>{profile.organizasyon.etkin_plan_adi ?? "Etkin plan yok"}</dd></div>
        <div><dt>Abonelik durumu</dt><dd>{display(data.abonelik_durumu)}</dd></div><div><dt>Bitiş</dt><dd>{display(data.abonelik_bitis)}</dd></div></dl>
        {mode === "gercek" && profile.rol === "sahip" && <div className="table-filters">
          <Button variant="outline" disabled={sending} onClick={() => void apply("baslangic", reload)}>Starter talep et</Button>
          <Button variant="outline" disabled={sending} onClick={() => void apply("profesyonel", reload)}>Professional talep et</Button>
          <Button variant="outline" disabled={sending} onClick={() => void apply("kurumsal", reload)}>Enterprise talep et</Button>
        </div>}
        {data.kullanim !== undefined && <><h3>Kullanım ve kalan haklar</h3>
          <DataTable data={Object.entries(record(data.kullanim)).map(([ad, kullanim]) => ({ ad: ({ kullanici: "Kullanıcı", takip: "Takip", alarm: "Fiyat alarmı" } as Record<string, string>)[ad], ...record(kullanim), kalan: record(kullanim).limit === null ? "Sınırsız" : record(kullanim).kalan }))}
            columns={[["ad", "Kullanım"], ["kullanilan", "Kullanılan"], ["kalan", "Kalan"]]} empty="Aktif plan kotası yok." />
          {profile.rol === "sahip" && ["deneme", "aktif"].includes(String(data.abonelik_durumu)) && <div className="table-filters">
            {confirmCancel ? <><Button disabled={sending} onClick={() => void apply(null, reload)}>İptali onayla</Button><Button variant="ghost" onClick={() => setConfirmCancel(false)}>Geri dön</Button></>
              : <Button variant="outline" onClick={() => setConfirmCancel(true)}>Aboneliği iptal et</Button>}
          </div>}</>}
        {message && <p className="demo-note" role="status">{message}</p>}{error && <p className="error" role="alert">{error}</p>}
        <DataTable data={rows(data.talepler).map((t) => ({ ...t, saglayici: t.test ? "Test simülasyonu" : display(t.saglayici) }))} columns={[["plan_kodu", "Plan"], ["durum", "Durum"], ["saglayici", "Sağlayıcı"], ["tutar", "Tutar"], ["olusturma", "Oluşturma"]]} empty="Plan talebi yok." />
      </>
    }</Resource></Panel>
    {["sahip", "yonetici"].includes(profile.rol) && <Panel title="Kuruluş kullanıcıları"><Resource<Row[]> path="/kullanicilar">
      {(data) => <DataTable data={data} columns={[["ad_soyad", "Ad"], ["eposta", "E-posta"], ["rol", "Rol"], ["aktif", "Aktif"]]} />}
    </Resource></Panel>}
    {profile.ekip_daveti && profile.organizasyon.etkin_plan && profile.organizasyon.etkin_plan !== "baslangic" && <TeamInvite />}
    {["sahip", "yonetici"].includes(profile.rol) && <DataConnections mode={mode} />}
    <ActiveSessions />
    {profile.mfa_etkin !== undefined && <TwoFactor enabled={profile.mfa_etkin} />}
    <Panel title="Yardım"><Link className="inline-link" to="/veri-toplama">Veri kaynaklarını incele</Link>
      <details><summary>Gerçek veriyi nasıl bağlarım?</summary><p>Sağlayıcı ekranında hazır kaynakları ve bağlantı koşullarını görün. Canlı bağlantılar şu anda ertelenmiştir.</p></details>
      <details><summary>Grafik boşsa ne yapmalıyım?</summary><p>Önce veri ortamını, sonra tarih ve kategori kapsamını kontrol edin. Tarihsel karşılaştırma birden fazla uygun gözlem gerektirir.</p></details>
    </Panel>
    {profile.ekip_daveti !== undefined && <SupportRequests />}
  </>;
}
