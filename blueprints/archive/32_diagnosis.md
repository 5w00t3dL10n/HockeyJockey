# Diagnostic Report: 32_spotify_connect_crash_on_action (Diagnosis V2)
Status: DIAGNOSED
Ansvarig Diagnostiker: Agent-Lab (Gemini 4 Neon (High))
Mottagande Dev-Agent: Agent-Logic (Gemini 4 Neon (Medium))
Blueprint Referens: N/A (Direkt diagnostik av Spotify Connect-återanslutning och krasch vid funktionsaktivering)

---

## 1. Symtom & Felkontext

* **Användarens exakta symptom:**
  > *"Om jag spelar en låt i Spotify-appen så kan jag efter det återansluta i HockeyJockey Webappen, men så snart jag aktiverar en funktion så kraschar anslutningen och går in i simulerat läge. Felmeddelandet i appen: Ingen aktiv Spotify-spelare hittades. Öppna Spotify-appen på datorn eller mobilen (eller aktivera Widevine DRM i webbläsaren) och klicka på Återanslut Spotify."*
* **Observerat Beteende:**
  1. Återanslutning misslyckas med `NO_ACTIVE_DEVICE_ERROR` så länge Spotify-appen på dator/mobil är passiv, men lyckas (`Spotify Ansluten (...)`) när en låt spelas i Spotify-appen.
  2. Så snart användaren klickar på en soundboard-knapp / aktiverar uppspelning kraschar anslutningen till `simulated`-läge (`Simulerat Läge`) och bannern visar `NO_ACTIVE_DEVICE_ERROR`.
* **Förväntat Beteende:**
  * När en Spotify Connect-enhet är ansluten ska uppspelning av soundboard-knappar ske stabilt på den aktiva enheten utan att `ensureReady()` förstör sessionen via SDK-`disconnect()`, utan att `applyTransportVolume` invaliderar enheten före `playTrack()`, och utan att döda `Hockey DJ Booth`-instanser väljs av `discoverConnectDevice()`.

---

## 2. Root Cause Analysis (Grundorsak & Exakta Radnummer)

### A. Varför återanslutning ENDAST fungerar när Spotify-appen spelar en låt
1. **Web Playback SDK faller igenom (t.ex. p.g.a. saknad Widevine DRM i webbläsaren):**
   * I `src/services/spotifyPlayer.ts` anropar `connect()` (r. 386–730, standard `targetMode: 'auto'`) `new window.Spotify.Player(...)` (r. 477) och `player.connect()` (r. 714).
   * Utan Widevine DRM (eller vid `initialization_error` r. 637 / `SDK_READY_TIMEOUT_MS` r. 575) körs `triggerConnectFallback(true)` (r. 518–571), som river ner SDK-spelaren (`teardownSdkPlayer()`, r. 536) och anropar `discoverConnectDevice()` (r. 540).
2. **Spotify Connect API döljer overksamma enheter (`listAvailableDevices`, r. 258–315):**
   * `GET https://api.spotify.com/v1/me/player/devices` returnerar endast enheter som nyligen varit aktiva. När Spotify-appen inte spelar något returneras `[]`, varpå `connect()` sätter `this.lastError = NO_ACTIVE_DEVICE_ERROR` (r. 564) och triggar `callbacks.onError` (r. 565).
   * När användaren spelar en låt i Spotify-appen vaknar enheten i `/v1/me/player/devices`, `discoverConnectDevice()` hittar den och sätter `transportMode = 'connect'`, `ready = true` samt anropar `callbacks.onReady` (r. 347–352) → `App.tsx` (r. 203–206) sätter `mode: 'spotify'`.

### B. Varför anslutningen dör så snart en funktion aktiveras i HockeyJockey
När användaren klickar på en soundboard-knapp (`playSoundPad`, `src/App.tsx` r. 285–312) anropas `audioController.playAt()` (`src/services/audioController.ts` r. 426–735). Följande fyra samverkande fel i `audioController.ts` och `spotifyPlayer.ts` får anslutningen att krascha direkt till `simulated`-läge:

