# Task Contract: 32_spotify_connect_stability
**Init Reference:** [32_spotify_connect_stability_init.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/32_spotify_connect_stability_init.md)
**Assigned Sub-Agent:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

## Pre-Flight Guardrail
- Läs `32_diagnosis.md` samt relevanta rader i `src/services/spotifyPlayer.ts` och `src/services/audioController.ts`.
- Rör ALDRIG `tests/` eller `_init.md`.

## Faser
1. Uppdatera `src/services/spotifyPlayer.ts` enligt `32_spotify_connect_stability_init.md` (`sendConnectVolume` utan destruktiv `invalidateDevice`, `discoverConnectDevice` med `excludeDeviceIds` + filtrering bort död `SPOTIFY_PLAYER_NAME`, `ensureReady` utan destruktiv `connect()` när redan i `connect`-läge, och säker `404`/`403`-återhämtning i `playTrack`).
2. Uppdatera `playAt()` i `src/services/audioController.ts` så att `ensureReady()` + `playTrack()` körs innan `applyTransportVolume(safeVolume)` (eller så volymanrop före play inte kan slå ut anslutningen).
3. Kör `npx tsc --noEmit && npm run build` (`exit code 0`).
