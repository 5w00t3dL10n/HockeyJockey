# Init Blueprint: 31_spotify_resilience_hardening
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/private/projects/HockeyJockey`)
**Diagnosreferens:** [31_diagnosis.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/31_diagnosis.md)
**Author:** Lead Architect (UEF-V2)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte & Strategiskt Mål
Åtgärda rotorsakerna till att Spotify-anslutningen tappas och inte går att återansluta, samt härda OAuth PKCE-förnyelsen, SDK/Connect-återhämtningen och keepalive-logiken så att uppspelningen håller stabilt under hela matchen (inklusive periodpauser och tillfälliga nätverksdippar).

## 2. Tech Stack Audit & Triage-routing
- **Nivå 3 – Custom Code:** Kräver asynkron TypeScript-statehantering för OAuth2-tokenlivscykel, Spotify Web Playback SDK, Connect-REST-anrop och React-livscykelhändelser.
- **Implementation:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
- **Verifiering & Gate:** `Agent-Oracle` (`Claude Sonnet 5.5 (Medium)`)
- **Arkivering, Push & Live-omstart:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)

## 3. Kirurgiska Kontrakt (från `31_diagnosis.md`)
1. **`src/services/spotifyAuth.ts`:**
   - Inför `authGeneration`-räknare så att `logoutSpotify()` ogiltigförklarar pågående `inFlightRefresh` och förhindrar logout-race.
   - I `refreshSpotifyToken()`: vid `HTTP 400` (`invalid_grant`) eller `HTTP 401`, rensa död token (`clearSpotifyTokenStorage()`), emit auth-event och returnera `null`. Vid `5xx` eller nätverksfel: behåll lagrad token och gör retry med kort backoff (`~1 s`, max `2` extra försök) innan `null` returneras.
   - I `scheduleProactiveRefresh()`: undvik timer-svältning (om en timer redan är schemalagd för samma `expiresAt` inom 10 s, starta inte om den). Lägg till publik `subscribeSpotifyAuth(listener)` samt `ensureFreshSpotifyTokenOnResume(clientId?)` för att väcka förnyelse efter viloläge/offline.
2. **`src/services/spotifyPlayer.ts`:**
   - Höj `SDK_READY_TIMEOUT_MS` från `2500` till `8000` ms. Lägg till `10 000` ms timeout i `loadSdkScript()`.
   - Lägg till `teardownSdkPlayer()` som alltid kopplar ner `this.player` innan `triggerConnectFallback()` körs (så ingen halvdöd SDK-instans läcker).
   - Återställ `authRetryAttempted = false` när `ready` inträffar (så token-retry fungerar flera gånger under en lång match).
   - I `getOAuthToken`: om `getValidSpotifyAccessToken()` ger `null`, prova `refreshSpotifyToken()` en gång och logga/signalera fel vid fortsatt `null`.
   - I `playTrack()`: lägg till 1 retry vid transient nätverksfel (`TypeError`/fetch-fel) och vid kvarstående `404` anropa `invalidateDevice()` + försök `ensureReady()` (inkl. `connect()`-fallback för SDK-läge) innan misslyckande.
   - I `pause()` och `sendConnectVolume()`: hantera `401` med 1 token-refresh-retry och `404` genom att invalidera död enhet så `ensureReady()` kan återhämta sig vid nästa anrop.
   - I `ensureReady()`: om `targetMode !== 'connect'` och SDK inte är redo, försök `connect()` innan Connect-fallback.
3. **`src/services/audioController.ts`:**
   - I `playAt()`: när `!this.adapter.isReady()` efter `ensureReady()`, nollställ `deviceId: null` i state så ingen död `deviceId` ligger kvar.
4. **`src/App.tsx`:**
   - Skydda `connectSpotifySdk()` med `reconnectInFlightRef` mot dubbelklick/konkurrerande anrop.
   - Prenumerera på `subscribeSpotifyAuth`: om token rensats/blivit ogiltig (`invalid_grant`), uppdatera `isSpotifyAuthenticated(false)` och visa tydlig banner med knapp/uppmaning att logga in igen.
   - Vid klick på **"Återanslut Spotify"** (`handleReconnectSpotify`): om giltig token/refresh-token saknas (`!hasToken`), trigga direkt `startSpotifyAuth(effectiveClientId)` (med fallback till `DEFAULT_SPOTIFY_CLIENT_ID`) istället för att tyst gå till simulerat läge. Om token finns men anslutningen tappats, kör full `connectSpotifySdk()` och visa tydligt statusbesked i banner om anslutningen fortfarande inte hittade en aktiv enhet.
   - Lägg till `online`- och `visibilitychange`-lyssnare (när `document.visibilityState === 'visible'`) som kör `ensureFreshSpotifyTokenOnResume()` och vid behov automatisk återanslutning under match.
   - I `handleConnectSpotify`: använd `settings.spotifyClientId.trim() || DEFAULT_SPOTIFY_CLIENT_ID` så standard-ID alltid fungerar.

## 4. Kvantifierat Funktionsorakel
1. `npx tsc --noEmit && npm run build` passerar med `exit code 0`.
2. Stage 4-orakel verifierar:
   - `400 invalid_grant` vid `refreshSpotifyToken()` rensar lagrad token och inte lämnar trasig session i `localStorage`.
   - `logoutSpotify()` under pågående `refreshSpotifyToken()` skriver aldrig tillbaka en gammal token.
   - `SpotifyPlayerService.playTrack()` återhämtar sig efter `404` (`invalidateDevice` + re-discovery/reconnect) och `401` i `pause()`.
3. `invoke-v2-gate` returnerar `VERIFIED` och `exit code 0`.
