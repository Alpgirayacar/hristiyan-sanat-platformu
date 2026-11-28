# Spec 0008 — Üretici başvurusu: sitede form, panelde onay (mini)

- Status: In progress
- Mode: lite
- Plan: bu dosyanın sonunda
- Source: Kullanıcı isteği, 2026-11-28 — "Form zaten siteden açılacak. Biz bu insanları onaylayacağız ve ondan sonra giriş yapabilecekler."
- Design: tasarım 3 (sarı-turuncu yazar formu); paneldeki `works/profile.html` görünümü siteye taşınır
- Supersedes: 0006/CB-3 ("Yazar ol" panele gider), 0006/CB-4 (yazar formu yalnızca panelde)

## Intent
Üretici olmak isteyen kişi sitede, giriş yapmadan, sarı-turuncu "Üretici kayıt formu"nu doldurur.
Başvuru panelde bekler. Yönetici onaylayınca o e-posta için bir üretici hesabı açılır ve kişi bu
e-postayla Google/Apple üzerinden panele girip eser yükler. Bugün Google girişi yalnızca kayıtlı
e-postaları kabul ettiği için, onay adımı aynı zamanda hesabın açıldığı adımdır.

## Changed behavior
- [x] CB-1 — Sitedeki "Üretici ol" `/uretici-ol` sayfasını açar. Formda bulunanlar: kullanıcı adı, e-posta
      (girişte kullanılacak Google/Apple adresi), yazı türleri (en az bir), pastör adı ve açık rıza,
      ad-soyad, doğum tarihi, şehir, tanıtım yazısı ve doğruluk onayı. Form CSRF, honeypot ve
      Turnstile ile korunur; giriş gerekmez.
- [x] CB-2 — Kurallar paneldeki formla aynıdır. Pastör adı açık rıza olmadan kabul edilmez,
      doğum tarihi 1900 ile bugün arasında olmalıdır, doğruluk onayı zorunludur. Aynı e-posta için
      bekleyen bir başvuru ya da açık bir hesap varsa yeni başvuru alınmaz ve kişiye açık bir mesaj
      gösterilir.
- [x] CB-3 — Panelde yeni "Başvurular" sayfası vardır (yönetici ve süper yönetici). Liste önce
      bekleyenleri gösterir. Detay sayfasında tüm bilgiler, "Onayla" düğmesi ve not alanıyla
      "Reddet" düğmesi bulunur.
- [x] CB-4 — Onay, o e-posta için `creator` rolünde, etkin bir kullanıcı açar. Başvurudaki bilgiler
      (alanlar, ad, tanıtım, pastör adı + rıza, doğum tarihi, şehir) üretici profiline kopyalanır.
      Kişi Google girişiyle panele girer ve doğrudan "Eserlerim" sayfasına düşer; profili sonradan
      "Profilim"den düzenleyebilir.
- [x] CB-5 — Pastör adı, doğum tarihi, şehir ve e-posta sitede hiçbir yerde gösterilmez. KVKK
      metnine "Üretici başvuru bilgileri" satırı eklenir. İşlem kaydı onay ve reddi de kaydeder.

## Preserved behavior
- [x] PB-1 — Mevcut üreticiler ve deneme hesapları panele eskisi gibi girer; paneldeki "Profilim"
      formu çalışmaya devam eder.
- [x] PB-2 — Okuyucu girişi (site) ve iletişim formu değişmez.
- [x] PB-3 — Kayıtlı olmayan bir e-postayla Google girişi hâlâ reddedilir. Hesap yalnızca onayla açılır.

## Out of scope
- Başvuru sahibine e-posta gönderme. Mail altyapısı yok; onay ya da ret bilgisi şimdilik elle iletilir.
- Reddedilen başvuruların otomatik silinmesi (KVKK saklama süresi `docs/open-issues.md`'ye yazılır).
- Gerçek Apple girişi.

## Definition of Done
- [x] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-* (UI: before/after screenshots)
- [ ] Spec moved to `specs/done/` (immutable there)

## Plan
1. Model + migration 0007: `creator_applications` tablosu (başvuru alanları, durum
   pending/approved/rejected, karar notu, karar veren, zamanlar; e-posta başına tek bekleyen başvuru).
2. Repository + `CreatorApplicationService`: oluştur (0006 profil kurallarıyla aynı doğrulama), listele, onayla
   (kullanıcı + yazar profilini tek işlemde açar), reddet.
3. API: `POST /api/v1/creator-applications` (rank `site`, iletişim formu gibi hız sınırı ve Turnstile);
   `GET` liste/detay, `POST …/approve`, `POST …/reject` (rank `admin`). `permissions.RULES` satırları.
4. Site: `/uretici-ol` sayfası. `writer-*` stilleri `site.css`'e taşınır. "Üretici ol" bağlantıları buraya
   döner. Başarı ekranında "Onaylandığında bu e-postayla panele giriş yapabilirsiniz" ve panel giriş bağlantısı.
5. Panel: "Başvurular" menüsü (admin+), liste ve detay şablonları, onay/ret formları.
6. KVKK metni, `docs/access-control.md` (kendi kendine kayıt satırı) ve `docs/open-issues.md` güncellenir.
7. Testler: backend birim + entegrasyon (oluştur/kurallar/çift başvuru/onay → giriş açılır/ret), site
   formu, panel sayfaları. `scripts/check`, ardından tarayıcıda uçtan uca deneme ve sunumun güncellenmesi.
