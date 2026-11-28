# Access control, security and legal: the full picture

This file explains **who can do what on the platform, how the system knows who is calling, and what
the law and the app stores require from us**. It is the one place to read before touching sign-in,
roles, permissions or personal data. It is updated together with every spec that changes these
areas.

> Written in English on purpose (the project owner does not read Turkish). The detailed rules it
> summarises still live in `docs/security.md`, `docs/domain.md` and `docs/product-plan.md`.

**Status markers used below**

| Marker | Meaning |
|---|---|
| ✅ | Built and covered by tests today |
| 🔨 | Being built in the current spec (0003) |
| 🗓️ | Planned, and can be built and tested on a local machine |
| 🌐 | Needs real external accounts (Google Cloud, Apple Developer, a public domain) — done before go-live |
| ⚖️ | Needs a lawyer's confirmation; the text here is an engineering reading, not legal advice |

---

## 1. Words used in this file

- **Authentication (AuthN):** proving *who* is calling ("this request comes from user 42").
- **Authorization (AuthZ):** deciding *what* that caller may do ("user 42 may edit work 7").
- **Caller:** whoever sends a request to the backend API: a signed-in person, the public site
  (a server), or an anonymous visitor.
- **Session:** one sign-in on one device. It lasts up to `REFRESH_TOKEN_DAYS` (14 by default) and
  can be ended early (sign-out, role change, block).
- **Access token:** a short-lived (15 minutes) signed ticket the client sends with each request.
- **Refresh token:** a long-lived, single-use secret the client trades for a new pair of tokens.

---

## 2. The three apps and who talks to whom

```
Visitor's browser ──HTML──► site/   (public pages)   ──X-Api-Key──────────┐
Staff's browser   ──HTML──► admin/  (panel)          ──Bearer token───────┼──► backend/ (API) ──► PostgreSQL
Mobile app (later) ─────────────────────────────────  ──Bearer token───────┘                 └──► file store, Google, Apple
```

- Only the **backend** touches the database. Every permission decision is made there.
- The **panel** and the **site** hide buttons a user may not use, but that is only cosmetic. The
  backend checks every call again, so a hand-crafted request gets nothing extra.

---

## 3. Roles

Roles form a ladder. Each role can do everything the roles to its left can do.

`anonymous < site < member < creator < editor < admin < superadmin`

| Role | Who | What they may do | Where they sign in |
|---|---|---|---|
| anonymous | Anyone | Health check, try to sign in | — |
| site | The public website (a server, not a person) | Read **published** works, send contact messages, view counts, click stats | — (uses a secret key) |
| `member` | Anyone who signs in on the site or app | Like, save, follow, comment, report | Site, mobile app — **never the panel** 🔨 |
| `creator` | A person who uploads works | Upload works of their own fields (poet → poems), edit **their own** works | Panel |
| `editor` | Moderator | Approve/reject works, hide comments, upload any kind, edit topics | Panel |
| `admin` | Site manager | Block users, change creator fields, mark trusted/featured, messages, settings, redirects | Panel |
| `superadmin` | Project owner | Add users, change roles, read the audit log | Panel |

Hard rules that always hold (✅, tested):
- There is always at least one active superadmin.
- Nobody can change their own role, block themselves or delete themselves.
- Changing someone's role or blocking them ends all their open sessions at once.

---

## 4. Authentication: how the backend knows who is calling

### 4.1 Three kinds of caller (✅)

`AuthService.identify()` in `backend/app/service/auth.py` looks at each request:

1. **`Authorization: Bearer <access token>` present** → a person. The token is checked (see 4.2),
   then the user and the session are loaded **from the database**. If the user is blocked or the
   session was ended, the request is refused immediately, even though the token itself has not
   expired.
2. **`X-Api-Key: <SITE_API_KEY>` present** → the public site. The key is compared in constant time
   (so its value cannot be guessed by timing the answers).
3. **Nothing** → anonymous.

### 4.2 Access tokens (✅)

- Our own JWT, signed with HS256 using `JWT_SECRET` (at least 32 random characters; the backend
  refuses to start with a shorter one).
- Valid for 15 minutes. Contains: issuer, audience, `typ=access`, user id (`sub`), session id
  (`sid`), issue time, expiry and a random id.
- Only HS256 is accepted; an unsigned token (`alg: none`) or one signed with another key is refused.
- **The role is not inside the token.** It is read from the database on every request, so a role
  change takes effect on the very next request.

### 4.3 Refresh tokens and sessions (✅)

- A refresh token is 32 random bytes. The database stores only its sha256 hash, so a database leak
  does not leak usable tokens.
- Each refresh returns a **new** pair and marks the old refresh token as used.
- If a used refresh token is presented again, someone copied it: the **whole session is revoked**
  (theft detection). Two parallel refreshes with one token cannot both succeed (row lock).
