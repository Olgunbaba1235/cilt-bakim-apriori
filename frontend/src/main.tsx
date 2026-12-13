import { ProductDetailPage } from "./product-detail";
import { lazy, StrictMode, Suspense, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  Activity, ArrowRight, Bell, Brain, ChartNoAxesColumnIncreasing, ChevronDown, ChevronRight, CircleDollarSign,
  Database, Download, FileChartColumn, Layers3, LayoutDashboard, ListFilter, LogIn, LogOut, Menu, Moon,
  PackageSearch, Search, Settings, ShieldCheck, Sparkles, Sun, Tag, TrendingUp, Users,
} from "lucide-react";
import { ApiError, request, type Mode, type Product, type Profile } from "./api";
import { Button } from "./components/ui/button";
import { Dialog, errorText, Notifications } from "./components/workspace";
import { Empty, useData } from "./components/analytics";
import { DataStatus, LibraryPage, SourcesPage } from "./governance-pages";
import {
  AdvisorPage, CatalogPage, CategoriesPage, CollectionPage, CompetitorsPage, MLPage,
  OpportunitiesPage, OverviewPage, ProcessingPage, ReportsPage, SalesPage, TrackingPage, VisualizationPage,
} from "./pages";
import "./styles.css";

const OffersPage = lazy(() => import("./offers").then((page) => ({ default: page.OffersPage })));
const AccountPage = lazy(() => import("./account-pages").then((page) => ({ default: page.AccountPage })));
const AdminPage = lazy(() => import("./account-pages").then((page) => ({ default: page.AdminPage })));
const ActionsPage = lazy(() => import("./sales-tools").then((page) => ({ default: page.ActionsPage })));
const ProfitPage = lazy(() => import("./sales-tools").then((page) => ({ default: page.ProfitPage })));
const ReviewsPage = lazy(() => import("./sales-tools").then((page) => ({ default: page.ReviewsPage })));
const GettingStarted = lazy(() => import("./account-pages").then((page) => ({ default: page.GettingStarted })));

