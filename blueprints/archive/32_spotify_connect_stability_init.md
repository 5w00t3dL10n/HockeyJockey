# Init Blueprint: 32_spotify_connect_stability
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/private/projects/HockeyJockey`)
**Diagnosreferens:** [32_diagnosis.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/32_diagnosis.md)
**Author:** Lead Architect (UEF-V2)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte & Strategiskt Mål
Stoppa kraschen till simulerat läge (`NO_ACTIVE_DEVICE_ERROR`) när en knapp/funktion aktiveras i Spotify Connect-läge, så att uppspelning, volym och paus fungerar stabilt utan att `applyTransportVolume()` eller `ensureReady()` förstör en aktiv Connect-enhet.

## 2. Tech Stack Audit & Triage-routing
- **Nivå 3 – Custom Code:** Kirurgisk justering av `spotifyPlayer.ts` och `audioController.ts`.
- **Implementation:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
- **Verifiering & Gate:** `Agent-Oracle` (`Claude Sonnet 5.5 (Medium)`)
- **Arkivering, Push & Live-omstart:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)

## 3. Kirurgiska Kontrakt (från `32_diagnosis.md`)
1. **`src/services/spotifyPlayer.ts`:**
   - **I `sendConnectVolume()`:** Vid `404` på `PUT /v1/me/player/volume`, anropa **INTE** `invalidateDevice()` okontrollerat och stör inte en pågående/kommande `playTrack()`. Återupptäck tyst (`discoverConnectDevice`) eller returnera utan att döda `this.ready`/`this.deviceId` före `playTrack()`.
   - **I `discoverConnectDevice()`:** Stöd `excludeDeviceIds?: string[]` och välj i första hand en riktig, icke-SDK-enhet (`d.name !== SPOTIFY_PLAYER_NAME`) som inte ligger i `excludeDeviceIds` (fall bara tillbaka till `SPOTIFY_PLAYER_NAME` om inga andra enheter finns och det inte är exkluderat).
   - **I `ensureReady()`:** Om `this.transportMode === 'connect'` (redan i Connect-läge), eller om `targetMode === 'connect'`, kör **enbart** `discoverConnectDevice(...)` — anropa ALDRIG `this.connect()` (som kör `disconnect()` + ny SDK-timeout + `NO_ACTIVE_DEVICE_ERROR`).
   - **I `playTrack()`:**
     - Försök `PUT /v1/me/player/play` (med eller utan `device_id` i queryn, plus `transferPlayback(..., true)` om `404`).
     - Vid `404`: spara `deadDeviceId = this.deviceId`, kör `discoverConnectDevice(..., [deadDeviceId])` direkt (utan destruktiv `connect()`/`disconnect()` och utan att trigga `onError` i förtid). Först om *alla* återhämtningsförsök inklusive tyst discovery misslyckas returneras `false` / kastas kontrollerat fel.
     - Vid `403` (t.ex. redan spelar/begränsning på endpoint): logga/hantera kontrollerat (prova ev. direkt `PUT /v1/me/player/play` utan `device_id` innan fel).
2. **`src/services/audioController.ts`:**
   - **I `playAt()`:** Kontrollera `ensureReady()` och kör `playTrack()` **FÖRE** `applyTransportVolume(safeVolume)` i `spotify`-läge (eller låt `playTrack()` starta uppspelningen först och applicera `applyTransportVolume(safeVolume)` efter lyckad `playTrack()`), så att ett volymanrop före start aldrig kan döda en vilande Connect-enhet innan `playTrack()` körts!

## 4. Kvantifierat Funktionsorakel
1. `npx tsc --noEmit && npm run build` passerar med `exit code 0`.
2. Stage 4-orakel verifierar:
   - `sendConnectVolume()` på `404` invaliderar INTE `this.ready` / `this.deviceId`.
   - `AudioController.playAt()` startar `playTrack()` även om föregående volym-anrop misslyckats med `404` (så `mode` förblir `'spotify'`).
   - `ensureReady()` i `connect`-läge anropar aldrig `disconnect()`/`connect()`-SDK-kedjan.
3. `invoke-v2-gate` returnerar `VERIFIED` och `exit code 0`.
