# Task Contract: 29_spotify_device_selector
**Init Reference:** [29_spotify_device_selector_init.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/29_spotify_device_selector_init.md)
**Assigned Sub-Agent:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

## Pre-Flight Guardrail
- Läs relevanta rader i `src/types/models.ts`, `src/data/defaults.ts`, `src/utils/domain.ts`, `src/services/spotifyPlayer.ts`, `src/App.tsx` och `src/components/SetupView.tsx` innan redigering.
- Rör ALDRIG `tests/` eller `_init.md`.
- `src/utils/domain.ts` ska förbli 100 % ren TS (noll DOM/`window`/`fetch`).

## Faser
1. Lägg till `SpotifyDeviceTargetMode`, `SpotifyConnectDevice` och 3 `AppSettings`-fält (`spotifyTargetMode`, `spotifyPreferredDeviceId`, `spotifyPreferredDeviceName`) i `src/types/models.ts` och `src/data/defaults.ts`.
2. Lägg till `isValidSpotifyTargetMode` och bakåtkompatibel sanering i `src/utils/domain.ts`.
3. Implementera `listAvailableDevices` samt `targetMode`/`preferredDeviceId`/`preferredDeviceName`-stöd i `src/services/spotifyPlayer.ts`.
4. Koppla in i `src/App.tsx` och lägg till enhetsväljaren under Spotify-fliken i `src/components/SetupView.tsx`.
5. Kör `npx tsc --noEmit && npm run build` (`exit code 0`).