const pages = [
  { path: "/aksiyonlar", title: "Bugün ne yapmalı", subtitle: "Siparişleriniz ve maliyetlerinizle önceliklendirilmiş haftalık satış aksiyonları.", icon: ListFilter, view: ActionsPage, group: "Satış analitiği (isteğe bağlı)" },
  { path: "/fiyat-kar", title: "Fiyat ve kâr", subtitle: "Net kârınızı, başabaş fiyatınızı ve rakiplere göre önerilen satış fiyatını hesaplayın.", icon: CircleDollarSign, view: ProfitPage, group: "Satış analitiği (isteğe bağlı)" },
  { path: "/", title: "Pazar özeti", subtitle: "Güzellik ve cilt bakımı pazarındaki ürünleri, markaları ve fiyatları inceleyin.", icon: LayoutDashboard, view: OverviewPage, group: "Pazar istihbaratı" },
  { path: "/kategoriler", title: "Kategori analizi", subtitle: "Kategori paylarını, ürün kapsamını ve medyan fiyatları karşılaştırın.", icon: Layers3, view: CategoriesPage, group: "Pazar istihbaratı" },
  { path: "/rakipler", title: "Rakip analizi", subtitle: "Markaları değerlendirme sayısı, fiyat ve ortak kategoriler üzerinden inceleyin.", icon: Users, view: CompetitorsPage, group: "Pazar istihbaratı" },
  { path: "/urunler", title: "Ürün kataloğu", subtitle: "Pazardaki gözlemleri ürün, marka ve kategori düzeyinde inceleyin.", icon: PackageSearch, view: CatalogPage, group: "Pazar istihbaratı" },
  { path: "/teklifler", title: "Trendyol teklifleri", subtitle: "Ürün, varyant ve satıcı tekliflerini; kategori, marka ve fiyat değişimlerini inceleyin.", icon: Tag, view: OffersPage, group: "Pazar istihbaratı" },
  { path: "/fiyat-takibi", title: "Ürün ve fiyat takibi", subtitle: "Fiyat geçmişini, takip listelerini ve mevcut alarmları inceleyin.", icon: TrendingUp, view: TrackingPage, group: "Pazar istihbaratı" },
  { path: "/firsatlar", title: "Fırsat analizi", subtitle: "Kategori ve ürün fırsat skorlarını karşılaştırın.", icon: Sparkles, view: OpportunitiesPage, group: "Pazar istihbaratı" },
  { path: "/satis", title: "Satış analitiği", subtitle: "Yetkili satıcı hesabınızdaki gerçek siparişleri ve ciroyu inceleyin.", icon: CircleDollarSign, view: SalesPage, group: "Satış analitiği (isteğe bağlı)" },
  { path: "/makine-ogrenmesi", title: "Makine öğrenmesi", subtitle: "Ürün birlikteliklerini, segmentleri, model metriklerini ve anomalileri inceleyin.", icon: Brain, view: MLPage, group: "Pazar istihbaratı" },
  { path: "/danisman", title: "AI danışmanı", subtitle: "Kaynağı ve kanıtı görülebilen pazar içgörülerini okuyun.", icon: Sparkles, view: AdvisorPage, group: "Pazar istihbaratı" },
  { path: "/yorum-analizi", title: "Yorum analizi", subtitle: "Müşteri yorumlarındaki şikâyetleri ve yapılacak işleri öncelik sırasıyla görün.", icon: Search, view: ReviewsPage, group: "Pazar istihbaratı" },
  { path: "/icerik-kutuphanesi", title: "İçerik kütüphanesi", subtitle: "Açık lisanslı ürün ve içerik verisinde arayın, benzer formülleri karşılaştırın.", icon: Search, view: LibraryPage, group: "Pazar istihbaratı" },
  { path: "/kaynaklar", title: "Veri kaynakları ve haklar", subtitle: "Her kaynağın lisansı, kullanım koşulu ve şu anki durumu.", icon: ShieldCheck, view: SourcesPage, group: "Veri ve yönetim" },
  { path: "/veri-toplama", title: "Veri toplama", subtitle: "Etkin veri kaynağını, sağlayıcı durumlarını ve tarama geçmişini görün.", icon: Download, view: CollectionPage, group: "Veri ve yönetim" },
  { path: "/veri-isleme", title: "Veri işleme", subtitle: "Tarama kalitesini, kabul gerekçelerini ve hata kayıtlarını inceleyin.", icon: ListFilter, view: ProcessingPage, group: "Veri ve yönetim" },
  { path: "/gorsellestirme", title: "Veri görselleştirme", subtitle: "Fiyat dağılımını, bölge kapsamını ve fiyat endeksini keşfedin.", icon: ChartNoAxesColumnIncreasing, view: VisualizationPage, group: "Veri ve yönetim" },
  { path: "/raporlar", title: "Raporlar", subtitle: "Planınıza uygun Excel ve PDF raporlarını indirin.", icon: FileChartColumn, view: ReportsPage, group: "Veri ve yönetim" },
  { path: "/hesap", title: "Hesap ayarları", subtitle: "Profilinizi, kuruluşunuzu ve aboneliğinizi görüntüleyin.", icon: Settings, view: AccountPage, group: "Veri ve yönetim" },
] as const;
// Ortak katalog taramasından beslenen ekranlar; kaynak ve kapsam satırı yalnız bunlarda gösterilir.
const catalogPaths = ["/", "/kategoriler", "/rakipler", "/urunler", "/fiyat-takibi", "/firsatlar", "/makine-ogrenmesi", "/danisman", "/veri-toplama", "/veri-isleme", "/gorsellestirme", "/raporlar"];
const groups = ["Pazar istihbaratı", "Satış analitiği (isteğe bağlı)", "Veri ve yönetim"] as const;
type DialogKind = "login" | "register" | "search" | "notifications" | "profile";
const post = (body?: unknown): RequestInit => ({ method: "POST", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });

