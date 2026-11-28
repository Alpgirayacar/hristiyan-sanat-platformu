# Spec 0004 — Üretici yükleme alanı ve moderasyon (mini)

- Status: In progress
- Mode: lite
- Source: hackathon planı, `docs/product-plan.md` ("Üretici yükleme alanları", "Yayın ve moderasyon")

## Intent
Üretici panele girince yalnızca kendi alanlarının yükleme düğmelerini görür; her tür kendi formunu
açar (ilahi: ses dosyası + kapak fotoğrafı). Gönderilen eser moderasyon kuyruğuna düşer, editör
onaylar veya notla reddeder. Güvenilir üretici incelemesiz yayınlar.

## Changed behavior
- [x] CB-1 — Panel `creator` rolünü kabul eder. İlk girişte alan seçimi istenir; menüde yalnızca
  "Eserlerim", "Profilim" ve alanlarına göre "… yükle" düğmeleri görünür.
- [x] CB-2 — `POST /me/works` yalnızca üreticinin alanının izin verdiği türü kabul eder
  (`kind_not_allowed`); eser `draft` olarak, sahibi ve üretici profili bağlı oluşur.
- [x] CB-3 — Üretici yalnızca kendi eserini görür, düzenler ve (yayında değilse) siler; başkasınınki
  için 404.
- [x] CB-4 — `POST /me/works/{slug}/submit` telif beyanı ister; türün zorunlu içeriği yoksa reddeder
  (ilahi: ses + kapak; karikatür/görsel: kapak görseli; metin türleri: metin). Güvenilir üretici →
  `published`, değilse → `pending`.
- [x] CB-5 — Editör `GET /moderation/works` ile kuyruğu görür; onay → `published`, ret (not zorunlu)
  → `rejected`; üreticiye bildirim satırı yazılır. Reddedilen eser düzenlenip yeniden gönderilir.

## Preserved behavior
- [x] PB-1 — Editör ve üstünün mevcut yazı ekranları ve uçları aynen çalışır.
- [x] PB-2 — Üye (`member`) panele giremez; site yalnızca yayındaki eserleri gösterir.

## Out of scope
Çoklu görsel galerisi (karikatür için şimdilik tek kapak görseli), takipçilere "yeni eser"
bildirimi, beğeni/yorum uçları, sitedeki tür menüsü.

## Plan
1. Backend: `ArticleInput` eser alanları; `WorkService` (profil, alanlar, kendi eserleri, gönderme,
   moderasyon); `/me/*` ve `/moderation/*` uçları; `POST /files` üreticiye açık.
2. Panel: üretici rolü, alan seçimi, Eserlerim, türe göre form, gönder; editör için kuyruk.
3. Testler, `scripts/check`, tarayıcıda deneme.

## Definition of Done
- [x] `scripts/check` green
- [ ] Criterion ↔ evidence table complete for CB-* and PB-*

## Evidence
| Criterion | Evidence |
| --- | --- |
| CB-1 | `admin/tests/test_works.py` (fields first, start page, menu); browser: Deneme Şair sees only Eserlerim, Profilim and "Şiir yükle" |
| CB-2 | `backend/tests/integration/test_works.py::test_a_creator_uploads_only_the_kinds_of_their_fields` |
| CB-3 | `test_a_creator_never_sees_or_edits_someone_elses_work` |
| CB-4 | `test_a_hymn_needs_audio_and_cover_and_the_rights_declaration`, `test_a_trusted_creator_publishes_without_review`; browser: poem submitted → "İncelemede" |
| CB-5 | `test_moderation_approves_or_rejects_with_a_note`; browser: Admin 4 approved "Hackathon Duası", it shows on the site |
| PB-1 | existing article tests green (`test_content.py`, panel article tests) |
| PB-2 | `test_a_member_is_signed_out_again_at_once`; browser: creator gets 403 on /moderation |

Extra: `PATCH /moderation/creators/{slug}` (admins) marks a creator trusted or featured.
