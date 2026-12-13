# Bağımsız denetim raporu · DermaAI 3.0

**11 Aralık 2026 · `dermaai-production` · commit edilmemiş çalışma ağacı (izlenen + izlenmeyen dosyalar dahil).**
**Kapsam ve sınır (dürüstlük notu):** Bu denetimi, kodu yazan aynı model ailesi (Claude) yürüttü; Codex/Gemini ya da insan denetçi değildir ve **bağımsız dış denetimin yerine geçmez**. Önceki raporlar doğrudan kabul edilmedi: aşağıdaki her bulgu kod okuma veya çalıştırılan testle desteklenir. Gerçek müşteri verisi gerektiren hiçbir finansal doğrulama yapılmamıştır ve **tamamlanmış sayılmaz**.

## Yöntem
Kritik dosyalar okundu (`seller_import`, `reconciliation`, `sku_actions`, `ad_calibration`, `advisor`/`analysis.danisman`, `dataset`, `privacy`, `main.py` ara katmanı, `session-gateway.ts`, `runtime_roles`). Hedefli saldırı/uç durum denemeleri yazıldı; bulgular regresyon testine dönüştürüldü. Üçüncü taraf kaynaklarla komisyon tabanı araştırıldı (resmî Trendyol belgesi bulunamadı).

## Bulgular ve durum
| # | Önem | Bulgu | Kanıt | Durum |
|---|---|---|---|---|
| 1 | **Kritik** | **Kiracılar arası sızıntı:** CSV aktarımının tarama kayıtları (`kaynak="seller_file"`; dosya adı, satır sayısı, kuruluş no) `/taramalar` ve `/taramalar/{id}` ile **tüm kuruluşlara** görünüyordu; yalnız `trendyol_seller_api` süzülüyordu. Kuruluş silme (`privacy`) de bu kayıtları temizlemiyordu. Önceki turlarda "tenant izolasyonu doğrulandı" denmişti; testler bu yolu kapsamıyordu. | `dataset.taramalar` süzgeci, `main.tarama`, `privacy.py` kodu; yeni test `test_dosya_aktarim_tarama_kaydi_baska_kurulusa_gorunmez` | **Düzeltildi** (`SATICI_TARAMA_KAYNAKLARI` tek sabit; liste, detay, silme) |
| 2 | **Yüksek** | **Sessiz 1000× hata:** CSV'de `1.234` (Türkçe binlik) ondalık sayı olarak 1,234 okunuyordu (maliyet/fiyat). | `_sayi` davranışı; test `test_belirsiz_sayi_...` | **Düzeltildi**: belirsiz biçim satır hatası olur, ondalık için virgül istenir |
| 3 | **Yüksek** | **Sessiz 100× hata:** Komisyon/KDV sütununa oran yazılırsa (`0,15`) yüzde sanılıp %0,15 saklanıyordu. | aynı test | **Düzeltildi**: (0,1) aralığı reddedilir, "yüzde yazın" |
| 4 | **Yüksek** | **Çifte ciro:** API senkronuyla gelmiş sipariş, aynı sipariş no + barkodla CSV'den (paket no'suz) ikinci kez yazılabiliyordu → ciro/kâr şişer. | test `test_dev_dosya_...kaynaklar_arasi_tekrar_olmaz` | **Düzeltildi** (paket no yoksa sipariş no+barkod eşleşmesi tekrar sayılır). **Kalan risk:** farklı paket no'lu iki kaynak hâlâ çift olabilir; pilotta tek kaynak kullanılmalı |
| 5 | **Yüksek (doğrulanamadı)** | **KDV/komisyon tutarsızlığı:** kâr modeli komisyonu KDV **hariç** cirodan, mutabakat KDV **dahil** tutardan hesaplıyordu. Üçüncü taraf kaynakların çoğunluğu (Paraşüt, Ticimax, Birfatura) KDV hariç + komisyona ayrıca KDV yazıyor; bir kaynak (İkas) kendi içinde çelişkili; **resmî Trendyol belgesi bulunamadı**. Komisyon KDV'si, KDV mükellefi satıcıda indirilebilir gider olduğundan kâr modelinin KDV hariç/KDV'siz komisyon kullanması iktisaden savunulabilir; **nakit hakedişte** ise komisyon+KDV kesilir. | web araştırması (üçüncü taraf), kod | **Kısmen çözüldü:** mutabakat varsayılanı KDV hariç yapıldı (kâr modeliyle tutarlı), "komisyona KDV ekle" seçeneği ve arayüzde seçim eklendi. **Gerçek hakediş olmadan doğrulanamaz → AÇIK** (TASK_QUEUE 8h) |
| 6 | Orta | `kdv=0` (%0 KDV) mutabakatta `or` ile varsayılan %20'ye düşüyordu. | `test_kdv_sifir_gecerli_...` | **Düzeltildi** |
| 7 | Orta | Yükleme belleği: 5 MiB sıkıştırılmış XLSX milyonlarca satıra açılıp tümü listeye alınabiliyordu (bellek tüketimi). | `oku` kodu; test (20.005 satır) | **Düzeltildi** (okuma 20.002 satırda kesilir, açık hata) |
| 8 | Orta | Küçük örneklemde t kritik değeri yaklaşıklığı yanıltıcıydı (df=2: 3,85 yerine 4,30; GA çok dar → yanlış "kalibre" riski). Min. hafta eşiği (10) ile df≥7 olduğundan pratikte etki küçüktü ama aykırı değer atımı sonrası df düşebilir. | sayısal karşılaştırma | **Düzeltildi** (df ≤ 10 için tablo) |
| 9 | Orta | `/analiz/danisman` her çağrıda tam aksiyon hesabını yeniden yapar (3000 SKU/150 bin sipariş ≈ 6 s). LLM kapalıyken bile; hız sınırı uç başına geneldir. | kod; performans ölçümü HANDOFF | **AÇIK** (sonuç önbelleği önerilir; tenant anahtarlı olmalı) |
| 10 | Orta | `/satis/aktar` yükleme gövdesi okunurken "ağır istek" semaforu tutulur; yavaş istemci (slowloris) ağır kapasiteyi kilitleyebilir (kimlik doğrulamalı, hız sınırlı). | `main.py` ara katman | **AÇIK** (gövdeyi semafor dışında okumak veya zaman aşımı) |
| 11 | Orta | Mutabakat gerçek Trendyol hakediş şemasını bilmeden, kullanıcı biçimli (`siparis_no;tur;tutar`) dosya varsayar. Kargo kesintisi sipariş değil paket/desi bazlı olabilir; kampanya/reklam kesintileri hakedişte ayrı kalemlerdir. | tasarım | **AÇIK** (pilotta gerçek dosyayla uyarlanmalı) |
| 12 | Düşük | `kampanya_indirimi` (`indirim`) tutara dahil mi bilinmiyor; sipariş satır tutarının indirim sonrası olduğu varsayılıyor. | `sku_actions.hazirla` | **AÇIK** (pilot) |
| 13 | Düşük | Zaman dilimi: haftalık gruplama UTC günlerine göre; Türkiye saatine göre gün sınırı kayar (≤3 saat). | `_haftalik_seriler` | **AÇIK** (kabul edilebilir) |
| 14 | Düşük | `api/main.py` ~1100 satır; Streamlit ve React yan yana. | dosya | **AÇIK** (mimari borç) |

