# Data collection update — filling in "Not recorded yet"

Date: 30 November 2026 · Status: **complete**

OpenStreetMap holds very little accessibility information for Nairobi and Juja, so most
details start as "Not recorded yet". This update adds honest ways to collect real
information, keeping clear who said what, and when.

## Working functionality (verified)

### "Been here? Help others" (building page, signed-in users)
- Plain questions about the whole building (step-free way in, separate accessible entrance,
  ramp, lift, corridors, toilet, seating, parking) or about one entrance (step-free, ramp).
- Answers are Yes / No / Partly / Don't know. "Don't know" is never sent, so it can never
  become a "No".
- Visit date (within two years), optional note, up to 3 photos (same content checks and
  EXIF/GPS removal as barrier reports).
- One open contribution per person per building or entrance, so the same answers can't be sent twice.
- **Nothing changes until a moderator accepts it.** Visitor photos stay private until then.

### Moderator review ("Visitor answers about buildings" in Moderation)
- Each answer is shown next to what is currently recorded ("Now: Not recorded yet → Visitor says: Yes").
- Moderators tick which answers to accept. Accepted answers become **"User report",
  unverified**, with an evidence record noting the visit date.
- **A visitor answer can never replace a detail checked on site.** Those checkboxes are
  disabled in the app, and the server refuses as well.
- Rejecting needs a reason, which the visitor sees under My reports → My answers about buildings.
- Every decision is in the audit log.

### On-site survey mode (`/survey`, moderators and admins; works on a phone)
- **Progress by area:** buildings, how many have a known step-free entrance, how many have
  any detail checked on site, % of details recorded, visitor answers waiting. Demo records
  are excluded. These are the before/after figures for evaluation objective 1.
- **What to survey next:** hospitals, government offices, universities, banks, shopping,
  transport, libraries and schools with the fewest checked details come first. Filter by area,
  type or name.
- **Survey checklist:** Yes / No / Partly / Not checked for each whole-building detail and
  each entrance; **add an entrance where you are standing** (GPS, must be within 300 m);
  measured doorway width in cm (90+ = Yes, 80–89 = Partly, under 80 = No); door details;
  notes; photos (public on the building page).
- Saved details become **"Checked on site"**, with the date, the surveyor as reviewer, an
  evidence record and a re-check date one year later. Anything left "Not checked" is untouched.
- OpenStreetMap refreshes never overwrite survey results (tested).

### Building page
- **Completeness:** "3 of 8 details recorded · 2 checked on site, 30 Nov 2026", with a
  progress bar that also has a text label.
- **Photos** from accepted contributions and surveys, with descriptive alt text.
- "Survey on site" button for moderators.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend | 201 (was 188) | ✅ pass |
| Frontend | 66 (was 56) | ✅ pass |
| Browser run: visitor answers (phone) → moderator accepts → moderator surveys with GPS entrance + photo (phone) → building page | — | ✅ no errors |

## Bugs found and fixed during verification
- The "step-free entrance known" figure under-counted buildings (a query excluded any
  building with *any* unknown detail). Fixed and covered by a test.
- On phones, the survey's "add entrance" button overflowed its card.

## Suggested fieldwork plan (for the evaluation)
1. Note the "Progress by area" figures before you start (screenshot or copy).
2. Survey 30–50 buildings from the top of the list (start with hospitals and government offices).
3. Ask a few wheelchair users to use "Help others" on places they know, and review their answers.
4. Record the figures again and compare.
