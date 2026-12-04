# Diagnostic Report: 31_spotify_connection_resilience (Diagnosis V2)
Status: DIAGNOSED
Ansvarig Diagnostiker: Agent-Lab (Gemini 4 Neon (High))
Mottagande Dev-Agent: Agent-Logic (Gemini 4 Neon (Medium))
Blueprint Referens: N/A (Direkt diagnostik av Spotify-anslutning, token-livscykel och matchdrift)

---

## 1. Symtom & Felkontext

*   **Observerat Beteende:**
    1. Webappen kan tappa Spotify-anslutningen under match (t.ex. efter ~1 timmes drift, vid tillfälligt Wi-Fi-avbrott, efter paus/viloläge eller vid SDK-timeout) och faller då ner i `simulated`-läge.
    2. När användaren klickar på **"Återanslut Spotify"** i `TopBar` misslyckas återanslutningen tyst (knappen försvinner eller studsar tillbaka till "Simulerat Läge" utan återhämtning), eller fastnar i `NO_ACTIVE_DEVICE_ERROR`.
*   **Förväntat Beteende:**
    *   Proaktiv token-förnyelse i bakgrunden med retry vid nätverksfel så att access token aldrig löper ut under match.
    *   Deterministisk återhämtning vid 401/404/`not_ready`/`authentication_error` utan att låsa döda enhets-ID:n eller döda tokens.
    *   "Återanslut Spotify" ska alltid ge antingen fungerande anslutning, tydlig felåterkoppling eller sömlös OAuth-omdirigering om refresh token är förbrukad.

---

## 2. Root Cause Analysis (Konkreta buggar & rotorsaker)

### A. `src/services/spotifyAuth.ts` (Token-livscykel & PKCE Refresh)
1. **Död `refreshToken` rensas aldrig vid `400 invalid_grant` / `401` (`refreshSpotifyToken`, r. 397–399):**
   *   `if (!response.ok) return null;` returnerar enbart `null` utan att skilja på permanenta OAuth-fel (`400` med `error === 'invalid_grant'`, `401`) och transienta fel (`5xx`, `429`, nätverksfel).
   *   En förbrukad/återkallad `refreshToken` ligger kvar i `localStorage` (`SPOTIFY_AUTH_STORAGE_KEY`). `getStoredSpotifyAuth()` (r. 189) fortsätter returnera ett till synes giltigt objekt, medan varje anrop till `getValidSpotifyAccessToken()` (r. 433) returnerar `null`.
2. **Proaktiv refresh saknar retry och svälts ut vid frekventa API-anrop (`scheduleProactiveRefresh`, r. 168–187 & `getValidSpotifyAccessToken`, r. 443):**
   *   `scheduleProactiveRefresh` schemalägger en engångs-`setTimeout` 120 s före `expiresAt` (`refreshAheadMs = 120_000`) utan `onRefreshed`-callback (anropas med `undefined` på r. 364, 421, 443).
   *   Vid ett tillfälligt nätverksfel under den proaktiva förnyelsen returnerar `refreshSpotifyToken` `null` och **ingen ny timer schemaläggs**.
   *   Varje anrop till `getValidSpotifyAccessToken()` anropar `scheduleProactiveRefresh()` på nytt (r. 443) och rensar föregående timer (`clearProactiveRefreshTimer()`). Mellan `120 s` och `60 s` (`bufferMs = 60_000` i `isTokenExpiringSoon`, r. 216) före utgång blir `delayMs` klampad till `10_000 ms` (r. 179), vilket gör att täta anrop (t.ex. `setVolume` i Connect-läge) kan skjuta upp timern gång på gång.
3. **Race condition mellan `logoutSpotify()` och pågående `inFlightRefresh` (r. 368–431, 451–455):**
   *   `logoutSpotify()` rensar `localStorage` och `proactiveRefreshTimer`, men invaliderar inte en pågående `inFlightRefresh`. Om en refresh är mitt i nätverksanropet när användaren loggar ut skriver r. 420 (`writeJsonStorage`) tillbaka token efter utloggning.

### B. `src/services/spotifyPlayer.ts` (SDK-initiering, felhantering & återhämtning)
4. **För kort SDK-timeout (`SDK_READY_TIMEOUT_MS = 2500`, r. 14) + läckande SDK-instans (`triggerConnectFallback`, r. 465–516 & `armReadyTimeout`, r. 518–530):**
   *   2,5 sekunder är för kort för Widevine DRM-licensiering och Spotify Connect-registrering över arenans Wi-Fi.
   *   När timern löper ut anropas `triggerConnectFallback(false)` (`teardownOnStart = false`). Om ingen extern Connect-enhet finns anropas `finish(false)` och `this.callbacks.onError?.(NO_ACTIVE_DEVICE_ERROR)` (r. 509–511), **men `this.player` stängs inte ner** (r. 496 körs bara om `device` hittades). En sen `ready`-händelse kan därmed mutera tillståndet efter att `connect()` redan returnerat `false`.