1. **`applyTransportVolume()` körs FÖRE `playTrack()` och invaliderar enheten vid `404` (`audioController.ts` r. 649–655 & `spotifyPlayer.ts` r. 920–953):**
   * I `audioController.playAt()` anropas `await this.applyTransportVolume(initialPlayVolume)` på **r. 649** — innan `this.adapter.isReady()` kontrolleras på **r. 654**.
   * `applyTransportVolume()` (r. 331–332) anropar `spotifyPlayerService.setVolume()` → `sendConnectVolume()` (`PUT /v1/me/player/volume`, r. 930).
   * Om Connect-enheten svarar `404` på volymkommandot anropar `sendConnectVolume()` `this.invalidateDevice()` (**r. 947–948**), vilket sätter `ready = false` och `deviceId = null`.
   * På **r. 654** i `audioController.ts` blir `canUseSpotify = this.adapter.isReady()` därmed `false`. `playTrack()` anropas aldrig, utan `playAt()` faller direkt ner i `else`-grenen (**r. 697–708**) och startar `simulated`-läge!

2. **Destruktiv återhämtning i `playTrack()` (`404`) → `ensureReady()` → `connect()` → `disconnect()` (`spotifyPlayer.ts` r. 810–852, r. 357–384, r. 473, r. 564–565):**
   * Om `PUT /v1/me/player/play?device_id=...` (r. 781, 800) svarar `404` (t.ex. inaktiv/stale enhet) försöker `playTrack()` först `PUT /v1/me/player` (`transferPlayback`, r. 813–826) och därefter `discoverConnectDevice()` (r. 831–839).
   * Om båda misslyckas (eller om `404` kvarstår på r. 845) anropar `playTrack()` `this.invalidateDevice()` (r. 846) och `await this.ensureReady(effectiveClientId)` (r. 847).
   * I `ensureReady()` (**r. 366–371**): när `targetMode !== 'connect'` (standard `'auto'`) anropas `this.connect(...)` (r. 367).
   * `this.connect()` anropar **ovillkorligen `this.disconnect()` (r. 473)**, försöker starta Web Playback SDK igen (upp till 8 s timeout), misslyckas i `triggerConnectFallback` och anropar `this.callbacks.onError?.(NO_ACTIVE_DEVICE_ERROR)` (**r. 564–565**).
   * `App.tsx` `onError` (**r. 230–233**) visar då `NO_ACTIVE_DEVICE_ERROR` i bannern, medan `playTrack()` kastar `Error` (**r. 869**) som fångas av `audioController.playAt()` (**r. 677–696**) och växlar till `mode: 'simulated'` (r. 687).

3. **`discoverConnectDevice()` filtrerar inte bort döda `Hockey DJ Booth`-enheter eller det `deviceId` som just gav `404` (`spotifyPlayer.ts` r. 334–345):**
   * I `discoverConnectDevice()` är `available.find((d) => d.isActive && d.name !== SPOTIFY_PLAYER_NAME)` (r. 343) endast förstahandsval, men fallbacken `available.find((d) => d.isActive) ?? available[0]` (**r. 344–345**) kan välja en gammal/död `Hockey DJ Booth`-instans (från en tidigare SDK-session) eller samma `deviceId` som just returnerade `404` i `playTrack()`.
   * Eftersom `discoverConnectDevice()` då returnerar ett dött `deviceId` som `ready = true`, får varje efterföljande `PUT /v1/me/player/play` direkt `404` och kraschar ner i `simulated`-läge.

4. **`playTrack()` vid `403`/`400` kastar direkt utan fallback eller enhetskontroll (`spotifyPlayer.ts` r. 854–870 & `audioController.ts` r. 677–696):**
   * Om `PUT /v1/me/player/play` svarar `403` eller `400` (t.ex. `Restriction violated` eller ogiltigt kommando mot Connect-enhet) hoppar `playTrack()` över `if (response.status === 404)` (r. 810) och kastar direkt på r. 869.
   * `audioController.playAt()` fångar felet på r. 677 och sätter `mode: 'simulated'` (r. 687) — även om enheten bara behövde `transferPlayback` med `play: true` eller om `spotifyPlayerService.isReady()` fortfarande är `true` (r. 692).

