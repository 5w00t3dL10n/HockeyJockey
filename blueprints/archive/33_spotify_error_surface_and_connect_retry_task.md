# Task Contract: 33_spotify_error_surface_and_connect_retry
**Init Reference:** [33_spotify_error_surface_and_connect_retry_init.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/33_spotify_error_surface_and_connect_retry_init.md)
**Assigned Sub-Agent:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

## Faser
1. Uppdatera `playTrack` i `src/services/spotifyPlayer.ts` (`250 ms` paus efter `transferPlayback`, fallback utan exkludering av `deadDeviceId` om ingen annan enhet hittas, samt tydlig `HTTP ${response.status}` i felmeddelandet).
2. Uppdatera `audioController.subscribe` i `src/App.tsx` så att `nextState.error` visas i `bannerMessage`.
3. Kör `npx tsc --noEmit && npm run build` (`exit code 0`).
