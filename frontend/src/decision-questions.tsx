import { Empty, Panel, display, rows, useData, type Row } from "./components/analytics";

const tl = (value: unknown) => typeof value === "number" ? `${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL` : "—";
const KINDS: Record<string, string> = { tahmin: "tahmin", varsayim: "varsayımsal", gerceklesen: "gerçekleşen (dönem farkı)", karma: "tahmin/varsayım karışık" };
const DECISIONS: Record<string, string> = { acik: "açık", inceleniyor: "inceleniyor", tamamlandi: "tamamlandı", ertelendi: "ertelendi", reddedildi: "reddedildi" };

/** Sabit iş soruları: sonuç, gerekçe, kaynak, aksiyon, belirsizlik, finansal etki. Sayıları motor üretir; LLM kullanılmaz. */
export function DecisionQuestions() {
  const { data, error, loading } = useData<Row>("/satis/karar-sorulari");
  const questions = rows(data?.sorular);
  return <Panel title="İş soruları" note="Her yanıt kural tabanlı motordan gelir; kaynak ve belirsizlik açıktır. Veri girilmediyse yanıt verilmez.">
    {loading && <p role="status">Yanıtlar hazırlanıyor…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {!loading && !error && !questions.length && <Empty>Yanıt için yeterli veri yok.</Empty>}
    <ul className="stack" aria-label="İş soruları">
      {questions.map((q) => <li key={String(q.anahtar)}>
        <details>
          <summary><strong>{String(q.soru)}</strong> · {q.durum === "bulgu" ? String(q.sonuc) : q.durum === "yok" ? "Belirgin bulgu yok" : "Veri yok"}</summary>
          <dl>
            <dt>Sonuç</dt><dd>{String(q.sonuc)}</dd>
            {!!q.gerekce && <><dt>Gerekçe</dt><dd>{String(q.gerekce)}</dd></>}
            <dt>Kaynak</dt><dd>{String(q.kaynak)}{q.etiket ? ` · ${String(q.etiket)}` : ""}</dd>
            {!!q.aksiyon && <><dt>Önerilen aksiyon</dt><dd>{String(q.aksiyon)}</dd></>}
            {typeof q.finansal_etki_tl === "number" && <><dt>Finansal etki</dt><dd>{tl(q.finansal_etki_tl)} / hafta · {KINDS[String(q.finansal_etki_turu)] ?? "varsayım"}</dd></>}
            <dt>Belirsizlik</dt><dd>{String(q.belirsizlik ?? "—")}</dd>
            {rows(q.urunler).length > 0 && <><dt>Ürünler</dt><dd>{rows(q.urunler).map((u) => `${display(u.urun_adi)} (${DECISIONS[String(u.karar)] ?? "açık"})`).join(", ")}</dd></>}
          </dl>
        </details></li>)}
    </ul>
  </Panel>;
}
