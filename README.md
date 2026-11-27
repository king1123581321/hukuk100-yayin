# Hukuk 100 — planlı yayın (GitHub Actions)

30 gün × 3 = 90 gönderi (`takvim/`), her gün **10:00 / 15:00 / 20:00 (TSİ)** otomatik paylaşılır.
Bilgisayarın kapalı olsa da çalışır. Hangi platformun anahtarını eklersen o platform açılır.

| Platform | Ne paylaşılır | Gerekli gizli değişkenler (Secrets) |
|---|---|---|
| X | 4 görsel + metin (5. görsel varsa yanıtta) | `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_SECRET` |
| Instagram | Kaydırmalı gönderi + gönderiye yönlendiren hikaye | `IG_USER_ID`, `IG_ACCESS_TOKEN` |
| TikTok | Fotoğraf gönderisi | `TIKTOK_ACCESS_TOKEN` (+ alan adı doğrulaması, aşağıya bak) |

## 1. Depoyu GitHub'a yükle (bir kez)
1. github.com → **New repository** → ad: `hukuk100-yayin` → **Public** seç (Instagram/TikTok görselleri herkese açık bir adresten çeker; depoda anahtar yoktur, anahtarlar Secrets'ta durur) → Create.
2. Bu klasörde PowerShell'de:
   ```powershell
   git remote add origin https://github.com/<KULLANICI_ADIN>/hukuk100-yayin.git
   git push -u origin main
   ```

## 2. Anahtarları ekle
Depo → **Settings → Secrets and variables → Actions → New repository secret**.

**X (en kolayı):** developer.x.com → uygulama oluştur → *User authentication settings*: **Read and write** → *Keys and tokens*: API Key/Secret ve Access Token/Secret üret (yazma iznini açtıktan **sonra** yeniden üret).

**Instagram:** Hesap Profesyonel (✓) olmalı ve bir **Facebook Sayfasına bağlanmalı** → developers.facebook.com'da uygulama → *Instagram Graph API*, izinler: `instagram_basic`, `instagram_content_publish`, `pages_show_list` → uzun süreli erişim anahtarı (60 günde bir yenilenir) ve Instagram iş hesabı kimliği (`IG_USER_ID`).

**TikTok:** developers.tiktok.com'da uygulama + **Content Posting API**. TikTok, görsel adresinin alan adını doğrulamanı ister ve denetimden geçmeyen uygulamalar yalnızca "sadece ben" paylaşabilir. Onay gelene kadar TikTok'u boş bırak.

## 3. Dene
Depo → **Actions → Hukuk 100 planlı yayın → Run workflow** (*Sadece dene* işaretli) → kayıtlarda o saatin gönderisini ve aktif platformları görürsün. Sonra zamanlayıcı kendiliğinden çalışır.

## Nasıl çalışır?
- `publish.py`, o anki saat dilimine düşen gönderiyi `takvim/manifest.json`'dan bulur; GitHub'ın zamanlayıcı gecikmelerine karşı 4 saatlik pencere kullanır.
- Paylaşılanlar `state/published.json`'a yazılır; aynı gönderi iki kez paylaşılmaz, hatalı platform bir sonraki çalışmada yeniden denenir.
- Her metin yayından önce yasaklı ifade denetiminden geçer.
- İçerik, `hukuk-ai-agent` projesindeki `config/plan_30gun.py` + `scripts/build_takvim.py` ile üretildi; dayanak maddeler mevzuat.gov.tr'den 27.11.2026'da doğrulandı.

> Genel bilgilendirme amaçlıdır; hukuki danışmanlık yerine geçmez.