- Sign-out revokes the session.

### 4.4 Signing in with an identity provider

| Method | State | Notes |
|---|---|---|
| Google, panel (web) | ✅ code done · 🌐 needs a Google Cloud OAuth client | Authorization code + PKCE + state + nonce in the panel; the backend verifies the ID token's signature, issuer, audience, expiry and `email_verified`. |
| Google, mobile | ✅ API ready · 🌐 needs mobile client ids | Same endpoint, `client: "mobile"`. |
| Apple | 🗓️ verifier · 🌐 needs an Apple Developer account | Required by the App Store if the iOS app offers Google sign-in. |
| Creator application (spec 0008) | ✅ | Anyone fills the sign-up form on the site (`/uretici-ol`, `POST /creator-applications`, site key + captcha). An admin approves it in the panel ("Başvurular"): that opens an active creator account for the address with the form as its profile, so a Google sign-in with that address then works. Rejecting keeps the note; no e-mail is sent yet. |
| Self sign-up (new members) | 🗓️ | Today only addresses a superadmin added, or an approved creator application, can sign in. The *logic* can be built and tested locally with the fake identity provider used in tests; only the real Google/Apple wiring waits for go-live. |
| Member sign-in on the public site | 🗓️ needs a design decision (ADR) | The site would hold the member's session in a cookie and pass the member's token to the API. |

### 4.5 Developer sign-in (local only)

There are no real Google/Apple accounts on a local machine, so the panel has a **"developer
sign-in"** button that skips the provider.

- Works only while `AUTH_DEV_LOGIN=true` (backend) and `ADMIN_DEV_LOGIN=true` (panel).
- The backend **refuses to start** with it on when `ENVIRONMENT=production`; the panel refuses to
  start with it on when its public address is `https://`.
- ✅ today: always signs in as a superadmin (`dev@localhost`).
- 🔨 spec 0003: you can pick the role (creator, editor, admin, superadmin; `member` for API tests
  from a "mobile" client). Each role has its own demo account, `dev-<role>@localhost`. This lets
  every role be tried by hand on a laptop.

---

## 5. Authorization: how the backend decides what a caller may do

There are **two layers**, and both must say yes.

### 5.1 Layer 1: the permission table (✅)

`backend/app/api/permissions.py` lists every endpoint with the **lowest** role allowed:

```python
("GET",  "/articles"):        SITE,       # the public site and every person above it
("POST", "/articles"):        EDITOR,
("GET",  "/users"):           SUPERADMIN,
```

- An endpoint that is **not in the table is superadmin-only** (closed by default). Forgetting a
  row can never open something by accident.
- A test fails if any endpoint is missing from the table, or the table lists one that no longer
  exists.
- The guard runs in front of every endpoint, even one that forgets to ask for the caller.

### 5.2 Layer 2: policies in the service layer (🗓️ spec 0004)

The table can only say "creators and up". It cannot say "**this** creator, for **this** work".
Those rules live in the service layer, in small policy classes:

| Rule | Example |
|---|---|
| Ownership | A creator may edit only works where `owner_user_id` is their own id. Editors and up may edit any. |
| Field | A creator whose only field is `poet` may upload only `poem`. (`FIELD_KINDS` in `models/content.py`.) |
| State | A creator may edit a `draft` or `rejected` work, not a `pending` or `published` one. |
| Visibility | Drafts, pending and rejected works are visible to their owner and to editors and up, never to the public site. |
| File ownership | A creator may attach, read the details of, or delete only files they uploaded. |

