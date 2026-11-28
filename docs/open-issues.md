# Open backend issues — security, privacy and missing pieces

State of `main` at `0832621` (2026-11-28), plus branch `Alvand`. Each item says what is wrong or
missing, where it lives, a suggested fix and how to know it is done. Priorities:

- **P1:** a security or correctness problem on `main` today. Fix before any public demo.
- **P2:** required before launch (app stores, KVKK) or a feature the data model already expects.
- **P3:** groundwork for launch with real Google and Apple accounts.

Already fixed on branch `Alvand` and waiting for review:
- **Spec 0007:** creators could link another creator's cover or MP3 to their own work. File ids are
  public in every work's details.
- **Panel StaffGuard:** creators no longer see staff pages.

The integration tests for both need Docker and have not been run yet.

**Status 2026-11-28 (main):**

| Item | State |
| --- | --- |
| Spec 0007 (file ownership), StaffGuard | Merged; their integration tests ran and pass |
| 1 | Done: `guvenlik-duzeltmeleri` merged |
| 2 | Done: the site sends `X-Client-Address`; the backend believes it only with the site key (`test_open_issues.py`). The panel still shares one bucket for its own users (few, staff and creators). |
| 3 | Done: one notification per receiver, type, actor and work/creator |
| 4 | Done: 60 writes a minute per member or creator (`MEMBER_WRITE_LIMIT_PER_MINUTE`), per worker |
| 5 | Done: a blocked user's works and profile are not found by the site or members; their likes still count (open) |
| 6, 7, 8 | Out of scope by the owner's decision (no comments, reports or blocking for now) |
| App-store items | Out of scope for now (owner's decision) |
| 9–16, smaller notes | Open |

---

## P1 — fix first

### 1. Merge the security fixes on `guvenlik-duzeltmeleri`
The branch is written, but not on `main`. Until it is merged, `main` has three gaps:
- **An approved work edited by a non-trusted creator stays published with the new content.**
  There is no review of the change (`backend/app/service/works.py`, `WorkService.update`). The
  attack: get approved, then swap in different content.
- **The backend accepts panel sessions for members.** Only the panel itself refuses them, and only
  after the session already exists (`admin/app/views/auth.py:_complete`).
- **The audit log records members' likes, saves and follows** (`backend/app/main.py`,
  `AuditMiddleware` uses `caller.is_person`). That is personal data we have no need to keep.

**Done when:** the branch is merged into `main` and `scripts/check` is green.

### 2. All members share one sign-in rate-limit bucket
`authorize()` rate limits `/auth/google`, `/auth/dev-login` and `/auth/refresh` per **client
address** (`backend/app/api/deps.py`, `client_address`). The default is 10 per minute
(`AUTH_RATE_LIMIT_PER_MINUTE`).

Members do not call those endpoints themselves: the **site container** calls them for every member,
and the **panel container** for every panel user. Neither forwards the visitor's address. So all
members share one bucket of 10 per minute. Access tokens last 15 minutes and are refreshed silently,
so roughly 150 active members are enough for everyone to get `429 too_many_requests`.

**Suggested fix:**
- The site and panel send the visitor's address in a header, for example `X-Client-Address`.
- The backend trusts that header **only** on requests that also carry the valid site key, or that
  come from the panel's own key.
- Rate limit by that address. Never trust a forwarded header from anyone else: the mobile app
  reaches the backend directly through Nginx.

**Done when:** a test shows that 11 refreshes from 11 different members through the site key are
not limited, while 11 from one member are.

### 3. Notification flood: like, unlike, like again…
`SocialService.like` writes a `like` notification every time a like row *appears*
(`backend/app/service/social.py`). Liking and unliking in a loop notifies the owner on every
round. `follow` / `unfollow` behaves the same way with `new_follower`.

**Suggested fix:** notify only once per (actor, type, work or creator). Either check for an
existing notification, or add a unique index and insert-if-new. Also see item 4.

**Done when:** a test does like → unlike → like and finds exactly one notification.

### 4. No rate limit on member actions
Only the sign-in endpoints are limited. Like, save and follow, and comments later, can be called
without limit by any member, or by a script holding a member token.

**Suggested fix:** reuse `RateLimiter` per user id, for example 60 writes per minute per member,
on `/works/*`, `/creators/*` and `/me/*` writes. The limiter lives in process memory, and
production runs 2 workers (`docker-compose.prod.yaml`), so the real limit is twice as high.
Acceptable for now; document it.

### 5. A blocked user's works stay public
`users.is_active = false` ends the user's sessions, but their published works, creator profile,
likes and follows stay visible and counted. The model's own comment says "works hidden on the
site" (`backend/app/models/users.py`).

**Suggested fix:** the article and author queries for the site (`published_only=True`) also
require that the owner is active. Decide whether a blocked member's likes still count (suggestion:
no, and filter them in the counter query or recount on block).

**Done when:** a test blocks a creator, and the site key no longer finds their works or profile.

---

## P2 — before launch

