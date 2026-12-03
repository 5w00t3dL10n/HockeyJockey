# Init Blueprint: 28_dev_server_launcher_script
**Target Project:** HockeyJockey (`/home/ma-auto/DEV/HockeyJockey`)
**Author:** Lead Architect (UEF-V2)
**Ansvarig Executor:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`)
**Status:** LOCKED / SACRED TRUTH (READ-ONLY för utvecklings- och testagenter)

---

## 1. Syfte & Strategiskt Mål
Tillhandahålla ett enkelt, deterministiskt och idempotent OS-nativt startskript i projektroten (`/home/ma-auto/DEV/HockeyJockey/start-dev.sh`) så att användaren när som helst kan starta, starta om, kontrollera status på eller stoppa HockeyJockeys live Vite dev-server (`http://127.0.0.1:5173`) utan manuella bakgrundskommandon.

---

## 2. Rollfördelning (Who Does What)
- **Dirigent (Människa):** Begär startskript och använder det vid behov.
- **Lead Architect (Master):** Genomför Tech Stack Audit och skriver detta `_init.md` + `_task.md`. Skriver aldrig källkod eller skript i chatten.
- **Sub-Agent (`Agent-IO` — `Gemini 4 Hydrogen (Low)`):** Skapar skriptet via filverktyg, verifierar funktionen live (start/status/HTTP 200), arkiverar ritningarna och committar/pushar till `origin/main`.

---

## 3. Tech Stack & Tooling Audit
| Nivå | Prövning | Beslut |
| :--- | :--- | :--- |
| **Nivå 1 – OS-Native** | Bash-skript med standardverktyg (`setsid`/`nohup`, `curl`, `kill`, `ps`, `npm`) | **VALD (Högsta prioritet)** |
| **Nivå 2 – CLI** | `npm run dev` (Vite) anropas av skriptet | **Används via Nivå 1-wrapper** |
| **Nivå 3 – Custom Code** | Python/Node-daemon | **Förkastad** (onödig komplexitet; Nivå 1 räcker fullt ut) |

**Triage-routing:** `Agent-IO` (`Gemini 4 Hydrogen (Low)`).

---

## 4. Gränssnittskontrakt (`/home/ma-auto/DEV/HockeyJockey/start-dev.sh`)
- **Plats & Rättigheter:** `/home/ma-auto/DEV/HockeyJockey/start-dev.sh` med körbarhetsbit (`chmod +x`).
- **Kommandon (första argumentet, default `start`):**
  - `start` (eller utan argument): Kontrollerar om dev-servern redan kör via PID-fil (`/tmp/hockeyjockey-dev.pid`) och port `5173`. Om den redan svarar lämnas den orörd med tydligt besked + URL. Annars startas `npm run dev -- --host 127.0.0.1 --port 5173` fristående i bakgrunden (`setsid -f` / `nohup` med logg till `/tmp/hockeyjockey-dev.log` och PID i `/tmp/hockeyjockey-dev.pid`).
  - `stop`: Stoppar aktiv dev-server via PID-fil / portkontroll och rensar PID-filen rent.
  - `restart`: Kör `stop` följt av `start`.
  - `status`: Visar om servern kör, PID, URL och HTTP-svar från `http://127.0.0.1:5173/` och `/api/tts/status`.
  - `-h` / `--help`: Visar kort svensk användningshjälp.
- **Calm Tech & Säkerhet:**
  - Använder `set -euo pipefail`.
  - Löser projektkatalogen dynamiskt via skriptets egen plats (`SCRIPT_DIR`) så det fungerar oavsett vilken arbetskatalog användaren kör det ifrån.
  - Väntar aktivt upp till ca `10` sekunder (`curl`) vid `start` tills `http://127.0.0.1:5173/` svarar `HTTP 200` (annars exit code `1` med sista raderna från `/tmp/hockeyjockey-dev.log`).

---

## 5. Kvantifierat Funktionsorakel
1. `bash -n /home/ma-auto/DEV/HockeyJockey/start-dev.sh` returnerar `exit code 0` och `test -x` är sann.
2. `./start-dev.sh status` och `./start-dev.sh restart` returnerar `exit code 0`.
3. `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5173/` returnerar `200`, och `/api/tts/status` returnerar `200` JSON efter körning av skriptet.
4. Inga befintliga `src/`- eller `tests/`-filer bryts.