5. **`getOAuthToken` hänger tyst när token saknas (r. 435–441):**
   *   ```ts
   if (freshToken) { cb(freshToken); }
   ```
   *   Om `getValidSpotifyAccessToken` returnerar `null` anropas aldrig `cb(...)`. Spotify SDK väntar då tills timeout/fel utlöses utan tydlig orsak.
6. **`authentication_error` klarar max 1 retry under hela sessionen (r. 448, 591–642):**
   *   `let authRetryAttempted = false;` ligger i `connect()`-closuret och **återställs aldrig** efter lyckad återanslutning (r. 610–612). Efter ~1 timmes match (första tokenförnyelsen) fungerar första retry, men vid nästa `authentication_error` senare i matchen är `authRetryAttempted` fortfarande `true` och spelaren ger upp permanent (`this.ready = false`).
7. **Stale `deviceId` / `this.ready === true` efter `404 Device not found` i `playTrack()` (r. 691–793):**
   *   Om `PUT /v1/me/player/play` ger `404` och både transfer (`PUT /v1/me/player`) och `discoverConnectDevice` misslyckas (eller `targetMode === 'sdk'`), kastar `playTrack()` ett fel (r. 791) **utan** att sätta `this.ready = false; this.deviceId = null;` och **utan** att försöka återansluta SDK:n (`connect()`).
   *   `audioController` faller tillbaka till `simulated`, men `spotifyPlayerService.isReady()` fortsätter returnera `true` med det döda `deviceId`, så nästa `playAt()` hoppar över `ensureReady()` (r. 638 i `audioController.ts`) och misslyckas med `404` igen.
8. **`ensureReady()` återansluter aldrig Web Playback SDK (r. 322–339):**
   *   `ensureReady()` returnerar direkt `false` om `targetMode === 'sdk'` (r. 326–328) och söker annars bara externa Connect-enheter via `discoverConnectDevice`, utan att försöka `connect()` på SDK:n.
9. **Ingen 401/404-hantering i `pause()` (r. 795–828) eller `sendConnectVolume()` (r. 830–851), samt ingen retry på transienta nätverksfel i `playTrack()` (r. 733).**
10. **Hängande `loadSdkScript()` om `<script id="spotify-web-playback-sdk">` redan finns i DOM (r. 201–207):**
    *   Saknar timeout och faller igenom utan `reject` om tidigare laddning fastnat innan `window.Spotify.Player` definierats.

### C. `src/services/audioController.ts` (Fallback & återställning)
11. **Ingen återställning av död adapter vid `playTrack`-fel (`playAt`, r. 677–695):**
    *   Vid fel från `this.adapter.playTrack(...)` startar `audioController` Web Audio-synthen och sätter `mode: 'simulated'`, men `deviceId` i `AudioStateSnapshot` rensas inte och adaptern har ingen signal om att enheten är ogiltig.

### D. `src/App.tsx` & `src/components/TopBar.tsx` (Reconnect-kedja & Keepalive)
12. **Tyst misslyckande vid klick på "Återanslut Spotify" (`connectSpotifySdk`, `App.tsx` r. 63–92):**
    *   När användaren klickar **"Återanslut Spotify"** (`TopBar.tsx` r. 130–140 -> `connectSpotifySdk()`):
        *   Om `getValidSpotifyAccessToken(clientId)` returnerar `null` (död/utgången refresh token) körs r. 67–71:
            ```ts
            setIsSpotifyAuthenticated(false);
            audioController.setSimulatedMode();
            return;
            ```
        *   **Ingen `setBannerMessage(...)` sätts!** Knappen "Återanslut Spotify" bara försvinner och ersätts av "Anslut Spotify", utan förklaring och utan att initiera OAuth-inloggning.
    *   Dessutom saknar `connectSpotifySdk` ett concurrency-lås (`isReconnectingRef`), så dubbelklick avbryter första anslutningen via `disconnect()` (`connectAttemptCounter += 1`).
13. **Ingen auth-synk eller keepalive under match (`App.tsx` r. 107–184):**
    *   `App.tsx` lyssnar inte på proaktiva refresh-resultat eller auth-förlust från `spotifyAuth.ts`. Om token dör i bakgrunden förblir `isSpotifyAuthenticated === true` i UI tills användaren försöker spela eller återansluta.
    *   `onError` (r. 138–141) sätter bara `bannerMessage`, men uppdaterar inte `isSpotifyAuthenticated` vid autentiseringsfel.
    *   Ingen `online`- eller `visibilitychange`-lyssnare finns i `App.tsx` för att proaktivt förnya token och återansluta spelaren efter Wi-Fi-bortfall eller datorns viloläge i periodpaus.