function AuthForm({ registration, invitation, signIn, switchMode }: { registration: boolean; invitation?: string; signIn: (profile: Profile) => void; switchMode: () => void }) {
  const [pending, setPending] = useState(false);
  const [created, setCreated] = useState(false);
  const [mfa, setMfa] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const credentials = { eposta: fields.get("eposta"), sifre: fields.get("sifre") };
    setPending(true); setError("");
    try {
      if (registration && !created) {
        if (invitation) await request("/auth/davet-kabul", post({ ...credentials, kod: invitation }));
        else await request("/auth/kayit", post({ ...credentials, organizasyon: fields.get("organizasyon"), ad_soyad: fields.get("ad_soyad") || null }));
        setCreated(true);
      }
      await request("/auth/giris", post({ ...credentials, ...(mfa ? { kod: fields.get("kod") } : {}) }));
      signIn(await request<Profile>("/ben"));
    } catch (error) {
      if (error instanceof ApiError && error.mfaRequired) setMfa(true);
      setError(errorText(error));
    } finally {
      setPending(false);
    }
  }
  return <form className="stack" onSubmit={submit}>
    {registration && invitation && <p>Davetin gönderildiği e-posta ile ekibinize katılın.</p>}
    {registration && !created && !invitation && <><label>Kuruluş<input name="organizasyon" minLength={2} maxLength={200} autoComplete="organization" required autoFocus /></label>
      <label>Ad soyad<input name="ad_soyad" autoComplete="name" maxLength={200} /></label></>}
    <label>E-posta<input name="eposta" type="email" maxLength={254} autoComplete="username" required autoFocus={!registration} /></label>
    <label>Parola<input name="sifre" type="password" minLength={registration ? 10 : undefined} maxLength={200} autoComplete={registration && !created ? "new-password" : "current-password"} required /></label>
    {mfa && <label>Doğrulama veya kurtarma kodu<input name="kod" autoComplete="one-time-code" autoCapitalize="characters" spellCheck={false} maxLength={23} required autoFocus /></label>}
    {created && <p className="demo-note" role="status">Hesap oluşturuldu. Giriş işlemini yeniden deneyebilirsiniz.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    <Button type="submit" disabled={pending}>{pending ? "İşleniyor…" : registration && !created ? invitation ? "Ekibe katıl" : "Hesap oluştur" : "Giriş yap"}</Button>
    <Button type="button" variant="outline" disabled={pending} onClick={switchMode}>{registration ? "Mevcut hesabımla giriş yap" : "Deneme hesabı oluştur"}</Button>
  </form>;
}

function SearchDialog({ authenticated, close }: { authenticated: boolean; close: () => void }) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const input = query.trim();
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(input), 220);
    return () => clearTimeout(timer);
  }, [input]);
  const products = useData<Product[]>(authenticated && input.length >= 2 && input === debounced ? `/urunler?${new URLSearchParams({ arama: debounced, limit: "6" })}` : null);
  const links = pages.filter((page) => page.title.toLocaleLowerCase("tr").includes(input.toLocaleLowerCase("tr")));
  return <div className="stack">
    <input autoFocus aria-label="Global arama" placeholder="Sayfa, ürün veya marka…" maxLength={100} value={query} onChange={(event) => setQuery(event.target.value)} />
    <ul className="search-results">
      {links.map(({ path, title }) => <li key={path}><Link to={path} onClick={close}>{title}<ArrowRight size={16} /></Link></li>)}
      {products.data?.map((product) => <li key={product.urun_id}><Link to={`/urunler?${new URLSearchParams({ ara: product.ad })}`} onClick={close}>{product.ad}<ArrowRight size={16} /></Link></li>)}
    </ul>
    {products.loading ? <p role="status" className="muted">Ürünler aranıyor…</p> :
      products.error ? <p className="error" role="alert">{products.error}</p> : !links.length && !products.data?.length && <p className="muted" role="status">Eşleşme bulunamadı.</p>}
  </div>;
}

