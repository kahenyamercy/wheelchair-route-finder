# Phase 5 report — Barrier reporting, moderation and accounts

Date: 30 November 2026 · Status: **complete with local photo storage; Supabase Storage tested with a mocked server, live check pending the developer's project**

## Working functionality (verified)

### Accounts (frontend for the Phase 1 API)
- Sign in, create an account, stay signed in across visits, sign out (the refresh token is
  revoked on the server). Forms use React Hook Form + Zod with field-level errors announced
  to screen readers; server errors are mapped onto the right field.
- After sign-in the app returns only to in-app pages (no open redirect).
- Account page; moderators and admins also get a "Moderate" link.
- Privacy notice page (location, photos, report visibility, retention, audit log).

### Reporting a barrier (`/report`, signed-in users)
1. **Where:** tap the map or use GPS; mapped areas are outlined. Opening the page from a
   building's "Report a barrier here" pre-fills the spot.
2. **What:** nine categories as large radio cards with plain-language hints.
3. **Details:** description (10–2,000 characters), up to 3 photos (camera or gallery, with
   previews and remove buttons), temporary or permanent, date seen (not in the future).
4. **Check and send**, then a confirmation with the reference (BR-…) and what happens next.

Server-side checks:
- Location must be inside a mapped area (500 m margin); date within the last year.
- **Photos are judged by their content:** Pillow must decode them as JPEG/PNG/WebP; size
  limit `MAX_UPLOAD_MB` (5); decompression bombs refused; a PHP file renamed `.jpg` and a GIF
  renamed `.png` are rejected (both tested).
- **Photos are re-encoded**, which removes EXIF metadata including GPS position and camera
  details (tested), and they are scaled to at most 2048 px.
- **Idempotent submission:** re-sending the same device-generated `client_submission_id`
  returns the original report (HTTP 200) instead of creating a second one. The form keeps
  the same id when you press Send again after a failure (tested).
- **Possible duplicates:** a same-category report within 25 m in the last 30 days is
  flagged for the moderator, not blocked.
- If storing a photo fails, nothing is saved (database rolled back, stored photos deleted).

### My reports (`/my-reports`)
Status in words with an icon ("Waiting for review", "Approved — routes avoid it", "Not
approved", "Fixed / resolved", "Approved — expired"), moderator note, photos, history.

### Moderation (`/moderation`, moderators and admins; enforced on the server)
- Tabs with counts (To review / Active / Rejected / Resolved), search by reference or text,
  category filter; oldest pending first.
- Review panel: description, photos, map, duplicate warning, history. Moderators see the
  reporter's display name, never their email.
- **Approve** with an avoidance distance (1–50 m slider; the category default is preselected),
  temporary/permanent, optional expiry date for temporary barriers, and an optional **drawn
  line or area** instead of a circle. Shapes must be valid and within 300 m of the reported spot.
- **Reject** requires a reason, which the reporter sees. Rejected reports are kept for audit
  and never shown publicly.
- **Edit** an approved barrier's area or **Mark resolved**.
- Every action runs in one transaction with a status-history row and an **audit log entry**
  (before/after values). Invalid transitions return 409.

### Public
- `GET /api/barriers/` lists approved, active barriers only, never the reporter.
- **Photos are private files.** They're reached through 10-minute signed links, which work in
  `<img>` tags without exposing login tokens: from Supabase via a short-lived signed URL, or
  locally by streaming from `backend/private_media/`.

### Spec end-to-end scenarios now covered by automated tests
6 (user submits report), 7 (moderator approves), 8 (new barrier used by routing),
9 (moderator resolves), 10 (resolved barrier no longer avoided). All are run in one test
against real PostGIS with a mocked routing provider.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend | 188 (was 164) | ✅ pass |
| Frontend | 56 (was 47) | ✅ pass |
| Browser run: sign in → report with photo → My reports → moderator approves → public list | — | ✅ no errors |

## Bugs found and fixed during verification
- "Please sign in" built its return link from the browser address instead of the app router.
- Report cards in the moderation queue overflowed their column on desktop.
- Error classification relied on message wording; replaced with a dedicated error type (409 vs 400).

## Not done yet
- **Offline report queue** (save on the phone when there is no signal, send later): Phase 6, with the PWA.
- Live Supabase upload: needs the developer's project (see README).
