# PERUN task: External Intelligence API + demo scenarios

Context files: drhouse/external/{models,service,evidence_adapter,registry}.py, the providers, web/api.py (SITUATIONS: id -> (city, symptom, case, scenario, seed, x, y); `dataset(case, variant, seed)`; `investigate_situation`), web/server.py (stdlib http.server, routes by `url.path`).

## File 1: drhouse/external/demo.py  (explicit DEMO mode, never used silently)
Three synthetic scenarios on the hero dataset `make("hero_dsl","hidden",0.3,seed)` (seed from SITUATIONS['a7']), coordinates explicitly marked demo: Košice (48.7164, 21.2611), `location_precision="demo"`. All provider results have `mode=Mode.SYNTHETIC` and a warning "SYNTETICKÉ DEMO DÁTA".
- `fake_weather_get(kind, ds, eng)` returns an `http_get(url, ttl) -> (bytes, False)` callable producing an Open-Meteo-shaped JSON (`hourly.time` GMT ISO "YYYY-MM-DDTHH:00", `precipitation`, `rain`, `temperature_2m`, `wind_gusts_10m`) covering the requested `start_date..end_date` (parse them from the URL query):
  - "A" calm: precipitation 0, gusts 15, temp 10;
  - "B" heavy rain DURING the engine's complaint windows `eng.ctx.windows` (local naive -> convert Europe/Bratislava -> UTC): precipitation 3.0 mm/h inside windows, 0 outside; gusts 40;
  - "C" storm OUTSIDE complaint windows: precipitation 4.0 and gusts 85 between 02:00-05:00 UTC every 3rd day, 0 during windows.
- Synthetic CAP files written to a temp dir (CAP 1.2 namespace, one `sk` info): B = "Výstraha pred dažďom" (severity Severe, awareness_level "3; orange; Severe", polygon square ±0.2° around Košice, onset/expires covering the incident window); C = "Výstraha pred búrkami" (Moderate) also covering the location and incident window. A: none. Use `ShmuAlertsProvider.from_fixture_dir(tmp)`; the files must be in the same dir layout the provider expects for fixtures (read the provider's from_fixture_dir docstring).
- `run_demo(scenario) -> dict`: build ds/eng/ctx (ctx via `service.context_from_engine("demo-"+scenario, eng, lat=48.7164, lon=21.2611, precision="demo")`), providers = {"open_meteo": OpenMeteoProvider(http_get=fake), "astral": AstralSolarProvider(), "shmu_alerts": fixture provider}; `results = service.run_providers(ctx, providers)`; force every result's mode to SYNTHETIC; then `service.compare_engine(ds, case, lat, lon, results=list(results.values()), http_get=fake)`; return {"scenario", "title_sk", "story_sk" (1-2 sentences, honest), "mode": "SYNTHETIC", "results": {id: r.to_dict()}, "engine": compare}.
  Titles: A "Porucha po západe slnka", B "Meteorologická príčina?", C "Zavádzajúce počasie". Do NOT hardcode engine outcomes in the story; state what the scenario tests.

## File 2: web/external_api.py (handlers, JSON-safe via allow_nan=False compatible values)
- `sources_status()` -> {"sources": registry.SOURCES with per source `enabled` (SHMU via env DRHOUSE_SHMU_ENABLED) and `last_status` from service._STORE across incidents if any}, "attribution": list of attribution strings.
- `get_evidence(situation_id)` -> service.stored(...) or {"incident_id", "results": {}, "total_evidence": 0}.
- `refresh(situation_id, body: dict)`: body may contain {"mode": "live"|"demo", "scenario": "A"|"B"|"C", "latitude", "longitude", "incident_start" (ISO with timezone)}. mode "demo" -> return demo.run_demo(scenario) (scenario required, 400 otherwise). mode "live" (default): situation must exist in SITUATIONS (404 otherwise); ds = dataset(case, variant, seed) like investigate_situation does ('hidden' unless scenario=='obvious'); eng = Engine(ds, find_case(ds.case)), eng.run(); ctx = service.context_from_engine(situation_id, eng, city=city, lat=body lat, lon=body lon); if body incident_start given use it (must be tz-aware, else 400). Then `service.refresh(ctx)` and, if ctx has coordinates, `service.compare_engine(ds, case, lat, lon, results=...)`. Return {"incident_id", "mode": "LIVE", "context": {lat, lon, location_name, location_precision, incident_start ISO, repeated_count}, "results", "new_evidence", "total_evidence", "engine": compare or null}. LIVE never falls back to demo; provider failures are reported per provider.
- Values must be JSON-safe (no NaN/inf, datetimes as ISO strings).

## File 3: web/server.py - minimal routing additions only
- GET `/api/external-sources/status` -> sources_status()
- GET `/api/incidents/<id>/external-evidence` -> get_evidence(id)
- POST `/api/incidents/<id>/external-evidence/refresh` -> refresh(id, json body or {})
Add do_POST only if it does not exist; if a do_POST exists (ticketing may add one on another branch), add the route inside it. Errors -> 400/404 JSON {"error": {...}}.
Return the complete updated web/server.py (keep ALL existing routes and behaviour unchanged).
