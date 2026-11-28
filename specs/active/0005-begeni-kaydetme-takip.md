# Spec 0005 — Beğeni, kaydetme, takip (mini)

- Status: In progress
- Mode: lite
- Source: hackathon planı, `docs/product-plan.md` (P1: beğeni, kaydetme, takip)

## Intent
Siteye giriş yapan üye, sosyal medyadaki gibi eserleri beğenir, kaydeder ve üreticileri takip eder.
Kaydettiklerini ayrı bir sayfada görür. Üretici, beğeni ve yeni takipçi için bildirim satırı alır.

## Changed behavior
- [x] CB-1 — `PUT/DELETE /works/{slug}/like` ve `/save`: yalnızca yayındaki eser; tekrar basmak bir şey
  değiştirmez (idempotent); `like_count` aynı işlemde güncellenir.
- [x] CB-2 — `PUT/DELETE /creators/{slug}/follow`: kendini takip etmek reddedilir (`cannot_follow_self`).
- [x] CB-3 — `GET /me/work-state/{slug}` üyenin o eseri beğenip kaydettiğini ve eserin üreticilerinden
  hangilerini takip ettiğini söyler; `GET /me/saved` kaydedilenleri listeler.
- [x] CB-4 — Sitede eser sayfasında beğeni sayısı; girişliyken "Beğen", "Kaydet", "Takip et"
  düğmeleri; başlıkta "Kaydettiklerim". Süresi dolan erişim anahtarı sessizce yenilenir.
- [x] CB-5 — Beğeni ve yeni takipçi, eser sahibine/üreticiye bildirim satırı yazar (kendine değil).

## Preserved behavior
- [x] PB-1 — Girişsiz ziyaretçi siteyi aynen gezer; düğmeler yerine "Giriş yap" görür.
- [x] PB-2 — `scripts/check` yeşil; önceki spec'lerin testleri değişmeden geçer.

## Out of scope
Yorum, şikâyet, bildirim listesi ekranı, takip edilenlerin akışı, Flutter.

## Definition of Done
- [x] `scripts/check` green
- [ ] Criterion ↔ evidence table complete for CB-* and PB-*

## Evidence
| Criterion | Evidence |
| --- | --- |
| CB-1 | `backend/tests/integration/test_social.py::test_likes_are_counted_once_and_can_be_taken_back` (double click = 1 like) |
| CB-2 | `test_following_a_creator_but_never_oneself` |
| CB-3 | `test_saved_works_are_listed_and_drafts_cannot_be_liked`, `test_following_a_creator_but_never_oneself` |
| CB-4 | `site/tests/test_social.py`; browser as Deneme Üye 1: Beğen → "Beğendin (1)", Kaydet → "Kaydedildi" and listed in Kaydettiklerim, Takip et / Takip ediliyor both ways; an expired access token was renewed on the work page |
| CB-5 | `SocialService._notify` (like and new follower; never to oneself) |
| PB-1 | `test_a_visitor_sees_the_count_and_a_sign_in_link` |
| PB-2 | `scripts/check` green, 17 steps |

Found while trying it in the browser and fixed: the forms' CSRF token was derived from the whole
cookie, which a silent refresh replaces, so a page rendered during a refresh posted a stale token
(403). It now comes from a random `form_key` made at sign-in and kept on refresh; regression test
`test_a_page_rendered_before_a_refresh_still_posts_a_valid_token`.