14. **Client ID-inkonsistens (`App.tsx` r. 272 vs `spotifyAuth.ts` r. 83):**
    *   `handleConnectSpotify` blockerar inloggning om `settings.spotifyClientId.trim()` är tom, trots att `spotifyAuth.ts` och `spotifyPlayer.ts` använder `DEFAULT_SPOTIFY_CLIENT_ID` som fallback.

---

## 3. Blast Radius (Regressionsrisk & Sidoeffekter)

*   **Beroende Moduler:**
    *   `src/services/spotifyMetadata.ts` (anropar `getValidSpotifyAccessToken`)
    *   `src/components/SetupView.tsx` (anropar `listAvailableDevices` och `onReconnectSpotify`)
    *   `src/services/audioController.ts` (konsumerar `AudioTransportAdapter` mot `spotifyPlayerService`)
*   **Risk för Sekundära Regressioner:**
    *   Om `refreshSpotifyToken` rensar `localStorage` vid `5xx` eller `TypeError` (nätverksbortfall) loggas användaren ut i onödan under tillfälliga Wi-Fi-glapp. Rensning får **endast** ske vid bekräftat OAuth-avvisande (`400` med `invalid_grant` / `401` `invalid_client`).
    *   Lokal ljuduppspelning (`sourceType === 'local'`) och Web Audio fallback får inte störas av asynkrona Spotify-callbacks under pågående lokal uppspelning.
*   **Spärrade Åtgärder (Vad Agent-Logic INTE får göra):**
    *   Får **INTE** ta bort `DEFAULT_SPOTIFY_CLIENT_ID`-fallback eller bryta befintliga `AudioTransportAdapter`-metodsignaturer (lägg endast till valfria metoder/callbacks).
    *   Får **INTE** kasta ohåndterade exceptions in i React-rendering eller bryta lokal ljuduppspelning.

---

## 4. Surgical Prescription (Kirurgiskt Åtgärdsrecept)

### Steg 1: `src/services/spotifyAuth.ts` — Mutex, selektiv rensning, retry & event-prenumeration
1. **Single-flight mutex & logout-generation:**
   *   Behåll `inFlightRefresh`, men lägg till en `authGeneration` (räknare som inkrementeras i `logoutSpotify()` och `handleSpotifyCallback()`). Om `authGeneration` ändrats när `fetch` avslutas får `refreshSpotifyToken` **inte** skriva tillbaka till `localStorage` eller schemalägga timer.
2. **Selektiv token-rensning vid `400 invalid_grant` / `401`:**
   *   Parsa fel-JSON från `SPOTIFY_TOKEN_URL` även när `!response.ok`.
   *   Om `response.status === 400` och `data.error === 'invalid_grant'` (eller `response.status === 401`): anropa `logoutSpotify()` och notifiera auth-lyssnare med `null` (permanent auth-förlust).
   *   Vid `5xx`, `429` eller nätverksfel (`catch`): behåll `SPOTIFY_AUTH_STORAGE_KEY` och schemalägg retry med backoff (t.ex. `15_000 ms`, `30_000 ms`, `60_000 ms`) så länge token inte löpt ut helt.
3. **Auth-lyssnare & robust proaktiv timer:**
   *   Inför `subscribeSpotifyAuth(listener: (auth: StoredSpotifyAuth | null) => void): () => void` så att `App.tsx` och `spotifyPlayer.ts` hålls synkade i realtid.
   *   I `scheduleProactiveRefresh`: undvik att reseta timern om en timer redan är schemalagd för samma `expiresAt` (löser svältning vid täta `getValidSpotifyAccessToken`-anrop).
   *   Lägg till `ensureFreshSpotifyTokenOnResume(clientIdOverride?)` som kan triggas vid `visibilitychange` (`visible`) / `online` och förnyar om `isTokenExpiringSoon(auth, 180_000)`.

### Steg 2: `src/services/spotifyPlayer.ts` — Timeout, SDK-livscykel & 401/404-auto-återhämtning
1. **Öka `SDK_READY_TIMEOUT_MS` från `2500` till `8000` ms** och lägg till timeout (t.ex. `8000 ms`) på `loadSdkScript()`.
2. **Städa alltid SDK-instans vid fallback/timeout:**
   *   I `triggerConnectFallback`: om `connect()` faller tillbaka eller misslyckas, anropa alltid `this.teardownSdkPlayer()` så att ingen gammal `Spotify.Player` lever kvar och sänder sena `ready`-events.
