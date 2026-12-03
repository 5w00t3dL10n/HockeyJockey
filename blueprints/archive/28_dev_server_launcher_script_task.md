# Task Contract: 28_dev_server_launcher_script
**Init Reference:** [28_dev_server_launcher_script_init.md](file:///home/ma-auto/DEV/blueprints/HockeyJockey/28_dev_server_launcher_script_init.md)
**Assigned Sub-Agent:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)
**Execution Mode:** Sandbox Mode (Auto-Approve)

---

## Pre-Flight Guardrail (OBLIGATORISK)
- Du agerar som `Agent-IO` (`Gemini 4 Hydrogen (Low)`).
- `_init.md` är strikt READ-ONLY.
- Ändra skriptet enbart via filverktyg (`write_file`), mata aldrig ut kodblock för copy-paste i chatten.
- Rör INTE `src/`, `tests/` eller `vite.config.ts`.

---

## Sekventiella Faser

### Fas 1: Skapa `/home/ma-auto/DEV/HockeyJockey/start-dev.sh`
1. Skapa `/home/ma-auto/DEV/HockeyJockey/start-dev.sh` enligt specifikationen i [28_dev_server_launcher_script_init.md](file:///home/ma-auto/DEV/blueprints/HockeyJockey/28_dev_server_launcher_script_init.md):
   - Dynamisk `SCRIPT_DIR` till `/home/ma-auto/DEV/HockeyJockey`.
   - Stöd för `start` (default), `stop`, `restart`, `status`, `-h`/`--help`.
   - Fristående bakgrundsstart (`setsid -f` eller `nohup ... </dev/null >/tmp/hockeyjockey-dev.log 2>&1 &`) på `127.0.0.1:5173` med PID i `/tmp/hockeyjockey-dev.pid`.
   - Vänteloop upp till 10 s med `curl` mot `http://127.0.0.1:5173/` för att bekräfta `HTTP 200` innan klart-besked skrivs ut.
2. Sätt körbarhetsrättighet (`chmod +x /home/ma-auto/DEV/HockeyJockey/start-dev.sh`) och kör `bash -n`.

### Fas 2: Live Verifiering
1. Testa `/home/ma-auto/DEV/HockeyJockey/start-dev.sh status`.
2. Testa `/home/ma-auto/DEV/HockeyJockey/start-dev.sh restart` och verifiera `exit code 0`.
3. Verifiera att `http://127.0.0.1:5173/` och `http://127.0.0.1:5173/api/tts/status` svarar `HTTP 200`.

### Fas 3: Gate Runner, Arkivering & Git Push
1. Kör `/home/ma-auto/DEV/bin/invoke-v2-gate --project "HockeyJockey" --required-tools "git,node,npm,python,gh" --oracle-script "tests/oracle_hockeyjockey.py"` inifrån `/home/ma-auto/DEV/HockeyJockey` för att säkerställa att repot fortsatt är `VERIFIED` (`exit code 0`).
2. Flytta `28_dev_server_launcher_script_*` till `/home/ma-auto/DEV/ai-master-config/blueprints/archive/HockeyJockey/`, kopiera till `/home/ma-auto/DEV/HockeyJockey/blueprints/archive/` och committa i `/home/ma-auto/DEV/ai-master-config`.
3. Rensa ev. `tests/__pycache__/`, stagea `start-dev.sh`, `.gate_telemetry.json` och `blueprints/archive/28_*` i `/home/ma-auto/DEV/HockeyJockey` (lämna ev. lokal ospårad `src/data/user_config/` utanför), committa och kör `git push origin main`.

---

## Stoppregler
- Om `start-dev.sh` inte lyckas starta servern inom 10 s, skriv ut `/tmp/hockeyjockey-dev.log` och stoppa.

---

## Definition of Done (DoD)
- `/home/ma-auto/DEV/HockeyJockey/start-dev.sh` existerar, är körbar och passerar `bash -n` + live `restart`/`status`.
- `invoke-v2-gate` passerar med `VERIFIED` och `exit_code: 0`.
- Ritningar `28_*` arkiverade och allt pushat till `origin/main`.
