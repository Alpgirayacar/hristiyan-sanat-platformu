# Ürün planı: Hristiyan sanat platformu

Canlı plan dokümanı: <https://claude.ai/artifact/W9DqCBjjgLoDUjpi2XC4wK>. Bu dosya onun koda
uygulanmış hâlidir. İkisi çelişirse **kod ve bu dosya** geçerlidir.

Hristiyan içerik üreticilerinin şiir, ilahi, dua, makale, hikâye, karikatür ve görsellerini
paylaştığı, herkesin okuyup dinleyebildiği bir platform. Proje
[`python-base-big-layered`](architecture.md) şablonundan türetildi.

## Temel kararlar

- **Herkese açık, giriş isteğe bağlı.** Site ve Flutter uygulaması giriş yapmadan gezilir. Google
  veya Apple ile giren `member` olur; beğenir, kaydeder, takip eder, yorum yazar.
- **Yükleme yalnızca panelden.** Panele ilk kez giren kişi `creator` olur, alanlarını seçer
  (yazar, şair, müzisyen…) ve yalnızca o alanların yükleme formlarını görür.
- **Adminler şablondaki gibi eklenir.** Superadmin, paneldeki kullanıcı yönetiminden rolü yükseltir.
- **Yerelde giriş tek tık.** `DEV_LOGIN=true` iken "Google ile giriş" ve "Apple ile giriş"
  butonları dış servise gitmeden deneme hesabıyla giriş yapar. Canlıda `DEV_LOGIN` kapalıdır.

## Mimari

```mermaid
flowchart TB
  web["Ziyaretçi ve üye<br/>web tarayıcısı"] -->|HTML| site["site/ · FastAPI + Jinja2<br/>herkese açık site, üye girişi"]
  mob["Mobil uygulama<br/>Flutter"] -->|Bearer token| api
  staff["Üretici, moderatör, admin<br/>web tarayıcısı"] -->|HTML| admin["admin/ · Flask<br/>eser yükleme ve moderasyon"]
  site -->|"site anahtarı + üyenin token'ı"| api["backend/ · FastAPI /api/v1<br/>api → service → repositories | integrations → models → core"]
  admin -->|Bearer token| api
  api --> db[(PostgreSQL)]
  api --> s3[(Dosya deposu S3)]
  api --> idp[Google ve Apple]
```

Veritabanına yalnızca backend bağlanır; tüm iş kuralları servis katmanındadır.

## Adlandırma: şablon adı → bu projedeki anlamı

Şablondaki adlar üç uygulamada yaklaşık 900 yerde geçtiği için korundu; yalnızca anlamları genişledi.

| Kodda (tablo / sınıf) | Bu projede | Not |
| --- | --- | --- |
| `users` / `User` (eski `admin_users`) | Giriş yapan herkes | Roller: `member`, `creator`, `editor`, `admin`, `superadmin` |
| `articles` / `Article` | Eser | `kind` = tür (şiir, ilahi, dua…) |
| `categories` / `Category` | Konu (Noel, Umut…) | İsteğe bağlı; bir ilahinin konusu olmayabilir |
| `authors` / `Author` | Üretici profili | `user_id` ile kullanıcıya bağlı |
| `creator_fields` / `CreatorField` | Üreticinin alanları | Hangi türleri yükleyebileceğini belirler |

## Roller

Sıra: `anonymous < site < member < creator < editor < admin < superadmin`. Bir rol, solundakilerin
yapabildiği her şeyi yapar.

| Rol | Kim | Yapabilecekleri |
| --- | --- | --- |
| Ziyaretçi | Herkes | Yayındaki eserleri okur, dinler, arar |
| `member` | Sitede/uygulamada giren herkes | Beğenir, kaydeder, takip eder, yorum yazar, şikâyet eder |
| `creator` | Panele giren herkes | Kendi alanlarının türlerinde eser yükler, kendi eserlerini düzenler |
| `editor` | Moderatör | Onaylar/reddeder, yorum gizler, her türde yükler, konuları düzenler |
| `admin` | Site yöneticisi | Engeller, üretici alanlarını değiştirir, güvenilir/öne çıkan işaretler |
| `superadmin` | Proje sahibi | Kullanıcı ekler, rol değiştirir, audit log'u okur |