function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [sessionError, setSessionError] = useState("");
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [theme, setTheme] = useState(() => localStorage.getItem("dermaai-theme") === "dark" ? "dark" : "light");
  const [invitation, setInvitation] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("davet") ?? undefined);
  const [dialog, setDialog] = useState<DialogKind | null>(invitation ? "register" : null);
  useEffect(() => {
    if (invitation && window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
  }, [invitation]);
  const [mobileNav, setMobileNav] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const environment = useData<{ mode: Mode }>("/session/ortam");
  const mode = environment.data?.mode;
  const active = /^\/urun\/\d+$/.test(location.pathname) ? { title: "Ürün analizi", subtitle: "Fiyat geçmişi, satıcı teklifleri, yorumlar ve kategori içindeki konum." } : location.pathname === "/yonetim" ? { title: "Platform yönetimi", subtitle: "Abonelik durumu, demo talepleri ve servis sağlığı" }
    : pages.find((page) => page.path === location.pathname);

  useEffect(() => {
    const controller = new AbortController();
    request<Profile>("/ben", { signal: controller.signal })
      .then((user) => { if (!controller.signal.aborted) setProfile(user); })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (!(error instanceof ApiError && error.status === 401)) setSessionError(errorText(error));
      })
      .finally(() => { if (!controller.signal.aborted) setInitializing(false); });
    return () => controller.abort();
  }, [sessionAttempt]);

  useEffect(() => {
    const expired = () => { setProfile(null); sessionStorage.removeItem("dermaai-home-done"); setDialog(null); };
    window.addEventListener("dermaai-session-expired", expired);
    return () => window.removeEventListener("dermaai-session-expired", expired);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("dermaai-theme", theme);
  }, [theme]);
  useEffect(() => {
    document.title = `${active?.title ?? "Sayfa bulunamadı"} · DermaAI`;
    window.scrollTo(0, 0);
  }, [active, location.pathname]);
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); setDialog("search"); }
      if (event.key === "Escape") setMobileNav(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  async function signOut() {
    setLoggingOut(true); setLogoutError("");
    try { await request("/session/cikis", post()); setProfile(null); sessionStorage.removeItem("dermaai-home-done"); setDialog(null); }
    catch (error) { setLogoutError(errorText(error)); }
    finally { setLoggingOut(false); }
  }
  const openProfile = () => { setLogoutError(""); setDialog("profile"); };
  const alternate = new URL(window.location.href);
  // Satıcı planı VE bağlı satıcı verisi olan gerçek-ortam kullanıcısı oturumdaki ilk açılışta "Bugün ne yapmalı" ekranına gelir; satıcı hesabı yoksa Pazar özeti ana ekrandır.
  useEffect(() => {
    if (!profile || mode !== "gercek" || location.pathname !== "/") return;
    const plan = profile.organizasyon.etkin_plan;
    if (!plan || plan === "baslangic" || !profile.satici_verisi_var || sessionStorage.getItem("dermaai-home-done")) return;
    sessionStorage.setItem("dermaai-home-done", "1");
    navigate("/aksiyonlar", { replace: true });
  }, [profile, mode, location.pathname, navigate]);
  const localSwitch = ["localhost", "127.0.0.1"].includes(alternate.hostname) && ["5173", "5174"].includes(alternate.port);
  alternate.port = mode === "demo" ? "5173" : "5174";
  alternate.pathname = "/";
  alternate.search = "";
  alternate.hash = "";

  return <div className="layout">
    <a className="skip-link" href="#main">İçeriğe geç</a>
    <aside className="sidebar" id="sidebar" data-open={mobileNav}>
      <Link className="brand" to="/" onClick={() => setMobileNav(false)}><span className="brand-icon"><Activity size={21} /></span><span><strong>DermaAI</strong><small>Pazar istihbaratı</small></span></Link>
      <nav aria-label="Ana navigasyon">{groups.map((group) => <div className="nav-group" key={group}>
        <span className="nav-label">{group}</span>{pages.filter((page) => page.group === group).map(({ path, title, icon: Icon }) =>
          <NavLink key={path} to={path} end onClick={() => setMobileNav(false)}><Icon size={17} />{title}</NavLink>)}
      </div>)}</nav>
      <div className="workspace"><ShieldCheck size={18} /><span><strong>{profile?.organizasyon.ad ?? "DermaAI çalışma alanı"}</strong><small>{profile?.organizasyon.etkin_plan_adi ?? "Pazar analitiği"}</small></span></div>
    </aside>
    <div className="body">
      <header className="topbar">
        <Button className="mobile-toggle" variant="ghost" size="icon" aria-label="Navigasyonu aç/kapat" aria-expanded={mobileNav} aria-controls="sidebar" onClick={() => setMobileNav(!mobileNav)}><Menu /></Button>
        <button className="search-trigger" onClick={() => setDialog("search")}><Search size={18} /><span>Sayfa, ürün veya marka ara</span><kbd>Ctrl K</kbd></button>
        <div className="header-actions">
          <Button variant="ghost" size="icon" aria-label={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? <Sun /> : <Moon />}</Button>
          <Button variant="ghost" size="icon" aria-label="Bildirimler" onClick={() => setDialog("notifications")}><Bell /></Button>
          {profile ? <Button variant="outline" aria-label="Profil" onClick={openProfile}><span className="avatar" aria-hidden="true">{(profile.ad_soyad || profile.eposta)[0].toLocaleUpperCase("tr")}</span><span className="profile-label">Profil</span><ChevronDown /></Button> :
            <Button disabled={initializing || !mode} onClick={() => setDialog("login")}><LogIn />Giriş yap</Button>}
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <nav className="breadcrumb" aria-label="İçerik yolu"><Link to="/">Çalışma alanı</Link><ChevronRight size={13} /><span aria-current="page">{active?.title ?? "Sayfa bulunamadı"}</span></nav>
        <div className="page-heading"><div><h1>{active?.title ?? "Sayfa bulunamadı"}</h1>{active && <p>{active.subtitle}</p>}</div>
          {mode && <div className="segmented environment-switch" aria-label="Veri ortamı"><span>{mode === "demo" ? "Demo veri" : "Gerçek veri"}</span>{localSwitch && <a href={alternate.href}>{mode === "demo" ? "Gerçek ortama geç" : "Demo ortamını aç"}</a>}</div>}
        </div>
        {mode === "demo" && !["/icerik-kutuphanesi", "/kaynaklar"].includes(location.pathname) && <p className="demo-note" role="status">Demo veri · İzole karantina arşivi. Ticari analiz veya satış verisi olarak kullanılmaz.</p>}
        {mode && profile && (catalogPaths.includes(location.pathname) || location.pathname.startsWith("/urun/")) && <DataStatus key={`${mode}-${location.pathname}`} mode={mode} />}
        {environment.error && <div className="error retry" role="alert"><span>{environment.error}</span><Button variant="outline" onClick={environment.reload}>Yeniden dene</Button></div>}
        {sessionError && <div className="error retry" role="alert"><span>{sessionError}</span><Button variant="outline" onClick={() => { setSessionError(""); setInitializing(true); setSessionAttempt((n) => n + 1); }}>Yeniden dene</Button></div>}
        {(environment.loading || initializing) && <div className="panel" role="status"><span className="sr-only">Çalışma alanı yükleniyor.</span><div className="skeleton chart-skeleton" /></div>}
        {mode && profile && location.pathname === "/" && <Suspense fallback={null}><GettingStarted key={`${mode}-${profile.organizasyon.id}-${profile.id}`} mode={mode} profile={profile} /></Suspense>}
        {mode && !initializing && <Suspense fallback={<p role="status">Sayfa yükleniyor…</p>}><Routes>
          <Route path="/urun/:id" element={<ProductDetailPage />} />
          <Route path="/yonetim" element={profile?.platform_yonetimi ? <AdminPage /> : <Empty>Platform yönetimi için yetki gerekiyor.</Empty>} />
          {pages.map(({ path, view: View }) => <Route key={path} path={path} element={profile ? <View mode={mode} profile={profile} /> : path === "/" ?
            <OverviewPage mode={mode} guest /> :
            <div className="panel"><Empty>Bu modülü kullanmak için giriş yapın.</Empty><Button className="mt-4" onClick={() => setDialog("login")}>Giriş yap</Button></div>} />)}
          <Route path="*" element={<div className="panel"><Link className="inline-link" to="/">Pazar özetine dön</Link></div>} />
        </Routes></Suspense>}
        {environment.empty && <Empty>Ortam yapılandırması bulunamadı. Uygulamayı DermaAI yerel sunucusuyla başlatın.</Empty>}
      </main>
    </div>
    {dialog && <Dialog key={dialog} title={{ login: "Hesabınıza giriş yapın", register: invitation ? "Ekibe katılın" : "Deneme hesabı oluştur", search: "Çalışma alanında ara", notifications: "Bildirimler", profile: "Kullanıcı profili" }[dialog]} close={() => setDialog(null)}>
      {(dialog === "login" || dialog === "register") && <AuthForm invitation={invitation} registration={dialog === "register"} switchMode={() => setDialog(dialog === "register" ? "login" : "register")} signIn={(user) => { setInvitation(undefined); setProfile(user); setSessionError(""); setDialog(null); }} />}
      {dialog === "search" && <SearchDialog authenticated={!!profile} close={() => setDialog(null)} />}
      {dialog === "notifications" && (profile ? <Notifications signOut={() => { setProfile(null); setDialog(null); }} /> :
        <div className="stack"><p className="muted">Fiyat alarmlarını görmek için giriş yapın.</p><Button disabled={!mode} onClick={() => setDialog("login")}>Giriş yap</Button></div>)}
      {dialog === "profile" && profile && <div className="stack">
        <dl className="profile"><div><dt>Kullanıcı</dt><dd>{profile.ad_soyad || profile.eposta}</dd></div><div><dt>E-posta</dt><dd>{profile.eposta}</dd></div><div><dt>Kuruluş</dt><dd>{profile.organizasyon.ad}</dd></div></dl>
        {logoutError && <p className="error" role="alert">{logoutError}</p>}
        <Link to="/hesap" className="inline-link" onClick={() => setDialog(null)}>Hesap ayarları</Link>
        {profile.platform_yonetimi && <Link to="/yonetim" className="inline-link" onClick={() => setDialog(null)}>Platform yönetimi</Link>}
        <Button variant="outline" disabled={loggingOut} onClick={() => void signOut()}><LogOut />Çıkış yap</Button>
      </div>}
    </Dialog>}
  </div>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>);
