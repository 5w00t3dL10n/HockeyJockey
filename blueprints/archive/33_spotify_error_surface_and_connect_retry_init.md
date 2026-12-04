# Init Blueprint: 33_spotify_error_surface_and_connect_retry
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/private/projects/HockeyJockey`)
**Author:** Lead Architect (UEF-V2)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte
1. Visa det exakta Spotify-felmeddelandet (`audioState.error`) i appens banner (`App.tsx`) när `AudioController.playAt()` faller tillbaka till simulerat läge, så att användaren aldrig lämnas utan felorsak.
2. Förbättra `playTrack()` i `spotifyPlayer.ts` vid Spotify Connect (`404` efter `transferPlayback`): vänta `250 ms` efter `transferPlayback` så Spotify Connect hinner aktivera enheten, samt tillåt återupptäckt av samma `deviceId` om ingen annan enhet hittas.

## 2. Gränssnitts- & Kodkontrakt
1. **`src/services/spotifyPlayer.ts` (`playTrack`):**
   - Vänta `250 ms` efter lyckad `transferPlayback(...)` innan nytt `sendPlayRequest`.
   - Om `discoverConnectDevice(..., [deadDeviceId])` ger `null`, gör ett nytt försök med `discoverConnectDevice(effectiveClientId, this.targetOptions)` utan exkludering innan fallback.
   - Felmeddelande vid `!response.ok` ska alltid innehålla både HTTP-kod och Spotifys feltext: `` `Spotify uppspelning misslyckades (HTTP ${response.status}): ${detail}` ``.
2. **`src/App.tsx`:**
   - I `audioController.subscribe(...)`: när `nextState.error` ändras till en icke-tom sträng, anropa `setBannerMessage(nextState.error)`.

## 3. Orakel
- `npx tsc --noEmit && npm run build` (`exit code 0`).
- `invoke-v2-gate` returnerar `VERIFIED` och `exit code 0`.
