# Spec 0006 — CALMIH tasarımı ve yazar kayıt formu (mini)

- Status: In progress
- Mode: lite
- Source: tasarım görselleri 1–6 (Web Sitesi Sayfası Tasarımı), sahibi onayı 2026-11-28
- Design: ana sayfa = 1/2, eser listesi = 5, giriş = 4, yazar kayıt formu = 3

## Intent
Site ve panel CALMIH tasarımına geçer. Yazar kayıt formu tasarım 3'teki alanları toplar; pastör
adı dini inancı gösterebileceği için yalnızca açık rızayla saklanır ve sitede hiç görünmez.

## Changed behavior
- [x] CB-1 — Ana sayfa: geçişli kahraman alanı, "İçerisi Seni Çağırıyor", "Haftanın Favorisi"
  (`GET /discover`: son 7 günün en çok beğenileni, yoksa tüm zamanların).
- [x] CB-2 — Eser listesi: üretici kutulu kartlar; yan sütunda haftanın yazarı ve resmi.
- [x] CB-3 — Giriş sayfaları sarı-turuncu form tasarımında; başlıkta "Yazar ol" (panel) ve
  "Okuyucu ol" (site girişi).
- [x] CB-4 — Panelde yazar kayıt formu: kullanıcı adı, yazı türü, pastör adı + açık rıza, adı
  soyadı, doğum tarihi, şehir, e-posta, kendini tanıt, doğruluk onayı (zorunlu).
- [x] CB-5 — Pastör adı rızasız kaydedilmez (veritabanı kısıtı da var); ad silinince rıza kalkar.
  Pastör adı, doğum tarihi, şehir sitedeki hiçbir yanıtta yoktur.

## Preserved behavior
- [x] PB-1 — Önceki spec'lerin testleri geçer; `scripts/check` yeşil.
- [x] PB-2 — KVKK sayfası yeni verileri ve açık rıza dayanağını gösterir.

## Evidence
| Criterion | Evidence |
| --- | --- |
| CB-1 | `test_discover_picks_the_most_liked_published_work`; tarayıcı: ana sayfada "Hackathon Duası" haftanın favorisi |
| CB-2 | tarayıcı: /articles kartlar + yan sütun |
| CB-3 | tarayıcı: /login tasarım 4 görünümü; `site/tests` |
| CB-4 | `admin/tests/test_works.py::test_the_writer_form_sends_the_signup_details`; tarayıcı: /my/profile |
| CB-5 | `test_a_pastor_name_needs_explicit_consent_and_clearing_it_withdraws`, `test_private_details_never_reach_the_site`; tarayıcı: rızasız kayıt veritabanına yazılmadı |
| PB-1 | `scripts/check` green, 17 steps |
| PB-2 | `site/app/templates/privacy.html`, Docs taslağı güncel |

## Out of scope
Gerçek yazı tipleri (sistem yazı tipleri kullanılıyor), profil fotoğrafı yükleme, mobil uygulama.
