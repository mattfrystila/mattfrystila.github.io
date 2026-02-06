# BrewRoute project constraints

These instructions apply to the entire repository.

## Product scope
- Build a production-quality Next.js (App Router) web app called **BrewRoute**.
- Map-first UI with a bottom sliding list, CSV import/export, and share links.
- Use free/free-tier providers only: **MapTiler** (map tiles) + **Geoapify** (geocoding/routing/places).
- Use **Gemini** for grounded summaries from provided snippets only.
- **Do not scrape** Google Maps, TripAdvisor, or any review site.

## Keys & environment variables
- Never expose `GEOAPIFY_KEY` to the client (server-side only).
- `NEXT_PUBLIC_MAPTILER_KEY` is allowed client-side.
- Required env vars:
  - `NEXT_PUBLIC_MAPTILER_KEY`
  - `GEOAPIFY_KEY`
  - `GEMINI_API_KEY`
  - `SUPABASE_URL`
  - `SUPABASE_ANON_KEY`
  - `SUPABASE_SERVICE_ROLE_KEY`
  - `APP_BASE_URL`
- Optional env vars:
  - `CACHE_ROUTE_TTL_SECONDS=1200`
  - `CACHE_CAFES_TTL_SECONDS=1200`
  - `CACHE_PLACE_TTL_SECONDS=21600`
  - `RL_ANON_REFRESHES_PER_HOUR=20`
  - `RL_USER_REFRESHES_PER_HOUR=60`
  - `RL_WINDOW_SECONDS=3600`
  - `BUDGET_AUTO_WAYPOINTS_MAX=6`
  - `BUDGET_CONFIRM_DISTANCE_KM=35`

## Map attribution
Always include: **© MapTiler © OpenStreetMap contributors**.

## API contracts & routes
Implement the following routes in `/app/api` and use the exact JSON shapes from the spec (shared TS types file required):
- `GET  /api/health`
- `GET  /api/geocode?text=...&biasLat=...&biasLng=...`
- `POST /api/route`
- `POST /api/cafesAlongRoute`
- `POST /api/summarize`
- `POST /api/lists`
- `GET  /api/lists`
- `POST /api/lists/[id]/items`
- `GET  /api/lists/[id]/export.csv`
- `POST /api/lists/import`
- `POST /api/lists/[id]/share`
- `GET  /api/share/[token]`

## Geoapify endpoints (server-side only)
- Autocomplete:
  `https://api.geoapify.com/v1/geocode/autocomplete?text=...&format=json&apiKey=${GEOAPIFY_KEY}`
- Routing:
  `https://api.geoapify.com/v1/routing?waypoints=lat,lng|lat,lng&mode=drive&apiKey=${GEOAPIFY_KEY}`
- Places:
  `https://api.geoapify.com/v2/places?categories=catering.cafe&filter=circle:lng,lat,1000&limit=50&apiKey=${GEOAPIFY_KEY}`

## Caching + rate limits
- Implement Postgres-backed read-through caches: `route_cache`, `cafes_cache`, `place_cache` with `expires_at`.
- `route_hash` = `sha256(mode + avoid + points rounded 5 decimals + filters + budget mode + provider)`.
- Cache TTL defaults: 20m route/cafes, 6h place snapshot.
- Rate limits stored in `rate_limits` table (identity `user:{id}` or `ip:{addr}`, 1h window).

## Supabase schema & RLS
Create tables: `saved_lists`, `saved_places`, `share_links`, `route_cache`, `cafes_cache`, `place_cache`, `rate_limits` as in the provided SQL.
Enable RLS:
- `saved_lists` + `saved_places`: users only for own rows.
- `share_links`, caches, `rate_limits`: server role only.

## CSV safety
- Export columns:
  `list_name,source,source_id,name,address,lat,lng,rating,review_count,url,notes,created_at`
- Prevent formula injection: prefix a cell with `'` if it starts with `=`, `+`, `-`, `@`.

## UI + behavior
- MapLibre map using MapTiler style URL:
  `https://api.maptiler.com/maps/streets-v2/style.json?key=${NEXT_PUBLIC_MAPTILER_KEY}`
- Route builder inputs (A, B, unlimited waypoints) with autocomplete and pick-on-map.
- Waypoint reorder by drag.
- Bottom sheet list (collapsed/half/full), markers in sync, marker clustering.
- Filters: min rating, max detour minutes, open now, price level.
- Smart Budget Mode:
  - While editing: route polyline updates only (debounce + abort in-flight).
  - Cafes refresh only on commit (autocomplete select, waypoint drop, Done, or idle 900ms valid).
  - If waypoints <= 6 and distance <= 35km: auto refresh. Else show “Update cafes” button.

## Compliance
- GEOAPIFY_KEY must never appear in client bundles.
- No scraping of review websites.
- Gemini summaries must be grounded only in provided snippets.
