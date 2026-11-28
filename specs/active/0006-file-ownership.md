# Spec 0006 — File ownership for creators' works (mini)
<!-- Written in English at the project owner's request (they do not read Turkish). -->

- Status: In progress
- Mode: solo
- Plan: below
- Source: owner request 2026-11-28 — access-control review, "file ownership" gap
- Design: none (no UI change)

## Intent
Since spec 0004 creators upload files (`POST /files`) and link them to their works by file id.
The backend checks only that the file exists and has the right type, not who uploaded it. A file's
id is visible in every work's details, so a creator can put another creator's cover image or MP3
into their own work; a trusted creator's work is then published without review. From now on a
stored file remembers the user who uploaded it, and a creator can link only their own uploads.

## Changed behavior
- [ ] CB-1 — Every new upload records the uploading user (`stored_files.uploaded_by_user_id`).
  Existing rows are filled from the uploader's address (`uploaded_by`) by the migration.
- [ ] CB-2 — Creating or editing a work through `/me/works` with a `cover_file_id` or
  `audio_file_id` that the caller did not upload answers 404 `file_not_found`, the same as a file
  that does not exist (no probing which ids exist). Nothing is saved.
- [ ] CB-3 — Sending the file the work already uses (unchanged form) is still accepted, whoever
  uploaded it (a staff member may have set it).

## Preserved behavior
- [ ] PB-1 — A creator links their own uploads exactly as before (create, edit, swap, clear).
- [ ] PB-2 — Staff (`/articles`, editors and up) may still link any file.
- [ ] PB-3 — Replacing or clearing a file still releases it only when nothing else links to it.

## Out of scope
- Who may read or delete a file record (`GET`/`DELETE /files/{id}` stay editor and up).
- Gallery images and attached documents (creators cannot set them through `/me/works`).

## Definition of Done
- [ ] `scripts/check` green (integration tests run on a machine with Docker)
- [ ] Criterion ↔ evidence table complete for CB-* and PB-*
- [ ] `docs/domain.md` BR-8 extended

## Plan
1. Model: `StoredFile.uploaded_by_user_id` (FK `users.id`, `ON DELETE SET NULL`, nullable).
2. Migration `0004`: add the column and the FK; backfill from `uploaded_by` = `users.email`.
3. `FileService.upload(..., uploaded_by_user_id)`; `POST /files` passes `caller.user_id`.
4. `WorkService._check_files(caller, changes, work)`: for each file field sent, the file must be
   the caller's upload or the work's current file; otherwise `NotFoundError("file")`.
5. Integration tests: another creator's cover/audio refused on create and edit (and nothing saved);
   own files work; unchanged current file accepted; staff unaffected; migration in `alembic check`.
6. `docs/domain.md` BR-8; `scripts/check`.
