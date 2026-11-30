# Navigation update — voice guidance and obstacles along routes

Date: 30 November 2026 · Status: **complete; to be tried outdoors on a phone**

Added between Phases 4 and 5 at the developer's request, so that the app helps people
*while* travelling, not only before.

## Working functionality (verified)

### Obstacles along every route
- Each route lists known obstacles in the order they appear, with their distance from the start:
  - **Reported barriers** (approved and active) on or within 15 m of the route, plus any
    the route could not avoid;
  - **Raised kerbs and steps mapped in OpenStreetMap** within 8 m of the route. A kerb
    within 5 m, or steps within 3 m, count as "on the route".
- Every obstacle is labelled with its source ("Reported by a user · BR-…" or "From
  OpenStreetMap"). When the list is empty, the app says that doesn't mean the route is
  clear, only that nothing has been reported or mapped yet.
- Obstacles are drawn on the route map: ✕ = avoided, ! = reported barrier near/on the
  route, ⚠ = mapped kerb or steps.
- **Honesty fix:** a barrier that was sent as an avoid area but still lies beside the
  final route is no longer counted as "avoided". It is reported as not avoided, with a warning.

### "Start navigation with voice"
- Follows the user's GPS position along the route loaded from the server.
- **Speaks** each turn about 60 m before it ("In 40 metres, turn left onto the footway")
  and again at the turn ("Now, …"). It uses the phone's built-in voice, preferring Kenyan
  English where the phone has it. Nothing is sent to any server.
- **Speaks obstacle warnings** about 50 m ahead ("Caution. Reported open drainage, in 30
  metres.") and shows them on screen.
- **Off-route detection:** two position fixes in a row more than 30 m from the route (or
  further when GPS is inaccurate) trigger a spoken and visual warning, with a **Plan again
  from here** button that re-routes from the current position and resumes guidance.
- **Arrival:** within 20 m of the end it says "You have arrived. Check the entrance before
  you go in."
- Big turn card with an arrow matching the manoeuvre (left, right, slight, sharp,
  roundabout, U-turn, arrive), the distance to the turn, and the distance and time left.
- Controls: Voice on/off, Repeat, End. Everything spoken is also shown on screen and
  announced to screen readers.
- Keeps the screen awake where the browser allows it.
- Location is used only on the phone. If location is refused or unavailable, it says so
  and the directions list remains.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend | 164 (was 161) | ✅ pass |
| Frontend | 47 (was 36) | ✅ pass |
| Browser run on a phone-sized screen with simulated movement | — | ✅ correct announcements, no errors |

New tests simulate a user moving along a route: the turn and obstacle announcements happen
once each, nothing is spoken while muted, Repeat works, the app notices leaving the route
and re-plans from the new position, and arrival is detected. There are also unit tests for
route-progress maths, spoken distances ("In 40 metres", "In 1.4 kilometres") and turn icons.

## Limits to be aware of
- Phone GPS in the CBD's tall-building streets can be off by 10–30 m. The off-route check
  allows for this, but guidance can lag.
- Voice availability and accent depend on the phone. Swahili guidance would need
  translated instruction text (ORS supports some languages) and a Swahili voice on the phone.
- Guidance needs the route to be loaded online first. It does not claim to work as live
  navigation from cached data.
- Test outdoors with someone walking alongside before relying on it.
