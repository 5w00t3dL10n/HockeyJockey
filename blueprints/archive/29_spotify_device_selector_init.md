# Init Blueprint: 29_spotify_device_selector
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/private/projects/HockeyJockey`)
**Author:** Lead Architect (UEF-V2)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte & Strategiskt Mål
Ge användaren möjlighet att välja och låsa Spotify-uppspelningen till en specifik dator eller enhet (via **Spotify Connect**) istället för den inbyggda webbläsarspelaren (`Hockey DJ Booth`), så att lokal Spotify Desktop-/mobilapp kan spela musiken direkt (inklusive ev. offline-cache när internet finns för styrning).

## 2. Tech Stack Audit & Triage-routing
| Nivå | Prövning | Beslut |
| :--- | :--- | :--- |
| **Nivå 1 – OS-Native** | Kan inte hantera OAuth2/Spotify Web API i webbläsarens React/TS-tillstånd | **Förkastad** |
| **Nivå 3 – Custom Code** | TypeScript-klientanrop (`GET /v1/me/player/devices`), bakåtkompatibel sanering och React-UI | **VALD** |

- **Implementation:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
- **Verifiering & Gate:** `Agent-Oracle` (`Claude Sonnet 5.5 (Medium)`)
- **Arkivering, Push & Live-omstart:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)

## 3. Gränssnitts- & Datakontrakt
1. **`src/types/models.ts` & `src/data/defaults.ts`:**
   - `export type SpotifyDeviceTargetMode = 'auto' | 'sdk' | 'connect';`
   - `export interface SpotifyConnectDevice { id: string; name: string; type: string; isActive: boolean; }`
   - Lägg till i `AppSettings` och `DEFAULT_SETTINGS`:
     - `spotifyTargetMode: SpotifyDeviceTargetMode` (default `'auto'`)
     - `spotifyPreferredDeviceId: string` (default `''`)
     - `spotifyPreferredDeviceName: string` (default `''`)
2. **`src/utils/domain.ts` (100 % ren TS, noll DOM/`fetch`):**
   - Exportera `isValidSpotifyTargetMode(val: unknown): val is SpotifyDeviceTargetMode`.
   - Uppdatera `sanitizeSettings` bakåtkompatibelt så saknade fält ger `'auto'`, `''`, `''` och ogiltiga lägen faller tillbaka till `'auto'`.
3. **`src/services/spotifyPlayer.ts`:**
   - Exportera `listAvailableDevices(clientId?: string): Promise<SpotifyConnectDevice[]>` via `GET https://api.spotify.com/v1/me/player/devices` (filtrera bort `is_restricted`).
   - Utöka `connect(clientId?, initialVolume?, options?: { targetMode?: SpotifyDeviceTargetMode; preferredDeviceId?: string; preferredDeviceName?: string })` och `discoverConnectDevice(...)`:
     - Vid `targetMode === 'connect'`: hoppa över Web Playback SDK och anslut via `discoverConnectDevice` (matcha i ordning: `preferredDeviceId` -> skiftlägesokänsligt `preferredDeviceName` -> aktiv icke-SDK-enhet -> första tillgängliga enhet).
     - Vid `targetMode === 'sdk'`: använd Web Playback SDK (`Hockey DJ Booth`) utan Connect-fallback.
     - Vid `targetMode === 'auto'`: behåll befintligt beteende (SDK först, Connect-fallback vid behov).
   - Spara valda `targetOptions` på instansen så `ensureReady` återanvänder dem.
4. **`src/App.tsx` & `src/components/SetupView.tsx`:**
   - `App.tsx`: skicka `spotifyTargetMode`, `spotifyPreferredDeviceId`, `spotifyPreferredDeviceName` till `spotifyPlayer.connect(...)` vid uppstart, återanslutning och ändring av enhetsval.
   - `SetupView.tsx` (Spotify-fliken): kompakt sektion **"Uppspelningsenhet (Spotify Connect / Webbläsare)"** med lägesväljare (`auto` / `sdk` / `connect`), knapp **"Hämta mina Spotify-enheter"** och klickbara enheter som sparar ID + namn och återansluter.

## 4. Kvantifierat Funktionsorakel
1. `npx tsc --noEmit && npm run build` passerar med `exit code 0`.
2. Stage 2-enhetstester verifierar `isValidSpotifyTargetMode` + bakåtkompatibel `sanitizeSettings`.
3. Stage 4-orakel verifierar `discoverConnectDevice` / `connect({ targetMode: 'connect', preferredDeviceId })` utan SDK samt att `DEFAULT_SETTINGS` och JSON-rundtur bevarar de 3 nya fälten.
4. `invoke-v2-gate` returnerar `VERIFIED` och `exit code 0`.