## Önceki raporların iddialarının doğrulanması
- "Tenant izolasyonu doğrulandı" → **RLS tabloları için doğru** (`check_native_postgres`, `security-final` yeniden koşuldu), **ancak** kuruluşa özel meta veri `scans` tablosunda (platform düzeyi, RLS yok) sızıyordu (#1). Aynı sınıf risk: `scans.parametreler` içinde kuruluş verisi tutan her yeni kaynak; sabit `SATICI_TARAMA_KAYNAKLARI` artık tek doğru yerdir.
- "AI özel veriyi dışarı göndermez" → **doğrulandı**: `llm_ozeti` yalnız `ilgi/skor/pazar` içgörülerini ve izinli sayısal alanları alır; aksiyon/satış içgörüleri filtreden geçmez (`analysis.danisman` kapı koşulu ve `advisor.llm_ozeti` süzgeci okundu; testle kapsanıyor).
- "Finansal hesaplar doğru" → **yalnız elle hesaplı sentetik testlerde**; gerçek veriyle doğrulanmadı.
- Reklam modeli: varsayım/kalibre ayrımı ve yanlış-kalibrasyon oranı testli; nedensellik iddiası yok, doğru etiketlenmiş.

## Doğrulama (bu denetimden sonra, izole ortamlar)
tam pytest **274 geçti, 4 atlandı** · `check_native_postgres` geçti (RLS + içe aktarma yazma yolu) · React derlemesi geçti · `check-e2e-customer.mjs` geçti. Bu denetimde yeniden koşulmayanlar: `security-final`, `check-quality-demo.mjs`, `check-sales-tools.mjs` (değişen kod bunların kapsamında değil ancak `data-import.tsx` e2e ile kapsandı).

## Güçlü yönler (kanıtlı)
Eksik maliyet sıfır sayılmıyor; varsayım/kalibre/tahmin etiketleri tutarlı; gateway yazma izin listesi ve aynı-köken kontrolü; XLSX çıktısında formül enjeksiyonu kapalı; içe aktarmada formül hücresi reddi; RLS + kısıtlı roller.

## Öneri sırası
1. Pilotta gerçek hakediş dosyasıyla komisyon tabanı/KDV ve kargo kalemlerini kesinleştir (#5, #11). 2. Danışman sonucu için tenant anahtarlı kısa önbellek (#9). 3. Yükleme gövdesini semafor dışına al (#10). 4. Dış (insan) güvenlik ve finans denetimi.
