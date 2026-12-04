# Init Blueprint: 30_auto_duck_on_script
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/private/projects/HockeyJockey`)
**Author:** Lead Architect (UEF-V2)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte & Strategiskt Mål
Ge användaren en valbar inställning (`autoDuckOnScript`) för om **Ducka / Prata** ska aktiveras automatiskt så fort talmanus-steget visas (gäller samtliga fyra flöden: Mål Hemma, Mål Borta, Utvisning Hemma och Utvisning Borta), eller först när användaren trycker på knappen **DUCKA & PRATA**.

## 2. Tech Stack Audit & Triage-routing
| Nivå | Prövning | Beslut |
| :--- | :--- | :--- |
| **Nivå 1 – OS-Native** | Kan inte styra React-modalers state och `AudioController` | **Förkastad** |
| **Nivå 3 – Custom Code** | Ren TS-inställning i `AppSettings`/`MatchProfile` + React-effekt i mål-/utvisningsmodalerna | **VALD** |

- **Implementation:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
- **Verifiering & Gate:** `Agent-Oracle` (`Claude Sonnet 5.5 (Medium)`)
- **Arkivering, Push & Live-omstart:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)

## 3. Gränssnitts- & Datakontrakt
1. **`src/types/models.ts` & `src/data/defaults.ts`:**
   - Lägg till `autoDuckOnScript: boolean;` i `AppSettings` och `MatchProfile['settings']` (`DEFAULT_SETTINGS` och `DEFAULT_MATCH_PROFILES`: `autoDuckOnScript: false` för bakåtkompatibilitet).
2. **`src/utils/domain.ts` (100 % ren TS, noll DOM/`fetch`):**
   - Uppdatera `sanitizeSettings` och `sanitizeMatchProfile`: om `autoDuckOnScript` saknas eller ej är boolean används fallback (`false` / `DEFAULT_SETTINGS.autoDuckOnScript`).
3. **`src/store/useAppStore.ts`:**
   - Inkludera `autoDuckOnScript` i `saveCurrentAsMatchProfile` och `activateMatchProfile`.
4. **`src/components/GoalFlowModal.tsx` & `src/components/PenaltyFlowModal.tsx`:**
   - Båda modalerna hanterar både `home` och `away` (`teamType === 'home' | 'away'`).
   - När `step === 'script'` inträffar och `settings.autoDuckOnScript === true`, trigga automatisk duckning **en gång per inträde i manussteget** (anropa `onDuckAndTalk()` om `isMusicPlaying && !isMusicDucked`, spårat via ref som återställs när man lämnar `'script'` eller stänger modalen).
   - När `settings.autoDuckOnScript === false` sker ingen automatisk duckning vid inträde i `'script'`; duckning aktiveras först när användaren klickar på **DUCKA & PRATA** (eller om `ttsAutoRead` triggar AI-speakern).
5. **`src/components/SetupView.tsx`:**
   - Lägg till tydlig svensk växel under bås-/ljudinställningar: **"Ducka musiken automatiskt när talmanus visas"** (gäller Mål Hemma/Borta och Utvisning Hemma/Borta).

## 4. Kvantifierat Funktionsorakel
1. `npx tsc --noEmit && npm run build` passerar med `exit code 0`.
2. Stage 2-enhetstester verifierar bakåtkompatibel sanering av `autoDuckOnScript` i `sanitizeSettings` och `sanitizeMatchProfile`.
3. Stage 4-orakel verifierar `DEFAULT_SETTINGS`, `MatchProfile`/JSON-rundtur och statisk koppling i `GoalFlowModal.tsx`, `PenaltyFlowModal.tsx` och `SetupView.tsx`.
4. `invoke-v2-gate` returnerar `VERIFIED` och `exit code 0`.
