# Task Contract: 30_auto_duck_on_script
**Init Reference:** [30_auto_duck_on_script_init.md](file:///home/ma-auto/DEV/private/projects/HockeyJockey/blueprints/30_auto_duck_on_script_init.md)
**Assigned Sub-Agent:** `Agent-Logic` (`Gemini 4 Neon (Medium)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

## Pre-Flight Guardrail
- Läs relevanta rader i `src/types/models.ts`, `src/data/defaults.ts`, `src/utils/domain.ts`, `src/store/useAppStore.ts`, `src/components/GoalFlowModal.tsx`, `src/components/PenaltyFlowModal.tsx` och `src/components/SetupView.tsx` innan redigering.
- Rör ALDRIG `tests/` eller `_init.md`.
- `src/utils/domain.ts` ska förbli 100 % ren TS.

## Faser
1. Lägg till `autoDuckOnScript: boolean` (default `false`) i `src/types/models.ts`, `src/data/defaults.ts`, `src/utils/domain.ts` (`sanitizeSettings` & `sanitizeMatchProfile`) och `src/store/useAppStore.ts`.
2. Lägg till engångs-autoduck vid inträde i `step === 'script'` i `src/components/GoalFlowModal.tsx` och `src/components/PenaltyFlowModal.tsx` när `settings.autoDuckOnScript` är `true` (gäller både `home` och `away`).
3. Lägg till svensk växel för `autoDuckOnScript` i `src/components/SetupView.tsx`.
4. Kör `npx tsc --noEmit && npm run build` (`exit code 0`).