A policy failure returns **404** when the caller should not even learn that the thing exists (for
example someone else's draft), and **403** otherwise.

### 5.3 Who may see unpublished works (✅)

The site key and members only ever see **published** works. This is decided in the service, so a
draft cannot leak through a forgotten query parameter.

---

## 6. Audit log

- ✅ Every write request (POST/PUT/PATCH/DELETE) by a signed-in person is recorded: time, email,
  role, method, path, result code. **No request body, no IP address.**
- 🔨 spec 0003: only **panel roles** (creator and up) are recorded. Members' likes and comments
  are everyday activity, not administration; recording them would fill the table and keep personal
  data we do not need.
- Only superadmins can read it.

---

## 7. Other security defaults (✅, see `docs/security.md` for details)

- Every API input is validated; unknown fields are rejected; lengths are limited.
- Errors never contain stack traces, SQL, file paths or secrets.
- Article HTML is cleaned with an allow-list (no scripts, no event attributes, no `javascript:` links).
- Uploaded files are identified **by their content**, not their name. Images are re-saved (removes
  GPS/EXIF data). Zip bombs and decompression bombs are refused.
- Strict Content-Security-Policy on site and panel (no inline scripts or styles).
- CSRF protection on every form in the panel and the site.
- Sign-in endpoints are rate limited.
- Database, file store and backend ports are never exposed to the internet.

---

## 8. Legal and store requirements ⚖️

These apply once members can sign up and post content. Everything here must be confirmed by a
lawyer before go-live.

### 8.1 KVKK (Turkey's Personal Data Protection Law No. 6698)

| Need | What it means for us | Plan |
|---|---|---|
| Privacy notice (*aydınlatma metni*) | Tell users what we collect, why, for how long, who we share it with (Google, Apple, Cloudflare, the file host) | 🗓️ legal pages on the site |
| Lawful basis | Running the account is a contract; anything extra (newsletters, marketing) needs separate explicit consent | 🗓️ consent flags, off by default |
| Data-subject rights (Art. 11) | A user can ask what we hold, ask for correction, ask for deletion | 🗓️ "download my data" and "delete my account" |
| Retention | Keep data only as long as needed; write down how long for each kind | 🗓️ retention table in `docs/security.md` + clean-up jobs |
| VERBİS | Registration with the data protection authority may be required depending on size and data | ⚖️ |
| Data abroad | Google, Apple and Cloudflare process data outside Turkey | ⚖️ check transfer rules |

### 8.2 Law No. 5651 (internet publications)

- Once users can post comments and works, the platform is most likely a **hosting provider**
  (*yer sağlayıcı*).
- That may oblige us to **keep traffic data** for a set period, and to remove illegal content
  after notice.
- ⚠️ This conflicts with our current rule "no IP addresses are stored". It needs an ADR after legal
  advice: what to log, where, for how long, who can read it.

### 8.3 Copyright (FSEK, Law No. 5846)

- ✅ A work cannot leave draft without the uploader's rights declaration (`rights_declared_at`).
- 🗓️ Terms of use: the creator keeps their rights and gives the platform a non-exclusive licence to
  display the work.
- 🗓️ Copyright complaints (`reports` with reason `copyright`) → takedown flow with a record of what
  was removed and why.

### 8.4 Terms of use

- 🗓️ Each user's accepted terms **version** and acceptance time are stored; a new version asks
  again on the next sign-in.
- 🗓️ Minimum age (to decide ⚖️), rules of conduct, what happens on a breach (block).

### 8.5 App Store and Google Play (for the mobile app)

| Requirement | Plan |
|---|---|
| Sign in with Apple when other social sign-in is offered on iOS | 🗓️ verifier · 🌐 Apple account |
| Account deletion inside the app (both stores; Google also wants a web page) | 🗓️ delete-account endpoint |
| User-generated content: report content, **block abusive users**, act on reports quickly, publish contact info | ✅ `reports` table · 🗓️ member-blocks-member, report queue in the panel |

### 8.6 Cookies

- Today: the site sets only a CSRF cookie (strictly necessary). Visitor numbers come from
  Cloudflare Web Analytics, which uses no cookies.
- With member sign-in, a session cookie is added (also strictly necessary). A cookie notice is still
  wise; no consent banner is needed as long as there are no tracking cookies ⚖️.

---

## 9. Roadmap

| Spec | Title | Runs locally? | Contents |
|---|---|---|---|
| **0003** | Roles and access foundation | ✅ fully | Dev sign-in per role, panel only for panel roles, `/auth/me` for every person, the panel knows the creator role, user admin can assign every role, audit log limited to panel roles |
| 0004 | Ownership and moderation | ✅ fully | Policy classes, file ownership, creator uploads limited to their fields, `/me/works`, draft → pending → published/rejected, review queue |
| 0005 | Member activity and safety | ✅ fully | Likes, saves, follows, comments, reports API; member blocks member; a blocked user's works are hidden |
| 0006 | Privacy and legal | ✅ fully (texts need a lawyer) | Terms/privacy acceptance with versions, account deletion, data export, legal pages, takedown records, retention clean-up |
| 0007 | Self sign-up and Apple | Logic ✅, real providers 🌐 | First sign-in creates a member (site/app) or creator (panel), sign-in matched by provider subject (`google_sub`/`apple_sub`), Apple ID token verifier, member session on the site (ADR) |

## 10. Open decisions (each becomes an ADR when taken)

1. How the site carries a member's session to the API (cookie on the site + member token forwarded
   next to the site key, or the site acting only as a proxy).
2. Traffic data under Law 5651 versus "no IPs stored" (needs legal advice).
3. Minimum age, and what we do for under-age users.
4. ~~Whether a member who opens the panel becomes a creator automatically, or must apply.~~
   Decided (spec 0008): creators apply on the site and an admin approves.
