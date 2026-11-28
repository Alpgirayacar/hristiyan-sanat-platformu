# Spec 0003 — Giriş butonları ve deneme hesapları (mini)

- Status: In progress
- Mode: lite
- Source: hackathon planı, `docs/product-plan.md` ("Yerel modda giriş tek tık", "Deneme verisi")

## Intent
Yerelde demo yaparken herkes tek tıkla, istediği rolde giriş yapabilsin. Site ve panelde "Google ile
giriş" ve "Apple ile giriş" butonları olur; yerelde ikisi de dış servise gitmeden deneme
hesaplarından birini seçtirir. Deneme verisi tek komutla kurulur.

## Changed behavior
- [x] CB-1 — `POST /auth/dev-login` bir `email` alabilir; yalnızca `@demo.example.com` uzantılı, etkin bir
  hesap için oturum açar. `email` yoksa eski davranış (geliştirici superadmin) sürer. `client`
  artık `site` de olabilir.
- [x] CB-2 — `GET /auth/dev-accounts`, dev girişi açıkken `@demo.example.com` hesaplarını (ad, e-posta, rol)
  döner; kapalıyken 403 `dev_login_off`.
- [x] CB-3 — `python -m scripts.seed_demo` yalnızca `ENVIRONMENT=local` iken 4 admin, 5 üretici, 2 üye
  ve her üreticiye 2 örnek eser (biri yayında, biri incelemede) ekler; tekrar çalıştırılınca
  çoğaltmaz.
- [x] CB-4 — Panelde Google ve Apple butonları vardır; yerelde hesap seçtirir. Panel, editör altı
  rollerin girişini reddeder (`panel_not_allowed`).
- [x] CB-5 — Sitede "Giriş yap" bağlantısı, Google ve Apple butonları ve hesap seçimi vardır; giren
  üyenin adı başlıkta görünür ve çıkış yapabilir.

## Preserved behavior
- [x] PB-1 — Canlıda (`AUTH_DEV_LOGIN=false`) dev girişi ve hesap listesi kapalıdır.
- [x] PB-2 — Google girişi ve mevcut panel akışları aynen çalışır; `scripts/check` yeşildir.

## Out of scope
Gerçek Apple doğrulaması, üretici yükleme alanı ve paneldeki üretici menüsü (sonraki adım),
beğeni/takip/yorum uçları.

## Plan
1. Backend: dev-login `email` + `site` istemcisi, `dev-accounts` ucu, `/auth/me` üyeye açık.
2. `backend/scripts/seed_demo.py`.
3. Panel: giriş sayfasında iki buton + hesap seçimi; editör altı rol reddi.
4. Site: oturum çerezi, giriş sayfası, hesap seçimi, başlıkta ad ve çıkış.
5. Testler, `scripts/check`, uygulamayı ayağa kaldırma.

## Definition of Done
- [x] `scripts/check` green
- [ ] Criterion ↔ evidence table complete for CB-* and PB-*

## Evidence
| Criterion | Evidence |
| --- | --- |
| CB-1 | `backend/tests/integration/test_members.py`: demo sign-in, non-demo address refused |
| CB-2 | `test_dev_accounts_lists_only_active_demo_accounts_highest_role_first` |
| CB-3 | Ran twice locally: "11 users, 5 creators, 5 topics, 10 works, 3 likes, 2 follows", then "nothing new" |
| CB-4 | `admin/tests/test_demo_sign_in.py`; signed in as Admin 1 in the browser |
| CB-5 | `site/tests/test_members.py`; signed in as Deneme Üye 1 in the browser, name and logout in the header |
| PB-1 | `test_demo_accounts_are_hidden_when_dev_login_is_off`, `test_the_account_list_is_closed_without_dev_login`, `test_dev_login_is_refused_on_an_https_address` |
| PB-2 | `scripts/check` green, 17 steps |