3. **Säker `getOAuthToken`:**
   *   Om `getValidSpotifyAccessToken` returnerar `null`, försök `refreshSpotifyToken(this.clientId)` en gång; om fortfarande `null`, markera `this.lastError` och `this.callbacks.onError?.(...)` istället för att hänga tyst.
4. **Återställ `authRetryAttempted` & hantera `not_ready` rent:**
   *   Flytta/återställ `authRetryAttempted = false` när `ready` inträffar så att SDK:n kan hantera flera token-rotationer under en lång match.
   *   Lägg till `invalidateDevice()` (sätter `this.ready = false; this.deviceId = null; this.deviceName = null;`).
5. **Auto-återhämtning i `playTrack()` och `ensureReady()`:**
   *   I `playTrack()`:
       *   Lägg till 1 retry vid transient nätverksfel (`catch` på `fetch`) efter `300 ms`.
       *   Om `404` kvarstår efter transfer + `discoverConnectDevice`: anropa `invalidateDevice()` och försök en snabb `this.connect(effectiveClientId, ...)` (om `targetMode !== 'connect'`) innan fel kastas — då får nästa `playAt()` en färsk enhet istället för att fastna på ett dött `deviceId`.
   *   I `ensureReady()`: om `!this.isReady()` och `targetMode !== 'connect'`, försök `this.connect(effectiveClientId, ...)` innan `false` returneras.
   *   Lägg till `401`-retry i `pause()` och `sendConnectVolume()` för Connect-läge.

### Steg 3: `src/services/audioController.ts` — Ren fallback-status
1. När `this.adapter.playTrack(...)` kastar fel (r. 677–695): om `!this.adapter.isReady()`, uppdatera även `deviceId: null` i `updateState` så att `TopBar` och `AudioStateSnapshot` korrekt speglar frånkopplad enhet.

### Steg 4: `src/App.tsx` — Komplett Reconnect-kedja & Keepalive under match
1. **Prenumerera på `subscribeSpotifyAuth`:**
   *   Uppdatera `isSpotifyAuthenticated` automatiskt när proaktiv refresh lyckas eller när `invalid_grant` rensar sessionen. Om sessionen tappas under drift, sätt tydlig `bannerMessage` ("Spotify-sessionen har löpt ut. Klicka på Anslut Spotify för att logga in igen.").
2. **Robust `connectSpotifySdk` (med concurrency-skydd & OAuth-fallback):**
   *   Lägg till en `reconnectInFlightRef` så dubbelklick på "Återanslut Spotify" inte avbryter pågående anslutning.
   *   Om `getValidSpotifyAccessToken(clientId)` returnerar `null` vid explicit klick på **"Återanslut Spotify"**:
       *   Uppdatera `isSpotifyAuthenticated(false)`, sätt `audioController.setSimulatedMode('Spotify-session utgången – logga in igen')` och starta `startSpotifyLogin(effectiveClientId, redirectUri)` direkt (eller visa tydlig banner med uppmaning att klicka "Anslut Spotify" om popup/redirect blockeras).
3. **Match-Keepalive (`online` & `visibilitychange` + periodisk hälsokontroll):**
   *   Registrera `window.addEventListener('online', ...)` och `document.addEventListener('visibilitychange', ...)` i `App.tsx`:
       *   Anropa `ensureFreshSpotifyTokenOnResume(clientId)`.
       *   Om användaren är autentiserad men `audioController.getState().mode === 'simulated'` (och `spotifyPlayerService` inte är `ready`), trigga `connectSpotifySdk()` automatiskt så att anslutningen självläker efter periodpaus/viloläge eller Wi-Fi-tapp.
4. **Konsekvent Client ID i `handleConnectSpotify`:**
   *   Använd `settings.spotifyClientId.trim() || DEFAULT_SPOTIFY_CLIENT_ID` som fallback på samma sätt som `spotifyAuth.ts`.

---

## 5. Verifiering (för `Agent-Logic`)

1. Kör befintlig testsvit / build i projektet (`npm test` / `npm run build` eller projektets Gate Runner) efter ändringarna.
2. Verifiera manuellt/med enhetstester att:
   *   Samtidiga anrop till `refreshSpotifyToken` delar samma in-flight Promise och `400 invalid_grant` rensar lagrad auth.
   *   `logoutSpotify()` mitt under pågående refresh inte återställer token i `localStorage`.
   *   `playTrack()` vid `401` förnyar token och vid `404` invaliderar död enhet och återansluter.
   *   Klick på "Återanslut Spotify" vid utgången session inte misslyckas tyst.