Sahiplik ("üretici yalnızca kendi eserini düzenler") ve alan ("yalnızca kendi alanının türünü
yükler") kuralları servis katmanında denetlenir; `permissions.RULES` yalnızca en düşük rolü söyler.

## Eser türleri ve üretici alanları

| `kind` | Tür | Zorunlu içerik | Yükleyebilen alan |
| --- | --- | --- | --- |
| `article` | Makale | Metin | `writer` |
| `prose` | Düz yazı | Metin | `writer` |
| `prayer` | Dua | Metin; isteğe bağlı ses | `writer` |
| `poem` | Şiir | Metin | `poet` |
| `story` | Hikâye | Metin | `storyteller` |
| `testimony` | Tanıklık | Metin; isteğe bağlı ses | `witness` |
| `cartoon` | Karikatür | En az 1 görsel (galeri) | `illustrator` |
| `artwork` | Görsel sanat | En az 1 görsel (galeri) | `illustrator` |
| `hymn` | İlahi / müzik | Ses (MP3, ≤ 100 MB) + kapak; isteğe bağlı sözler, YouTube bağlantısı | `musician` |

Eşleme kodda tek yerde durur: `backend/app/models/content.py` → `FIELD_KINDS`. Editör ve üstü her
türü yükleyebilir.

## Yayın ve moderasyon

`draft → pending → published`, ya da `pending → rejected` (düzenleyip yeniden gönderilir).

1. Üretici panelde kendi alanının formuyla eseri oluşturur (`draft`, yalnızca sahibine görünür).
2. "Gönder" der ve eserin kendisine ait olduğunu beyan eder (`rights_declared_at`).
3. Güvenilir değilse `pending` olur ve moderasyon kuyruğuna düşer; güvenilirse doğrudan `published`.
4. Moderatör onaylar veya notla reddeder; üretici bildirim alır.

## Veri modeli (migration `0003`)

| Tablo | Değişiklik | Veritabanının garanti ettiği |
| --- | --- | --- |
| `users` | `admin_users`'tan yeniden adlandırıldı; `google_sub`, `apple_sub` | Rol listesi; e-posta küçük harf ve tekil; sağlayıcı kimliği tekil |
| `authors` | `user_id` (tekil), `headline`, `is_trusted`, `is_featured` | Bir kullanıcıya en fazla bir profil |
| `creator_fields` | Yeni | Alan listesi; profil başına alan tekil |
| `articles` | `kind`, `owner_user_id`, `lyrics_html`, `external_url`, `like_count`, `comment_count`, `rights_declared_at`, `reviewed_by_user_id`, `reviewed_at`, `review_note`; durumlara `pending`, `rejected` | Tür ve durum listesi; taslak dışı her eserde telif beyanı; `external_url` yalnızca `https://`; sayaçlar negatif olamaz |
| `work_likes`, `work_saves` | Yeni | (kullanıcı, eser) birincil anahtar: iki kez beğenilemez |
| `follows` | Yeni | (takipçi, üretici) birincil anahtar |
| `comments` | Yeni | Düz metin, boş olamaz, ≤ 2000 karakter; `visible` / `hidden` |
| `reports` | Yeni | Hedef türü, sebep ve durum listesi; üye başına hedef başına tek şikâyet; kapalı şikâyette `resolved_at` dolu |
| `notifications` | Yeni | Bildirim türü listesi |

## Güvenlik incelemesi için notlar

- **Taslak görünürlüğü düzeltildi.** Şablonda "yayınlanmamış eserleri görebilir" kontrolü "giriş
  yapmış kişi" üzerindendi. Üye rolü eklenince bu, herhangi bir üyenin taslakları görmesi demekti.
  Kontrol artık "editör ve üstü" (`backend/app/api/routes/articles.py`, `_published_only`).
- **Yerel tek tık giriş (spec 0003).** `POST /auth/dev-login` yalnızca `@demo.example.com`
  hesaplarına girer; `AUTH_DEV_LOGIN` canlıda kapalıdır, site `https` adreste bu ayarla açılmaz.
  Sitede üye oturumu imzalı, HttpOnly bir çerezdir; çıkış oturuma bağlı bir anahtarla korunur.
- **Sahiplik ve alan kuralı (spec 0004).** `WorkService`: üretici yalnızca kendi eserini görür,
  düzenler, siler (başkasınınki 404); yalnızca alanının türlerini yükler; durumu, slug'ı ve
  krediyi gönderemez (bilinmeyen alan 422). Gönderme telif beyanı ve türün zorunlu içeriği ister.
  Bir üreticiyi güvenilir yapmak (incelemesiz yayın) yalnızca admin'in işidir.
- **Henüz olmayanlar.** Beğeni, kaydetme, takip, yorum, şikâyet uçları; sayaçların güncellenmesi;
  kendini takip etme yasağı; gerçek Google/Apple doğrulaması; çoklu görsel galerisi.

## Deneme verisi (yalnızca yerel)

`docker compose exec backend python -m scripts.seed_demo`: 4 admin (1 superadmin, 2 admin,
1 editör), 5 üretici (yazar, şair, müzisyen, çizer, hikâyeci), 2 üye, 5 konu ve her üreticiye
2 örnek eser. Hesapların hepsi `@demo.example.com`. Ortam `local` değilse çalışmaz; tekrar
çalıştırmak bir şey çoğaltmaz. İçerik `backend/scripts/demo_data.json` dosyasındadır.