---

## 3. Blast Radius (Regressionsrisk & Sidoeffekter)

* **Beroende Moduler:**
  * `src/services/audioController.ts` (`playAt`, `fadeOutAndPause`, `duckVolume`, `restoreVolume`, `setVolumeImmediate`)
  * `src/App.tsx` (`connectSpotifySdk`, `handleReconnectSpotify`, `spotifyPlayerService.setCallbacks`)
  * `src/components/SetupView.tsx` (`listAvailableDevices`)
* **Spärrade Åtgärder (Vad `Agent-Logic` INTE får göra):**
  * Får **INTE** bryta `AudioTransportAdapter`-gränssnittet eller ta bort Web Audio fallback (`simulated`-läge) när ingen Spotify-enhet finns alls.
  * Får **INTE** störa lokal ljuduppspelning (`sourceType === 'local'`).

---

## 4. Surgical Prescription (Kirurgiskt Åtgärdsrecept)

1. **`src/services/spotifyPlayer.ts` — Filtrera bort död `Hockey DJ Booth` i `discoverConnectDevice()` (r. 334–345):**
   * Exkludera `d.name === SPOTIFY_PLAYER_NAME` när `transportMode !== 'sdk'` (eller när anropet sker från `triggerConnectFallback` / `playTrack`-rediscovery) så länge inte SDK-spelaren faktiskt är aktiv, samt exkludera eventuellt `excludeDeviceId` som just gav `404`.
2. **`src/services/spotifyPlayer.ts` — Icke-destruktiv `ensureReady()` (r. 357–384):**
   * I `ensureReady()`: om `targetMode === 'auto'`, pröva `discoverConnectDevice()` **först** (om extern Connect-enhet finns aktiv) innan `connect()` (som anropar `disconnect()` och spinner upp SDK) körs.
   * Skicka **inte** `NO_ACTIVE_DEVICE_ERROR` till `callbacks.onError` från intern `ensureReady()`-återhämtning under `playTrack()` — låt enbart explicit användarinitierad `connect()` (eller slutligt fel i `playTrack()`) rapportera `onError`.
3. **`src/services/spotifyPlayer.ts` — Säkrare `sendConnectVolume()` & `playTrack()` (`404`/`403`):**
   * I `sendConnectVolume()` (r. 947–948): invalidera **inte** enheten direkt på ett ensamt `404` från `/volume` (vissa Connect-enheter/lägen avvisar volym innan uppspelning startat); låt `playTrack()` äga livscykelbeslutet.
   * I `playTrack()` (r. 810–852): vid `404` eller `403` på första `/play`, försök `transferPlayback` (`PUT /v1/me/player` med `device_ids: [targetId], play: false`) + `sendPlayRequest`, och vid fortsatt fel pröva `discoverConnectDevice` (exklusive det misslyckade `deviceId`).
4. **`src/services/audioController.ts` — Flytta `applyTransportVolume()` efter `playTrack()` i Spotify-grenen (r. 649–676):**
   * I `playAt()` för Spotify-spår: starta uppspelningen via `this.adapter.playTrack(trackUri, safePosition)` **först** (så att Connect-enheten blir aktiv/spelar) och applicera `applyTransportVolume(initialPlayVolume)` efter lyckad `playTrack()` (utom när fade-in från `0.0` kräver föregående volym, där `setVolume`-fel inte får invalidera enheten före `playTrack()`).

---

## 5. Verifiering

* `Agent-Logic` implementerar stegen ovan och kör `npm run build` / projektets testsvit samt `invoke-v2-gate.ps1` för att verifiera att inga regressioner introducerats.
