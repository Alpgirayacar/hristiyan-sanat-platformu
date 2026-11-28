# Spec 0003 — Roles and access foundation (mini)
<!-- Written in English at the project owner's request (they do not read Turkish). -->

- Status: Superseded — written on a branch from before specs 0003–0005 of `main`. Most of it was
  built there (`0003-giris-butonlari-ve-deneme-hesaplari.md`, `0004-uretici-yukleme-alani.md`);
  the remaining points (backend panel gate, audit scope) were done on branch
  `guvenlik-duzeltmeleri`. Kept as the reviewer's record.
- Mode: solo
- Plan: below
- Source: owner request 2026-11-28 — "security, authorization and authentication; build what works locally"
- Design: none (panel gets one small start page for creators, in the existing neutral style)

## Intent
The data model already knows `member` and `creator`, but sign-in, the panel and the user admin only
know the three staff roles. This spec makes every role usable and testable on a local machine,
keeps members out of the panel and keeps members' everyday activity out of the audit log. Real
Google/Apple sign-up stays out (spec 0007). Background: `docs/access-control.md`.

## Changed behavior
- [ ] CB-1 — `POST /auth/dev-login` accepts an optional `role` (`superadmin`, `admin`, `editor`,
  `creator`, `member`). It signs in as the demo account `dev-<role>@localhost`, created with that
  role on first use. Still refused unless `AUTH_DEV_LOGIN=true`.
- [ ] CB-2 — A session for the `panel` client can only be opened by a panel role (creator and up).
  A member gets 403 `panel_not_allowed` (Google sign-in and dev sign-in alike). A `mobile` session
  is open to every role.
- [ ] CB-3 — `GET /auth/me` answers every signed-in person (member and up) with their id, email and
  role.
- [ ] CB-4 — The user admin (API and panel form) can create users with, and change users to, every
  role, including `creator` and `member`.
- [ ] CB-5 — The audit log records writes of panel roles (creator and up) only; a member's writes
  are not recorded.
- [ ] CB-6 — The panel understands the creator role: the developer sign-in offers one button per
  panel role; a creator lands on a creator start page (no statistics, no staff menu items) and gets
  403 on every staff page.

## Preserved behavior
- [ ] PB-1 — `POST /auth/dev-login` without `role` still signs in as the superadmin `dev@localhost`.
- [ ] PB-2 — Google sign-in of a listed, active staff user works as before; an unknown or blocked
  address still gets 403 `user_not_allowed` (same answer for both).
- [ ] PB-3 — Staff writes are still audited with the same fields (time, email, role, method, path,
  result); still no body, no IP.
- [ ] PB-4 — No endpoint's minimum role is lowered except `GET /auth/me`; the permission-table
  completeness test stays green; drafts stay invisible to the site key and to members.
- [ ] PB-5 — The last-superadmin and not-yourself rules, and session revocation on role change or
  block, work as before for all roles.

## Out of scope
- Real Google/Apple configuration, self sign-up, `google_sub`/`apple_sub` matching, Apple verifier,
  member sign-in on the public site (spec 0007).
- Creator uploads, ownership policies, file ownership, moderation (spec 0004).
- Likes, comments, reports, blocking (0005); legal pages, deletion, export (0006).

## Definition of Done
- [ ] `scripts/check` green
- [ ] Independent review done; real findings fixed, noise rejected with written rationale
- [ ] Criterion ↔ evidence table complete for CB-* **and** PB-*
- [ ] `docs/access-control.md`, `docs/security.md` and `docs/domain.md` (new BR rules) updated
- [ ] Spec moved to `specs/done/` (immutable there)

## Plan
1. **Backend roles:** `Caller.uses_panel` (role in `PANEL_ROLES`); `service/auth.py` exposes
   `PANEL_ROLES` for the API layer (FD-2: api may not import models).
2. **Dev sign-in (CB-1, PB-1):** `DevSignIn` gets `role: Role | None`; `AuthService.sign_in_as_developer(client, role)`
   gets-or-creates `dev-<role>@localhost` (`dev@localhost` when no role). The stored row wins if a
   superadmin later changed it.
3. **Panel gate (CB-2):** `_open_session` refuses `client="panel"` for non-panel roles with
   `PermissionDeniedError("panel_not_allowed")`; used by Google and dev sign-in.
4. **`/auth/me` (CB-3):** permission row `EDITOR → MEMBER`.
5. **User admin (CB-4):** `Role` literal in `schemas/users.py` gets `creator` and `member`; the panel
   users form gets the two options (Turkish labels in the template).
6. **Audit (CB-5, PB-3):** `AuditMiddleware` records only when `caller.uses_panel`.
7. **Panel (CB-6):** `session_store.RANK` adds `creator`; `BackendClient.auth.dev_login(role)`; login
   page shows one dev button per panel role; `/` renders a creator start page for creators;
   dashboard and other staff pages are `require_role(editor)`; Turkish texts for `panel_not_allowed`.
8. **Tests:** integration tests for CB-1…CB-5 and PB-1…PB-5 (member/creator via `headers_for`), admin
   tests for CB-6 (creator start page, 403 on staff pages, dev buttons); no existing test weakened.
9. **Docs:** update `docs/access-control.md` markers 🔨 → ✅, add BR-16 (panel roles only) and BR-17
   (audit scope) to `docs/domain.md`, roles section of `docs/security.md`.
10. Run `scripts/check`, fix until green, then move the spec to `specs/done/`.
