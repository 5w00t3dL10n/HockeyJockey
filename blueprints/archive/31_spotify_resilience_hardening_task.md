# Task Contract: 31_spotify_resilience_hardening
**Init Reference:** [31_spotify_resilience_hardening_init.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/31_spotify_resilience_hardening_init.md)
**Assigned Sub-Agent:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

## Pre-Flight Guardrail
- Läs relevanta rader i `src/services/spotifyAuth.ts`, `src/services/spotifyPlayer.ts`, `src/services/audioController.ts` och `src/App.tsx` innan redigering.
- Rör ALDRIG `tests/` eller `_init.md`.

## Faser
1. Härda `src/services/spotifyAuth.ts` (`authGeneration`, rensning av död token på `400 invalid_grant`/`401`, retry med backoff på `5xx`/nätverksfel, `subscribeSpotifyAuth`, `ensureFreshSpotifyTokenOnResume`, timer-skydd i `scheduleProactiveRefresh`).
2. Härda `src/services/spotifyPlayer.ts` (`SDK_READY_TIMEOUT_MS = 8000`, `loadSdkScript` timeout, `teardownSdkPlayer`, återställ `authRetryAttempted` vid `ready`, `404`/`401`/nätverks-retry i `playTrack`, `pause`, `sendConnectVolume`, och `ensureReady` SDK-reconnect).
3. Rensa `deviceId: null` vid adapterfel i `src/services/audioController.ts`.
4. Härda `src/App.tsx` (`reconnectInFlightRef`, `subscribeSpotifyAuth`, OAuth-omdirigering/banner vid saknad token på "Återanslut Spotify", `online`/`visibilitychange` resume-recovery, `DEFAULT_SPOTIFY_CLIENT_ID`-fallback i `handleConnectSpotify`).
5. Kör `npx tsc --noEmit && npm run build` (`exit code 0`).
