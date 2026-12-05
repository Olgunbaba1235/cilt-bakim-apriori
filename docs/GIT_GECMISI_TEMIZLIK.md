# Git geçmişinden kişisel telefon numarasının temizlenmesi: güvenli plan

> **Durum:** PLAN. Hiçbir adım uygulanmadı. Force-push, proje sahibinin açık onayı olmadan yapılmayacak.

## 1. Etki analizi (5 Aralık 2026)

Numara (`+90 543 … 72` ve `wa.me/90543…`) şu commit'lerde bulunuyor (`git log --all -S`):

| Commit | Dal | Dosya |
|---|---|---|
| `f64460a` Update app.py | `main` | app.py |
| `22406e2` | `main` | app.py |
| `ba0f6cf` | `duzeltme/satilabilir-surum` | app.py |
| `3ba84c0` | `duzeltme/satilabilir-surum` | pages/2_Kendi_Verinle_Analiz.py |

Güncel dosyalarda numara yoktur. Sorun yalnız geçmiştedir.

**Önemli kısıtlar:**
- Numara herkese açık bir repoda yayımlandı. Klonlar, fork'lar ve arama motoru önbellekleri onu tutabilir; geçmişi temizlemek bunları geri almaz.
- GitHub, PR'lar için `refs/pull/<n>/head` referanslarını saklar. Bu referanslar kullanıcı tarafından yeniden yazılamaz; eski commit'ler PR sayfasından erişilebilir kalır. Tam temizlik için GitHub Destek'e "sensitive data removal" talebi gerekir.

## 2. Ön koşullar

1. Açık PR'ların durumu netleşir. Bu planda önerilen sıra şu: önce PR #1 birleştirilir, sonra temizlik yapılır. Böylece tek bir dal (`main`) yeniden yazılır.
2. Repoya yazma yetkisi olan herkese haber verilir: temizlikten sonra herkesin yeniden klonlaması gerekecek.
3. Tam yedek alınır:
   ```bash
   git clone --mirror https://github.com/Olgunbaba1235/cilt-bakim-apriori.git yedek-cilt-bakim-apriori.git
   tar czf yedek-$(date +%Y%m%d).tgz yedek-cilt-bakim-apriori.git
   ```

## 3. Temizlik (yerel, geri alınabilir)

```bash
pip install git-filter-repo
git clone --mirror https://github.com/Olgunbaba1235/cilt-bakim-apriori.git temiz.git
cd temiz.git
cat > ../degistir.txt <<'EOF'
regex:\+?90\s?543\s?932\s?23\s?72==>[KALDIRILDI]
regex:905439322372==>[KALDIRILDI]
EOF
git filter-repo --replace-text ../degistir.txt --force
# Doğrulama: hiçbir commit'te kalmamalı
git log --all -S "932 23 72" --oneline     # boş olmalı
git log --all -S "905439322372" --oneline  # boş olmalı
```

`--replace-text` yalnız eşleşen metni değiştirir; dosyaların geri kalanı ve yazarlık bilgisi korunur. Commit kimlikleri değişir.

## 4. Yayınlama (YALNIZ ONAYLA)

```bash
# Dal korumaları varsa geçici olarak kaldırılır
git push --force --mirror origin
```

Ardından:
1. GitHub Destek → "Remove sensitive data" formu: repo adı, etkilenen commit SHA'ları ve PR numaraları (`refs/pull/*`) bildirilir; önbellekli görünümlerin temizlenmesi istenir.
2. Dal korumaları geri açılır.
3. Tüm katkıcılar eski klonlarını siler ve yeniden klonlar. Eski klondan yapılan bir push, numarayı geri getirebilir.

## 5. Geri dönüş

Bir sorun çıkarsa: `git push --force --mirror` komutu 2. adımdaki yedek ayna repodan çalıştırılır.

## 6. Bundan sonrası için önlemler

- Kişisel iletişim bilgisi kodda tutulmaz; `.env` / `DERMAAI_CONTACT_EMAIL` kullanılır.
- CI'a `gitleaks` ya da benzeri bir gizli bilgi taraması eklenmesi önerilir. Bu PR'da eklenmedi; ayrı bir karar konusudur.