### 6. Comments
Tables exist (`comments`, `articles.comment_count`); no endpoints or pages yet.
- Plain text only, 1 to 2,000 characters (database checks exist). Escaped on output, never HTML.
- Endpoints, all published works only:
  - members: write, edit and delete their own comments;
  - public: list a work's visible comments;
  - editors and up: hide and unhide (`status`, `hidden_by_user_id`).
- Keep `comment_count` in the same transaction as the comment row.
- Rate limit (item 4), and notify the work's owner once per comment.

### 7. Reports (required by Apple and Google for user-generated content)
The `reports` table exists, with one report per member per target already enforced by the database.
- Endpoints:
  - members: report a work, a comment or a creator;
  - editors and up: list open reports, then resolve or dismiss them.
- A panel page for the queue.
- `copyright` reports need a takedown record: what was removed, when, by whom, why.

### 8. Members block other members (App Store guideline 1.2)
There is nothing yet. Needs a `user_blocks` table (blocker, blocked). A blocked person's comments
are hidden for the blocker, and the blocked person cannot comment on the blocker's works or follow
them.

### 9. Notifications API
Notifications are written (likes, follows, moderation decisions), but there is no way to read them.

**Needed:**
- `GET /me/notifications` (paged), an unread count, and "mark as read" (`read_at`);
- a page on the site, and a badge in the panel for creators.

Also: old notifications need a clean-up job (see item 11).

### 10. Account deletion and data export (KVKK Art. 11; Apple and Google both require deletion)
- `DELETE /me`: the member deletes their own account. Decide what happens to their data:
  - likes, saves, follows and sessions: delete;
  - comments: delete, or anonymise as "deleted user";
  - a creator's works: delete, or keep with the credit removed (needs a product and legal
    decision);
  - the `users` row: delete, so the email is gone.
- `GET /me/export`: a JSON file of everything we store about the user.
- Google Play also wants a **web page** where deletion can be requested.
- Note the last-superadmin rule (BR-9) when a staff member deletes themselves.

### 11. Retention and clean-up jobs
- `FileService.purge_orphans()` runs only by hand (`backend/scripts/manage.py`). Creators now
  upload, so abandoned uploads pile up. Schedule it, for example a daily task like the Cloudflare
  one in `backend/app/main.py`.
- Expired `auth_sessions` and `refresh_tokens` are never deleted. Add a clean-up for sessions
  ended more than N days ago.
- Old notifications and the audit log need a written retention period (KVKK) and a clean-up job.

### 12. Terms of use and consent records
- A terms-of-use page next to the KVKK page.
- Store per user: the accepted terms version and time, and the privacy-notice version shown.
  Ask again after a new version.
- Fill in the placeholders in `site/app/templates/privacy.html` (company name, address, contact).
  A lawyer must review it.

---

## P3 — groundwork for real sign-in

### 13. Match users by provider subject, not email
`sign_in_with_google` looks users up by email (`backend/app/service/auth.py`). The columns
`google_sub` and `apple_sub` exist but are unused.

**Fix:**
- Store the subject on first sign-in and look it up first afterwards.
- Refuse if the subject is linked to a different row.

Testable today with `FakeIdentity` in `backend/tests/support.py`.

### 14. Self sign-up
Today only addresses a superadmin added can sign in.
- First sign-in on the site or the app creates a `member`.
- First sign-in to the panel either creates a `creator` or asks an admin (open product decision,
  `docs/access-control.md` §10).

Also testable with `FakeIdentity`.

### 15. Apple ID-token verifier
A new `IdentityVerifier` in `backend/app/integrations/identity.py`:
- issuer `https://appleid.apple.com`;
- audience = our bundle or service ids;
- Apple's JWKS keys;
- `email_verified` may arrive as the string `"true"`;
- the email may be a private relay address, so match on `apple_sub` (item 13).

Unit-testable with a locally generated RSA key. Real configuration needs an Apple Developer
account.

### 16. Traffic logs under Law 5651 (decision needed, not code yet)
With user comments and uploads, the platform is probably a hosting provider and may have to keep
traffic logs for a set period. This conflicts with `docs/security.md` ("no IP stored"). It needs
legal advice, then an ADR in `docs/decisions/`.

---

## Smaller notes
- Creator applications (spec 0008): rejected applications are kept with their private details.
  Set a retention period (the KVKK text has a placeholder) and delete them on a schedule. The
  applicant is not told the decision by e-mail yet (no mail service).
- `site/app/member_session.py`: the cookie lives 30 days, but the backend session ends after
  `REFRESH_TOKEN_DAYS` (14). After that the cookie only causes a failed refresh. Align the two, or
  read the lifetime from the backend.
- `SocialService.unlike` / `unsave` answer 404 once a work is no longer published. A member then
  cannot remove a saved item whose work was unpublished. Let removal work on any status.
- `docs/access-control.md` (on `guvenlik-duzeltmeleri`) is the overview of roles, authentication
  and authorization. Keep it updated with each item above.
