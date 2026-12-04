"""Stage 2 Unit Tests for HockeyJockey domain logic (src/utils/domain.ts).

Executed automatically by invoke-v2-gate via:
    python3 -m unittest discover -s tests -p "*test*.py"
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def resolve_tsx_command() -> list[str]:
    """Return command prefix to execute TypeScript via local tsx or npx."""
    local_tsx = PROJECT_ROOT / "node_modules" / ".bin" / "tsx"
    if local_tsx.is_file() and os.access(local_tsx, os.X_OK):
        return [str(local_tsx)]
    return ["npx", "--no-install", "tsx"]


def run_ts_script(ts_source: str) -> Any:
    """Execute a TypeScript ES module snippet via tsx and parse its JSON stdout."""
    cmd = [*resolve_tsx_command(), "--input-type=module", "-"]
    proc = subprocess.run(
        cmd,
        input=ts_source,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"TypeScript execution failed (exit={proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    stdout = proc.stdout.strip()
    if not stdout:
        raise AssertionError("TypeScript execution produced empty stdout.")
    last_line = stdout.splitlines()[-1]
    return json.loads(last_line)


class TestDomainLogic(unittest.TestCase):
    """Unit tests executing real TypeScript exports from src/utils/domain.ts."""

    def test_01_time_parsing_and_formatting(self) -> None:
        """Verify parseTimeMmSsToMs, formatMsToMmSs, and negative/invalid guards."""
        script = """
import { formatMsToMmSs, parseTimeMmSsToMs } from './src/utils/domain.ts';

function expectThrows(fn) {
  try {
    fn();
    return false;
  } catch {
    return true;
  }
}

const result = {
  parse0045: parseTimeMmSsToMs('00:45'),
  parse0215: parseTimeMmSsToMs('02:15'),
  format135000: formatMsToMmSs(135000),
  format45000: formatMsToMmSs(45000),
  formatNegative: formatMsToMmSs(-5000),
  formatZero: formatMsToMmSs(0),
  formatNaN: formatMsToMmSs(Number.NaN),
  formatInfinity: formatMsToMmSs(Number.POSITIVE_INFINITY),
  parseNegativeNonStrict: parseTimeMmSsToMs('-01:00'),
  parseInvalidSec60NonStrict: parseTimeMmSsToMs('01:60'),
  parseInvalidSec99NonStrict: parseTimeMmSsToMs('02:99'),
  parseGarbageNonStrict: parseTimeMmSsToMs('invalid'),
  strictThrowsNegative: expectThrows(() => parseTimeMmSsToMs('-01:00', { strict: true })),
  strictThrowsSec60: expectThrows(() => parseTimeMmSsToMs('01:60', { strict: true })),
  strictThrowsSec99: expectThrows(() => parseTimeMmSsToMs('02:99', { strict: true })),
  strictThrowsGarbage: expectThrows(() => parseTimeMmSsToMs('invalid', { strict: true })),
};
console.log(JSON.stringify(result));
"""
        res = run_ts_script(script)
        self.assertEqual(res["parse0045"], 45000)
        self.assertEqual(res["parse0215"], 135000)
        self.assertEqual(res["format135000"], "02:15")
        self.assertEqual(res["format45000"], "00:45")
        self.assertEqual(res["formatNegative"], "00:00")
        self.assertEqual(res["formatZero"], "00:00")
        self.assertEqual(res["formatNaN"], "00:00")
        self.assertEqual(res["formatInfinity"], "00:00")
        self.assertEqual(res["parseNegativeNonStrict"], 0)
        self.assertEqual(res["parseInvalidSec60NonStrict"], 0)
        self.assertEqual(res["parseInvalidSec99NonStrict"], 0)
        self.assertEqual(res["parseGarbageNonStrict"], 0)
        self.assertTrue(res["strictThrowsNegative"])
        self.assertTrue(res["strictThrowsSec60"])
        self.assertTrue(res["strictThrowsSec99"])
        self.assertTrue(res["strictThrowsGarbage"])

    def test_02_parse_spotify_uri(self) -> None:
        """Verify parseSpotifyUri with standard, intl-sv URLs, and invalid inputs."""
        script = """
import { parseSpotifyUri, tryParseSpotifyUri } from './src/utils/domain.ts';

let invalidThrew = false;
try {
  parseSpotifyUri('https://example.com/track/notvalid');
} catch {
  invalidThrew = true;
}

const result = {
  standardUrl: parseSpotifyUri('https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=abc123'),
  intlSvUrl: parseSpotifyUri('https://open.spotify.com/intl-sv/track/4uLU6hMCjMI75M1A2tKUQC?si=xyz999'),
  directUri: parseSpotifyUri('spotify:track:4uLU6hMCjMI75M1A2tKUQC'),
  invalidThrew,
  emptyResult: tryParseSpotifyUri('   '),
};
console.log(JSON.stringify(result));
"""
        res = run_ts_script(script)
        expected_uri = "spotify:track:4uLU6hMCjMI75M1A2tKUQC"
        self.assertEqual(res["standardUrl"], expected_uri)
        self.assertEqual(res["intlSvUrl"], expected_uri)
        self.assertEqual(res["directUri"], expected_uri)
        self.assertTrue(res["invalidThrew"])
        self.assertFalse(res["emptyResult"]["ok"])

    def test_03_parse_roster_text_preserves_leading_zeros(self) -> None:
        """Verify parseRosterText parses jersey numbers and preserves leading zeros."""
        script = """
import { parseRosterText } from './src/utils/domain.ts';

const roster = parseRosterText('22 Rasmus Karlsson\\n00 Målvakt\\n#14 - Erik Svensson');
const leadingZeroSingle = parseRosterText('07 Anna Berg\\n00 Oscar Holm');

console.log(JSON.stringify({
  roster,
  keys: Object.keys(roster),
  leadingZeroSingle,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(
            res["roster"],
            {
                "22": "Rasmus Karlsson",
                "00": "Målvakt",
                "14": "Erik Svensson",
            },
        )
        self.assertIn("00", res["keys"])
        self.assertIn("22", res["keys"])
        self.assertIn("14", res["keys"])
        self.assertEqual(res["leadingZeroSingle"]["07"], "Anna Berg")
        self.assertEqual(res["leadingZeroSingle"]["00"], "Oscar Holm")

    def test_04_select_next_track_cyclic_rotation(self) -> None:
        """Verify selectNextTrack cycles 0 -> 1 -> 2 -> 0 over a 3-track pool."""
        script = """
import { selectNextTrack } from './src/utils/domain.ts';

const pad = {
  id: 'test-pad',
  label: 'Test Pool',
  category: 'faceoff_off',
  color: '#0284c7',
  tracks: [
    { trackUri: 'spotify:track:1111111111111111111111', title: 'Track 0', artist: 'A', startTimeMs: 0 },
    { trackUri: 'spotify:track:2222222222222222222222', title: 'Track 1', artist: 'B', startTimeMs: 1000 },
    { trackUri: 'spotify:track:3333333333333333333333', title: 'Track 2', artist: 'C', startTimeMs: 2000 },
  ],
};

const emptyPad = { ...pad, tracks: [] };

const step0 = selectNextTrack(pad);
pad.lastPlayedIndex = step0.nextIndex;
const step1 = selectNextTrack(pad);
pad.lastPlayedIndex = step1.nextIndex;
const step2 = selectNextTrack(pad);
pad.lastPlayedIndex = step2.nextIndex;
const step3 = selectNextTrack(pad);

const emptyStep = selectNextTrack(emptyPad);

console.log(JSON.stringify({
  indices: [step0.nextIndex, step1.nextIndex, step2.nextIndex, step3.nextIndex],
  titles: [step0.track?.title, step1.track?.title, step2.track?.title, step3.track?.title],
  emptyStep,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(res["indices"], [0, 1, 2, 0])
        self.assertEqual(res["titles"], ["Track 0", "Track 1", "Track 2", "Track 0"])
        self.assertEqual(res["emptyStep"], {"track": None, "nextIndex": -1})

    def test_05_calculate_volume_steps(self) -> None:
        """Verify duckVolume (8 steps), fadeOutAndPause (12 steps), and zero-division protection."""
        script = """
import { calculateVolumeSteps } from './src/utils/domain.ts';

const duckSteps = calculateVolumeSteps(1.0, 0.2, 400, 50);
const fadeSteps = calculateVolumeSteps(1.0, 0.0, 600, 50);
const zeroDuration = calculateVolumeSteps(1.0, 0.2, 0, 50);
const zeroInterval = calculateVolumeSteps(1.0, 0.2, 400, 0);
const bothZero = calculateVolumeSteps(1.0, 0.0, 0, 0);
const negativeDuration = calculateVolumeSteps(1.0, 0.4, -200, 50);

console.log(JSON.stringify({
  duckSteps,
  fadeSteps,
  zeroDuration,
  zeroInterval,
  bothZero,
  negativeDuration,
}));
"""
        res = run_ts_script(script)

        duck_steps = res["duckSteps"]
        self.assertEqual(len(duck_steps), 8)
        self.assertAlmostEqual(duck_steps[-1], 0.2, places=6)
        for idx, val in enumerate(duck_steps):
            self.assertIsInstance(val, (int, float))
            self.assertTrue(math.isfinite(val))
            self.assertGreaterEqual(val, 0.2)
            self.assertLessEqual(val, 1.0)
            if idx > 0:
                self.assertLess(val, duck_steps[idx - 1])

        fade_steps = res["fadeSteps"]
        self.assertEqual(len(fade_steps), 12)
        self.assertEqual(fade_steps[-1], 0.0)
        for idx, val in enumerate(fade_steps):
            self.assertIsInstance(val, (int, float))
            self.assertTrue(math.isfinite(val))
            self.assertGreaterEqual(val, 0.0)
            self.assertLessEqual(val, 1.0)
            if idx > 0:
                self.assertLess(val, fade_steps[idx - 1])

        for guard_key in ("zeroDuration", "zeroInterval", "bothZero", "negativeDuration"):
            steps = res[guard_key]
            self.assertIsInstance(steps, list)
            self.assertGreaterEqual(len(steps), 1)
            for val in steps:
                self.assertIsInstance(val, (int, float))
                self.assertTrue(math.isfinite(val))

        self.assertEqual(res["zeroDuration"][-1], 0.2)
        self.assertEqual(res["bothZero"][-1], 0.0)

    def test_06_generate_penalty_and_goal_scripts(self) -> None:
        """Verify Swedish script generation for penalties (player, unknown, team) and goals (0, 1, 2 assists)."""
        script = """
import { DEFAULT_SETTINGS } from './src/data/defaults.ts';
import { generateGoalScript, generatePenaltyScript } from './src/utils/domain.ts';

const penaltyPlayer = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Tripping',
  duration: '2 minuter',
  playerNumber: '22',
  playerName: 'Rasmus Karlsson',
});

const penaltyNumberUnknownName = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Hooking',
  duration: '2 minuter',
  playerNumber: '99',
  playerName: '',
});

const penaltyUnknownNumber = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Slashing',
  duration: '2 minuter',
  playerNumber: '',
  playerName: '',
});

const penaltyTeam = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Timrå IK',
  penaltyLabel: 'För många spelare',
  duration: '2 minuter',
  isTeamPenalty: true,
});

const goalNoAssist = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '14',
  scorerName: 'Erik Svensson',
  assists: [],
});

const goalNoAssistUnknownName = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '00',
  scorerName: '',
  assists: [],
});

const goalOneAssist = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '14',
  scorerName: 'Erik Svensson',
  assists: [{ number: '22', name: 'Rasmus Karlsson' }],
});

const goalTwoAssists = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '14',
  scorerName: 'Erik Svensson',
  assists: [
    { number: '22', name: 'Rasmus Karlsson' },
    { number: '10', name: 'Albin Söderberg' },
  ],
});

console.log(JSON.stringify({
  penaltyPlayer,
  penaltyNumberUnknownName,
  penaltyUnknownNumber,
  penaltyTeam,
  goalNoAssist,
  goalNoAssistUnknownName,
  goalOneAssist,
  goalTwoAssists,
}));
"""
        res = run_ts_script(script)

        self.assertEqual(
            res["penaltyPlayer"],
            "Sundsvall Hockey drar på sig en utvisning genom nummer 22, Rasmus Karlsson, 2 minuter för Tripping.",
        )
        self.assertEqual(
            res["penaltyNumberUnknownName"],
            "Sundsvall Hockey drar på sig en utvisning genom nummer 99, 2 minuter för Hooking.",
        )
        self.assertEqual(
            res["penaltyUnknownNumber"],
            "Lagstraff för Sundsvall Hockey, 2 minuter för Slashing.",
        )
        self.assertEqual(
            res["penaltyTeam"],
            "Lagstraff för Timrå IK, 2 minuter för För många spelare.",
        )
        self.assertEqual(
            res["goalNoAssist"],
            "Mål för Sundsvall Hockey! Målskytt nummer 14, Erik Svensson.",
        )
        self.assertEqual(
            res["goalNoAssistUnknownName"],
            "Mål för Sundsvall Hockey! Målskytt nummer 00.",
        )
        self.assertEqual(
            res["goalOneAssist"],
            "Mål för Sundsvall Hockey! Målskytt nummer 14, Erik Svensson. Framspelad av nummer 22 Rasmus Karlsson.",
        )
        self.assertEqual(
            res["goalTwoAssists"],
            "Mål för Sundsvall Hockey! Målskytt nummer 14, Erik Svensson. Framspelad av nummer 22 Rasmus Karlsson och nummer 10 Albin Söderberg.",
        )

        for key, text in res.items():
            self.assertNotIn("{", text, f"Unreplaced placeholder in {key}: {text}")
            self.assertNotIn("}", text, f"Unreplaced placeholder in {key}: {text}")

    def test_07_normalize_and_format_hotkeys(self) -> None:
        """Verify normalizeHotkeyString and formatHotkeyFromEvent including modifiers and edge cases."""
        script = """
import { formatHotkeyFromEvent, normalizeHotkeyString } from './src/utils/domain.ts';

const normalized = {
  spaceLower: normalizeHotkeyString('space'),
  spaceChar: normalizeHotkeyString(' '),
  shiftSpace: normalizeHotkeyString('shift+space'),
  keyD: normalizeHotkeyString('KeyD'),
  lowerD: normalizeHotkeyString('d'),
  f1: normalizeHotkeyString('f1'),
  digit1: normalizeHotkeyString('Digit1'),
  shiftDigit1: normalizeHotkeyString('shift+Digit1'),
  reorderedMods: normalizeHotkeyString('shift+ctrl+KeyD'),
  modShiftOnly: normalizeHotkeyString('Shift'),
  modCtrlOnly: normalizeHotkeyString('Ctrl'),
  modControlOnly: normalizeHotkeyString('Control'),
  modAltOnly: normalizeHotkeyString('Alt'),
  modMetaOnly: normalizeHotkeyString('Meta'),
  modShiftLeftOnly: normalizeHotkeyString('ShiftLeft'),
  empty: normalizeHotkeyString(''),
  whitespace: normalizeHotkeyString('   '),
};

const formatted = {
  evSpace: formatHotkeyFromEvent({ key: ' ', code: 'Space' }),
  evShiftSpace: formatHotkeyFromEvent({ key: ' ', code: 'Space', shiftKey: true }),
  evKeyDLower: formatHotkeyFromEvent({ key: 'd', code: 'KeyD' }),
  evKeyDUpper: formatHotkeyFromEvent({ key: 'D', code: 'KeyD' }),
  evKeyDNoCode: formatHotkeyFromEvent({ key: 'd' }),
  evF1: formatHotkeyFromEvent({ key: 'F1', code: 'F1' }),
  evDigit1ShiftBang: formatHotkeyFromEvent({ key: '!', code: 'Digit1', shiftKey: true }),
  evDigit1ShiftOne: formatHotkeyFromEvent({ key: '1', code: 'Digit1', shiftKey: true }),
  evStandaloneShift: formatHotkeyFromEvent({ key: 'Shift', code: 'ShiftLeft', shiftKey: true }),
  evStandaloneCtrl: formatHotkeyFromEvent({ key: 'Control', code: 'ControlLeft', ctrlKey: true }),
  evStandaloneAlt: formatHotkeyFromEvent({ key: 'Alt', code: 'AltLeft', altKey: true }),
  evStandaloneMeta: formatHotkeyFromEvent({ key: 'Meta', code: 'MetaLeft', metaKey: true }),
};

console.log(JSON.stringify({ normalized, formatted }));
"""
        res = run_ts_script(script)
        n = res["normalized"]
        self.assertEqual(n["spaceLower"], "Space")
        self.assertEqual(n["spaceChar"], "Space")
        self.assertEqual(n["shiftSpace"], "Shift+Space")
        self.assertEqual(n["keyD"], "D")
        self.assertEqual(n["lowerD"], "D")
        self.assertEqual(n["f1"], "F1")
        self.assertEqual(n["digit1"], "1")
        self.assertEqual(n["shiftDigit1"], "Shift+1")
        self.assertEqual(n["reorderedMods"], "Ctrl+Shift+D")

        for mod_key in (
            "modShiftOnly",
            "modCtrlOnly",
            "modControlOnly",
            "modAltOnly",
            "modMetaOnly",
            "modShiftLeftOnly",
            "empty",
            "whitespace",
        ):
            self.assertEqual(n[mod_key], "", f"Expected '' for {mod_key}, got {n[mod_key]!r}")

        f = res["formatted"]
        self.assertEqual(f["evSpace"], "Space")
        self.assertEqual(f["evShiftSpace"], "Shift+Space")
        self.assertEqual(f["evKeyDLower"], "D")
        self.assertEqual(f["evKeyDUpper"], "D")
        self.assertEqual(f["evKeyDNoCode"], "D")
        self.assertEqual(f["evF1"], "F1")
        self.assertEqual(f["evDigit1ShiftBang"], "Shift+1")
        self.assertEqual(f["evDigit1ShiftOne"], "Shift+1")

        for standalone_key in (
            "evStandaloneShift",
            "evStandaloneCtrl",
            "evStandaloneAlt",
            "evStandaloneMeta",
        ):
            self.assertEqual(
                f[standalone_key],
                "",
                f"Expected '' for {standalone_key}, got {f[standalone_key]!r}",
            )

    def test_08_assign_hotkey_and_resolve_hotkey_match(self) -> None:
        """Verify assignHotkey (actions, pads, conflict resolution, clearing) and resolveHotkeyMatch."""
        script = """
import { DEFAULT_KEY_BINDINGS } from './src/data/defaults.ts';
import { assignHotkey, resolveHotkeyMatch } from './src/utils/domain.ts';

const initial = {
  actions: { ...DEFAULT_KEY_BINDINGS.actions },
  pads: { ...DEFAULT_KEY_BINDINGS.pads },
};

// 1. Assign non-conflicting key to MatchActionId
const step1 = assignHotkey(initial, { type: 'action', id: 'toggleDuck' }, 'KeyM');
const matchM = resolveHotkeyMatch(step1.keyBindings, 'm');
const matchOldD = resolveHotkeyMatch(step1.keyBindings, 'd');

// 2. Assign non-conflicting key to SoundPad
const step2 = assignHotkey(step1.keyBindings, { type: 'pad', id: 'pad-organ-1' }, 'Digit1');
const match1 = resolveHotkeyMatch(step2.keyBindings, '1');

// 3. Conflict resolution: Pad steals key from Action ('goalHome' currently has 'F1')
const step3 = assignHotkey(step2.keyBindings, { type: 'pad', id: 'pad-hype-1' }, 'f1');
const matchF1AfterPadSteal = resolveHotkeyMatch(step3.keyBindings, 'F1');

// 4. Conflict resolution: Action steals key from Pad ('pad-organ-1' currently has '1')
const step4 = assignHotkey(step3.keyBindings, { type: 'action', id: 'goalHome' }, 'Digit1');
const match1AfterActionSteal = resolveHotkeyMatch(step4.keyBindings, '1');

// 5. Conflict resolution: Pad steals key from another Pad ('pad-hype-1' currently has 'F1')
const step5 = assignHotkey(step4.keyBindings, { type: 'pad', id: 'pad-misc-timeout' }, 'F1');
const matchF1AfterPadToPad = resolveHotkeyMatch(step5.keyBindings, 'F1');

// 6. Conflict resolution: Action steals key from another Action ('fadeOut' currently has 'Space')
const step6 = assignHotkey(step5.keyBindings, { type: 'action', id: 'hardStop' }, 'space');
const matchSpaceAfterActionToAction = resolveHotkeyMatch(step6.keyBindings, 'Space');

// 7. Re-assigning same key to same target produces null replacedTarget
const step7Same = assignHotkey(step6.keyBindings, { type: 'action', id: 'hardStop' }, 'Space');

// 8. Clearing action and pad bindings with ''
const step8ClearAction = assignHotkey(step7Same.keyBindings, { type: 'action', id: 'hardStop' }, '');
const matchSpaceAfterClear = resolveHotkeyMatch(step8ClearAction.keyBindings, 'Space');

const step9ClearPad = assignHotkey(step8ClearAction.keyBindings, { type: 'pad', id: 'pad-misc-timeout' }, '');
const matchF1AfterClear = resolveHotkeyMatch(step9ClearPad.keyBindings, 'F1');

console.log(JSON.stringify({
  initialToggleDuckPreserved: initial.actions.toggleDuck,
  step1Replaced: step1.replacedTarget,
  step1ToggleDuck: step1.keyBindings.actions.toggleDuck,
  matchM,
  matchOldD,
  step2Replaced: step2.replacedTarget,
  step2PadOrgan: step2.keyBindings.pads['pad-organ-1'],
  match1,
  step3Replaced: step3.replacedTarget,
  step3GoalHome: step3.keyBindings.actions.goalHome,
  step3PadHype: step3.keyBindings.pads['pad-hype-1'],
  matchF1AfterPadSteal,
  step4Replaced: step4.replacedTarget,
  step4HasPadOrgan: 'pad-organ-1' in step4.keyBindings.pads,
  step4GoalHome: step4.keyBindings.actions.goalHome,
  match1AfterActionSteal,
  step5Replaced: step5.replacedTarget,
  step5HasPadHype: 'pad-hype-1' in step5.keyBindings.pads,
  step5PadMisc: step5.keyBindings.pads['pad-misc-timeout'],
  matchF1AfterPadToPad,
  step6Replaced: step6.replacedTarget,
  step6FadeOut: step6.keyBindings.actions.fadeOut,
  step6HardStop: step6.keyBindings.actions.hardStop,
  matchSpaceAfterActionToAction,
  step7Replaced: step7Same.replacedTarget,
  step8Replaced: step8ClearAction.replacedTarget,
  step8HardStop: step8ClearAction.keyBindings.actions.hardStop,
  matchSpaceAfterClear,
  step9Replaced: step9ClearPad.replacedTarget,
  step9HasPadMisc: 'pad-misc-timeout' in step9ClearPad.keyBindings.pads,
  matchF1AfterClear,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(res["initialToggleDuckPreserved"], "D")
        self.assertIsNone(res["step1Replaced"])
        self.assertEqual(res["step1ToggleDuck"], "M")
        self.assertEqual(res["matchM"], {"type": "action", "id": "toggleDuck"})
        self.assertIsNone(res["matchOldD"])

        self.assertIsNone(res["step2Replaced"])
        self.assertEqual(res["step2PadOrgan"], "1")
        self.assertEqual(res["match1"], {"type": "pad", "id": "pad-organ-1"})

        self.assertEqual(res["step3Replaced"], "action:goalHome")
        self.assertEqual(res["step3GoalHome"], "")
        self.assertEqual(res["step3PadHype"], "F1")
        self.assertEqual(res["matchF1AfterPadSteal"], {"type": "pad", "id": "pad-hype-1"})

        self.assertEqual(res["step4Replaced"], "pad:pad-organ-1")
        self.assertFalse(res["step4HasPadOrgan"])
        self.assertEqual(res["step4GoalHome"], "1")
        self.assertEqual(res["match1AfterActionSteal"], {"type": "action", "id": "goalHome"})

        self.assertEqual(res["step5Replaced"], "pad:pad-hype-1")
        self.assertFalse(res["step5HasPadHype"])
        self.assertEqual(res["step5PadMisc"], "F1")
        self.assertEqual(res["matchF1AfterPadToPad"], {"type": "pad", "id": "pad-misc-timeout"})

        self.assertEqual(res["step6Replaced"], "action:fadeOut")
        self.assertEqual(res["step6FadeOut"], "")
        self.assertEqual(res["step6HardStop"], "Space")
        self.assertEqual(res["matchSpaceAfterActionToAction"], {"type": "action", "id": "hardStop"})

        self.assertIsNone(res["step7Replaced"])

        self.assertIsNone(res["step8Replaced"])
        self.assertEqual(res["step8HardStop"], "")
        self.assertIsNone(res["matchSpaceAfterClear"])

        self.assertIsNone(res["step9Replaced"])
        self.assertFalse(res["step9HasPadMisc"])
        self.assertIsNone(res["matchF1AfterClear"])

    def test_09_backward_compatible_sanitize_match_config(self) -> None:
        """Verify legacy snapshots without keyBindings/savedRosters/matchProfiles and empty spotifyClientId migrate without data loss."""
        script = """
import {
  DEFAULT_KEY_BINDINGS,
  DEFAULT_MATCH_PROFILES,
  DEFAULT_SAVED_ROSTERS,
  DEFAULT_SPOTIFY_CLIENT_ID,
} from './src/data/defaults.ts';
import { sanitizeMatchConfig } from './src/utils/domain.ts';

const legacySnapshot = {
  version: 1,
  teams: {
    home: {
      id: 'home',
      name: 'Hudiksvall HC',
      color: '#1e3a8a',
      roster: {
        '00': 'Olle Målvakt',
        '19': 'Karl Kämpe',
      },
    },
    away: {
      id: 'away',
      name: 'Njurunda SK',
      color: '#b91c1c',
      roster: {
        '00': 'Kalle Keeper',
        '88': 'Viktor Forward',
      },
    },
  },
  soundPads: [
    {
      id: 'legacy-pad-goal',
      label: 'Legacy Mållåt',
      category: 'goal_home',
      color: '#2563eb',
      volume: 0.75,
      triggerFlow: 'goal_home',
      tracks: [
        {
          trackUri: 'spotify:track:2KH16WveTQWT6KOG9Rg6e2',
          title: 'Legacy Goal Anthem',
          artist: 'Legacy Artist',
          startTimeMs: 12000,
        },
      ],
    },
    {
      id: 'legacy-pad-hype',
      label: 'Legacy Pepp',
      category: 'hype',
      color: '#059669',
      volume: 0.9,
      triggerFlow: null,
      tracks: [
        {
          trackUri: 'spotify:track:4uLU6hMCjMI75M1A2tKUQC',
          title: 'Legacy Hype Track',
          artist: 'Arena',
          startTimeMs: 30000,
        },
      ],
    },
  ],
  settings: {
    duckVolume: 0.32,
    fadeOutDurationMs: 750,
    spotifyClientId: '',
    spotifyRedirectUri: 'http://127.0.0.1:5173/callback',
    scriptTemplates: {
      penalty: '{team} utvisning #{number} {name}, {duration} ({reason}).',
      penaltyTeam: 'Lagstraff {team}, {duration} {reason}.',
      goal: 'Mål {team} #{scorerNumber} {scorerName}!',
      goalWithAssist: 'Mål {team} #{scorerNumber} {scorerName}, assist {assists}.',
    },
  },
};

const migrated = sanitizeMatchConfig(legacySnapshot);
const migratedFromEnvelope = sanitizeMatchConfig({ state: legacySnapshot, version: 1 });

const legacyWithPadHotkey = {
  ...legacySnapshot,
  soundPads: [
    legacySnapshot.soundPads[0],
    { ...legacySnapshot.soundPads[1], hotkey: 'Digit9' },
  ],
};
const migratedWithPadHotkey = sanitizeMatchConfig(legacyWithPadHotkey);

console.log(JSON.stringify({
  legacySnapshot,
  migrated,
  migratedFromEnvelope,
  migratedWithPadHotkey,
  expectedClientId: DEFAULT_SPOTIFY_CLIENT_ID,
  expectedKeyBindings: DEFAULT_KEY_BINDINGS,
  expectedSavedRosters: DEFAULT_SAVED_ROSTERS,
  expectedMatchProfiles: DEFAULT_MATCH_PROFILES,
}));
"""
        res = run_ts_script(script)
        legacy = res["legacySnapshot"]
        migrated = res["migrated"]

        self.assertEqual(res["expectedClientId"], "35b681ec04634ec3a6a5083ce87216c4")
        self.assertEqual(migrated["settings"]["spotifyClientId"], "35b681ec04634ec3a6a5083ce87216c4")
        self.assertEqual(migrated["settings"]["keyBindings"], res["expectedKeyBindings"])
        self.assertEqual(migrated["savedRosters"], res["expectedSavedRosters"])
        self.assertGreaterEqual(len(migrated["savedRosters"]), 4)
        self.assertEqual(migrated["matchProfiles"], res["expectedMatchProfiles"])
        self.assertGreaterEqual(len(migrated["matchProfiles"]), 2)

        # Verify zero data loss in existing teams, soundPads, and settings
        self.assertEqual(migrated["teams"], legacy["teams"])
        self.assertEqual(migrated["teams"]["home"]["roster"]["00"], "Olle Målvakt")
        self.assertEqual(migrated["teams"]["away"]["roster"]["00"], "Kalle Keeper")
        self.assertEqual(migrated["soundPads"], legacy["soundPads"])
        self.assertEqual(migrated["settings"]["duckVolume"], 0.32)
        self.assertEqual(migrated["settings"]["fadeOutDurationMs"], 750)
        self.assertEqual(migrated["settings"]["scriptTemplates"], legacy["settings"]["scriptTemplates"])

        # Verify Zustand persist envelope migration produces identical output
        self.assertEqual(res["migratedFromEnvelope"], migrated)

        # Verify legacy pad.hotkey adoption without losing DEFAULT_KEY_BINDINGS.actions
        with_hotkey = res["migratedWithPadHotkey"]
        self.assertEqual(
            with_hotkey["settings"]["keyBindings"]["actions"],
            res["expectedKeyBindings"]["actions"],
        )
        self.assertEqual(with_hotkey["settings"]["keyBindings"]["pads"].get("legacy-pad-hype"), "9")
        self.assertEqual(with_hotkey["soundPads"][1].get("hotkey"), "9")

    def test_10_extract_spotify_track_id(self) -> None:
        """Verify extractSpotifyTrackId extracts IDs from track URLs, intl-sv URLs, URIs, and returns null for invalid inputs."""
        script = """
import { extractSpotifyTrackId } from './src/utils/domain.ts';

const result = {
  exampleUrl: extractSpotifyTrackId('https://open.spotify.com/track/4QcBuV31ukMvsvviytKjWx?si=ccd5352978464589'),
  intlSvWithQuery: extractSpotifyTrackId('https://open.spotify.com/intl-sv/track/4QcBuV31ukMvsvviytKjWx?si=ccd5352978464589'),
  intlSvPlain: extractSpotifyTrackId('https://open.spotify.com/intl-sv/track/4QcBuV31ukMvsvviytKjWx'),
  spotifyUri: extractSpotifyTrackId('spotify:track:4QcBuV31ukMvsvviytKjWx'),
  trimmedUrl: extractSpotifyTrackId('  https://open.spotify.com/track/4QcBuV31ukMvsvviytKjWx?si=ccd5352978464589  '),
  invalidEmpty: extractSpotifyTrackId(''),
  invalidWhitespace: extractSpotifyTrackId('   '),
  invalidGarbage: extractSpotifyTrackId('not-a-spotify-link'),
  invalidHost: extractSpotifyTrackId('https://example.com/track/4QcBuV31ukMvsvviytKjWx'),
  invalidPlaylist: extractSpotifyTrackId('https://open.spotify.com/playlist/4QcBuV31ukMvsvviytKjWx'),
  invalidAlbum: extractSpotifyTrackId('https://open.spotify.com/album/4QcBuV31ukMvsvviytKjWx'),
  invalidShortId: extractSpotifyTrackId('https://open.spotify.com/track/4QcBuV31ukM'),
  invalidUriType: extractSpotifyTrackId('spotify:album:4QcBuV31ukMvsvviytKjWx'),
  invalidUriChars: extractSpotifyTrackId('spotify:track:4QcBuV31ukMvsvviytKjW!'),
};
console.log(JSON.stringify(result));
"""
        res = run_ts_script(script)
        expected_id = "4QcBuV31ukMvsvviytKjWx"
        self.assertEqual(res["exampleUrl"], expected_id)
        self.assertEqual(res["intlSvWithQuery"], expected_id)
        self.assertEqual(res["intlSvPlain"], expected_id)
        self.assertEqual(res["spotifyUri"], expected_id)
        self.assertEqual(res["trimmedUrl"], expected_id)

        for invalid_key in (
            "invalidEmpty",
            "invalidWhitespace",
            "invalidGarbage",
            "invalidHost",
            "invalidPlaylist",
            "invalidAlbum",
            "invalidShortId",
            "invalidUriType",
            "invalidUriChars",
        ):
            self.assertIsNone(
                res[invalid_key],
                f"Expected null for {invalid_key}, got {res[invalid_key]!r}",
            )

    def test_11_parse_spotify_metadata_payload(self) -> None:
        """Verify parseSpotifyMetadataPayload across Web API, Embed __NEXT_DATA__/HTML, oEmbed, and invalid payloads."""
        script = """
import { parseSpotifyMetadataPayload } from './src/utils/domain.ts';

const webApiMultiArtist = parseSpotifyMetadataPayload({
  id: '4QcBuV31ukMvsvviytKjWx',
  name: 'Goal Horn Anthem',
  artists: [
    { name: 'Artist Ett' },
    { name: 'Artist Två' },
    { name: 'DJ Hockey' },
  ],
});

const webApiJsonString = parseSpotifyMetadataPayload(JSON.stringify({
  name: 'Powerplay Riff',
  artists: [{ name: 'Band A' }, { name: 'Band B' }],
}));

const embedNextDataObj = parseSpotifyMetadataPayload({
  props: {
    pageProps: {
      state: {
        data: {
          entity: {
            name: 'Embed Track Title',
            artists: [{ name: 'Embed Artist 1' }, { name: 'Embed Artist 2' }],
          },
        },
      },
    },
  },
});

const embedNextDataSubtitleFallback = parseSpotifyMetadataPayload(JSON.stringify({
  props: {
    pageProps: {
      state: {
        data: {
          entity: {
            title: 'Embed Subtitle Track',
            subtitle: 'Embed Subtitle Artist',
          },
        },
      },
    },
  },
}));

const embedHtmlNextData = parseSpotifyMetadataPayload(`
  <!doctype html>
  <html>
    <head><title>Spotify</title></head>
    <body>
      <script id="__NEXT_DATA__" type="application/json">
        {"props":{"pageProps":{"state":{"data":{"entity":{"name":"HTML NextData Song","artists":[{"name":"NextData Artist 1"},{"name":"NextData Artist 2"}]}}}}}}
      </script>
    </body>
  </html>
`);

const embedHtmlTitleFallbackEn = parseSpotifyMetadataPayload(`
  <!doctype html>
  <html>
    <head>
      <title>Hockey Victory - song and lyrics by Arena Rockers | Spotify</title>
    </head>
    <body></body>
  </html>
`);

const embedHtmlTitleFallbackSv = parseSpotifyMetadataPayload(`
  <!doctype html>
  <html>
    <head>
      <title>Målfest i Hallen - låt och text av Hemmalaget | Spotify</title>
    </head>
    <body></body>
  </html>
`);

const embedHtmlTitleFallbackDashEntities = parseSpotifyMetadataPayload(`
  <!doctype html>
  <html>
    <head>
      <script id="__NEXT_DATA__" type="application/json">{broken json</script>
      <title>Rock &amp; Goal - The Skates &amp; Co | Spotify</title>
    </head>
    <body></body>
  </html>
`);

const oembedTitleDashArtist = parseSpotifyMetadataPayload({
  title: 'Slapshot - Puck Rockers',
  author_name: 'Spotify',
  provider_name: 'Spotify',
});

const oembedAuthorName = parseSpotifyMetadataPayload({
  title: 'Sudden Death',
  author_name: 'Arena Brass',
  provider_name: 'Spotify',
});

const oembedTitleDashNoAuthor = parseSpotifyMetadataPayload({
  title: 'Overtime Hero - Ice Breakers',
});

const invalidNull = parseSpotifyMetadataPayload(null);
const invalidUndefined = parseSpotifyMetadataPayload(undefined);
const invalidNumber = parseSpotifyMetadataPayload(12345);
const invalidArray = parseSpotifyMetadataPayload(['track']);
const invalidEmptyObj = parseSpotifyMetadataPayload({});
const invalidEmptyStr = parseSpotifyMetadataPayload('');
const invalidWhitespace = parseSpotifyMetadataPayload('   ');
const invalidPlainText = parseSpotifyMetadataPayload('plain text without metadata');
const invalidGenericHtml = parseSpotifyMetadataPayload('<html><head><title>Spotify – Web Player</title></head></html>');
const invalidBlankNameWebApi = parseSpotifyMetadataPayload({ name: '   ', artists: [{ name: 'Ghost' }] });
const invalidBlankTitleOembed = parseSpotifyMetadataPayload({ title: '  ', author_name: 'Artist' });

console.log(JSON.stringify({
  webApiMultiArtist,
  webApiJsonString,
  embedNextDataObj,
  embedNextDataSubtitleFallback,
  embedHtmlNextData,
  embedHtmlTitleFallbackEn,
  embedHtmlTitleFallbackSv,
  embedHtmlTitleFallbackDashEntities,
  oembedTitleDashArtist,
  oembedAuthorName,
  oembedTitleDashNoAuthor,
  invalidNull,
  invalidUndefined,
  invalidNumber,
  invalidArray,
  invalidEmptyObj,
  invalidEmptyStr,
  invalidWhitespace,
  invalidPlainText,
  invalidGenericHtml,
  invalidBlankNameWebApi,
  invalidBlankTitleOembed,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(
            res["webApiMultiArtist"],
            {"title": "Goal Horn Anthem", "artist": "Artist Ett, Artist Två, DJ Hockey"},
        )
        self.assertEqual(
            res["webApiJsonString"],
            {"title": "Powerplay Riff", "artist": "Band A, Band B"},
        )
        self.assertEqual(
            res["embedNextDataObj"],
            {"title": "Embed Track Title", "artist": "Embed Artist 1, Embed Artist 2"},
        )
        self.assertEqual(
            res["embedNextDataSubtitleFallback"],
            {"title": "Embed Subtitle Track", "artist": "Embed Subtitle Artist"},
        )
        self.assertEqual(
            res["embedHtmlNextData"],
            {"title": "HTML NextData Song", "artist": "NextData Artist 1, NextData Artist 2"},
        )
        self.assertEqual(
            res["embedHtmlTitleFallbackEn"],
            {"title": "Hockey Victory", "artist": "Arena Rockers"},
        )
        self.assertEqual(
            res["embedHtmlTitleFallbackSv"],
            {"title": "Målfest i Hallen", "artist": "Hemmalaget"},
        )
        self.assertEqual(
            res["embedHtmlTitleFallbackDashEntities"],
            {"title": "Rock & Goal", "artist": "The Skates & Co"},
        )
        self.assertEqual(
            res["oembedTitleDashArtist"],
            {"title": "Slapshot", "artist": "Puck Rockers"},
        )
        self.assertEqual(
            res["oembedAuthorName"],
            {"title": "Sudden Death", "artist": "Arena Brass"},
        )
        self.assertEqual(
            res["oembedTitleDashNoAuthor"],
            {"title": "Overtime Hero", "artist": "Ice Breakers"},
        )

        for invalid_key in (
            "invalidNull",
            "invalidUndefined",
            "invalidNumber",
            "invalidArray",
            "invalidEmptyObj",
            "invalidEmptyStr",
            "invalidWhitespace",
            "invalidPlainText",
            "invalidGenericHtml",
            "invalidBlankNameWebApi",
            "invalidBlankTitleOembed",
        ):
            self.assertIsNone(
                res[invalid_key],
                f"Expected null for {invalid_key}, got {res[invalid_key]!r}",
            )

    def test_12_away_goal_silence_sanitize_match_config(self) -> None:
        """Verify awayGoalSilence defaults to true in legacy configs and preserves explicit true/false in settings and MatchProfile.settings."""
        script = """
import { DEFAULT_SETTINGS, DEFAULT_SOUND_PADS } from './src/data/defaults.ts';
import { sanitizeMatchConfig } from './src/utils/domain.ts';

const legacyWithoutAwayGoalSilence = sanitizeMatchConfig({
  version: 1,
  settings: {
    duckVolume: 0.25,
    fadeOutDurationMs: 500,
  },
});

const missingSettingsCompletely = sanitizeMatchConfig({
  version: 1,
});

const invalidTypeAwayGoalSilence = sanitizeMatchConfig({
  version: 1,
  settings: {
    awayGoalSilence: 'false',
  },
});

const explicitFalse = sanitizeMatchConfig({
  version: 1,
  settings: {
    awayGoalSilence: false,
  },
  matchProfiles: [
    {
      id: 'prof-false',
      name: 'Profil Tystnad AV',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        duckVolume: 0.3,
        awayGoalSilence: false,
      },
      updatedAt: '2026-01-01T00:00:00.000Z',
    },
    {
      id: 'prof-true',
      name: 'Profil Tystnad PÅ',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        duckVolume: 0.2,
        awayGoalSilence: true,
      },
      updatedAt: '2026-01-01T00:00:00.000Z',
    },
  ],
});

const explicitTrue = sanitizeMatchConfig({
  version: 1,
  settings: {
    awayGoalSilence: true,
  },
});

console.log(JSON.stringify({
  defaultSetting: DEFAULT_SETTINGS.awayGoalSilence,
  legacyValue: legacyWithoutAwayGoalSilence.settings.awayGoalSilence,
  missingSettingsValue: missingSettingsCompletely.settings.awayGoalSilence,
  invalidTypeValue: invalidTypeAwayGoalSilence.settings.awayGoalSilence,
  explicitFalseSetting: explicitFalse.settings.awayGoalSilence,
  explicitTrueSetting: explicitTrue.settings.awayGoalSilence,
  profileFalseSetting: explicitFalse.matchProfiles?.find((p) => p.id === 'prof-false')?.settings?.awayGoalSilence,
  profileTrueSetting: explicitFalse.matchProfiles?.find((p) => p.id === 'prof-true')?.settings?.awayGoalSilence,
}));
"""
        res = run_ts_script(script)
        self.assertIs(res["defaultSetting"], True)
        self.assertIs(res["legacyValue"], True)
        self.assertIs(res["missingSettingsValue"], True)
        self.assertIs(res["invalidTypeValue"], True)
        self.assertIs(res["explicitFalseSetting"], False)
        self.assertIs(res["explicitTrueSetting"], True)
        self.assertIs(res["profileFalseSetting"], False)
        self.assertIs(res["profileTrueSetting"], True)

    def test_13_sanitize_soundboard_groups_custom_exclusions_and_dedup(self) -> None:
        """Verify sanitizeSoundboardGroups handles custom groups, event-category exclusion, deduplication, fallbacks, and label resolution."""
        script = """
import {
  DEFAULT_SOUNDBOARD_GROUPS,
  PAD_CATEGORY_LABELS,
  getPadCategoryLabel,
} from './src/data/defaults.ts';
import { sanitizeSoundboardGroups } from './src/utils/domain.ts';

const customAndEventMixed = sanitizeSoundboardGroups([
  { id: '  group-intro  ', label: '  Intro & Uppvärmning  ', isBuiltin: false },
  { id: 'goal_home', label: 'Otillåten Mål Hemma' },
  { id: 'goal_away', label: 'Otillåten Mål Borta' },
  { id: 'penalty_home', label: 'Otillåten Utv Hemma' },
  { id: 'penalty_away', label: 'Otillåten Utv Borta' },
  { id: 'group-intro', label: 'Dubblett som ska ignoreras', isBuiltin: false },
  { id: 'hype', label: 'Pepp & Tryck' },
  { id: 'hype', label: 'Dubblett Hype' },
  { id: '', label: 'Tomt ID' },
  { id: 'group-no-label', label: '   ' },
  null,
  'invalid-entry',
]);

const fallbackUsedWhenEmpty = sanitizeSoundboardGroups(
  [
    { id: 'goal_home', label: 'Bara Händelsekategori' },
    { id: '', label: 'Ogiltig' },
  ],
  [
    { id: 'group-custom-fb', label: 'Fallback Grupp', isBuiltin: false },
    { id: 'penalty_away', label: 'Bortfiltrerad Fallback' },
  ],
);

const defaultsUsedWhenBothEmpty = sanitizeSoundboardGroups([], []);

const labelCustom = getPadCategoryLabel('group-intro', customAndEventMixed);
const labelOverriddenBuiltin = getPadCategoryLabel('hype', customAndEventMixed);
const labelDefaultFallback = getPadCategoryLabel('organ', customAndEventMixed);
const labelUnknown = getPadCategoryLabel('unknown-group-id', customAndEventMixed);

console.log(JSON.stringify({
  customAndEventMixed,
  fallbackUsedWhenEmpty,
  defaultsUsedWhenBothEmpty,
  defaultGroups: DEFAULT_SOUNDBOARD_GROUPS,
  hypeDefaultLabel: PAD_CATEGORY_LABELS.hype,
  labelCustom,
  labelOverriddenBuiltin,
  labelDefaultFallback,
  labelUnknown,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(
            res["customAndEventMixed"],
            [
                {"id": "group-intro", "label": "Intro & Uppvärmning", "isBuiltin": False},
                {"id": "hype", "label": "Pepp & Tryck", "isBuiltin": True},
            ],
        )
        self.assertEqual(
            res["fallbackUsedWhenEmpty"],
            [
                {"id": "group-custom-fb", "label": "Fallback Grupp", "isBuiltin": False},
            ],
        )
        self.assertEqual(res["defaultsUsedWhenBothEmpty"], res["defaultGroups"])
        self.assertEqual(res["labelCustom"], "Intro & Uppvärmning")
        self.assertEqual(res["labelOverriddenBuiltin"], "Pepp & Tryck")
        self.assertEqual(res["labelDefaultFallback"], "Orgel / Publikpepp")
        self.assertEqual(res["labelUnknown"], "unknown-group-id")

    def test_14_sanitize_match_config_custom_groups_pads_and_self_healing(self) -> None:
        """Verify sanitizeMatchConfig & sanitizeMatchProfile preserve custom pad categories, exclude event categories, deduplicate, and self-heal unknown pad categories."""
        script = """
import { DEFAULT_SOUNDBOARD_GROUPS, PAD_CATEGORY_LABELS } from './src/data/defaults.ts';
import { sanitizeMatchConfig, sanitizeMatchProfile, sanitizeSoundboardGroups } from './src/utils/domain.ts';

// 1. Direct sanitizeSoundboardGroups self-healing with unknown custom & omitted builtin categories, ignoring event categories and duplicates
const selfHealedDirect = sanitizeSoundboardGroups(
  [
    { id: 'group-intro', label: 'Intro & Uppvärmning', isBuiltin: false },
    { id: 'goal_home', label: 'Bortfiltrerad' },
  ],
  undefined,
  [
    {
      id: 'pad-1',
      label: 'Intro Låt',
      category: 'group-intro',
      color: '#2563eb',
      tracks: [],
    },
    {
      id: 'pad-2',
      label: 'Uppvärmnings-jingle',
      category: 'custom-warmup-pool',
      color: '#059669',
      tracks: [],
    },
    {
      id: 'pad-3',
      label: 'Uppvärmning 2 (samma okända kategori)',
      category: 'custom-warmup-pool',
      color: '#059669',
      tracks: [],
    },
    {
      id: 'pad-4',
      label: 'Orgel utan grupp i rawGroups',
      category: 'organ',
      color: '#d97706',
      tracks: [],
    },
    {
      id: 'pad-event-goal',
      label: 'Mållåt',
      category: 'goal_home',
      color: '#2563eb',
      tracks: [],
    },
    {
      id: 'pad-event-pen-away',
      label: 'Powerplay',
      category: 'penalty_away',
      color: '#dc2626',
      tracks: [],
    },
  ],
);

// 2. Full sanitizeMatchConfig with custom groups, custom pad categories, event-category exclusions, duplicate group IDs, and self-healing pad
const rawConfig = {
  version: 1,
  soundPads: [
    {
      id: 'pad-custom-intro',
      label: 'Entré',
      category: '  group-intro  ',
      color: '#1d4ed8',
      volume: 0.9,
      triggerFlow: null,
      tracks: [
        {
          trackUri: 'spotify:track:4uLU6hMCjMI75M1A2tKUQC',
          title: 'Intro Song',
          artist: 'Arena',
          startTimeMs: 0,
        },
      ],
    },
    {
      id: 'pad-unregistered-custom',
      label: 'Pausquiz',
      category: 'crowd_chant',
      color: '#0ea5e9',
      volume: 1.0,
      triggerFlow: null,
      tracks: [],
    },
    {
      id: 'pad-empty-category',
      label: 'Saknar kategori',
      category: '   ',
      color: '#334155',
      volume: 1.0,
      triggerFlow: null,
      tracks: [],
    },
    {
      id: 'pad-goal-away',
      label: 'Bortamål',
      category: 'goal_away',
      color: '#ea580c',
      volume: 1.0,
      triggerFlow: 'goal_away',
      tracks: [],
    },
    {
      id: 'pad-penalty-home',
      label: 'Boxplay',
      category: 'penalty_home',
      color: '#1d4ed8',
      volume: 1.0,
      triggerFlow: 'penalty_home',
      tracks: [],
    },
  ],
  settings: {
    soundboardGroups: [
      { id: 'group-intro', label: 'Intro & Uppvärmning', isBuiltin: false },
      { id: 'group-intro', label: 'Dubblett Intro', isBuiltin: false },
      { id: 'goal_home', label: 'Får ej synas' },
      { id: 'goal_away', label: 'Får ej synas' },
      { id: 'penalty_home', label: 'Får ej synas' },
      { id: 'penalty_away', label: 'Får ej synas' },
      { id: 'misc', label: 'Övrigt / Paus', isBuiltin: true },
    ],
  },
  matchProfiles: [
    {
      id: 'prof-custom-groups',
      name: 'Profil med egna grupper',
      soundPads: [
        {
          id: 'prof-pad-1',
          label: 'Profil-knapp',
          category: 'group-intro',
          color: '#2563eb',
          tracks: [],
        },
        {
          id: 'prof-pad-healed',
          label: 'Självläkt profilknapp',
          category: 'intermission-show',
          color: '#059669',
          tracks: [],
        },
      ],
      settings: {
        soundboardGroups: [
          { id: 'group-intro', label: 'Intro & Uppvärmning', isBuiltin: false },
          { id: 'penalty_home', label: 'Exkluderas i profil' },
        ],
      },
      updatedAt: '2026-01-01T00:00:00.000Z',
    },
  ],
};

const sanitizedConfig = sanitizeMatchConfig(rawConfig);

// 3. Legacy snapshot without settings.soundboardGroups but with a custom pad category
const legacyWithCustomPad = sanitizeMatchConfig({
  version: 1,
  soundPads: [
    {
      id: 'legacy-custom-pad',
      label: 'Legacy Custom',
      category: 'period-break-mix',
      color: '#475569',
      tracks: [],
    },
  ],
});

const directProfile = sanitizeMatchProfile(rawConfig.matchProfiles[0]);

console.log(JSON.stringify({
  selfHealedDirect,
  sanitizedConfig,
  legacyWithCustomPadGroups: legacyWithCustomPad.settings.soundboardGroups,
  legacyCustomPadCategory: legacyWithCustomPad.soundPads[0].category,
  directProfile,
  defaultGroupsCount: DEFAULT_SOUNDBOARD_GROUPS.length,
  organBuiltinLabel: PAD_CATEGORY_LABELS.organ,
}));
"""
        res = run_ts_script(script)

        self.assertEqual(
            res["selfHealedDirect"],
            [
                {"id": "group-intro", "label": "Intro & Uppvärmning", "isBuiltin": False},
                {"id": "custom-warmup-pool", "label": "Custom Warmup Pool"},
                {"id": "organ", "label": res["organBuiltinLabel"], "isBuiltin": True},
            ],
        )

        cfg = res["sanitizedConfig"]
        pads_by_id = {pad["id"]: pad for pad in cfg["soundPads"]}
        self.assertEqual(pads_by_id["pad-custom-intro"]["category"], "group-intro")
        self.assertEqual(pads_by_id["pad-unregistered-custom"]["category"], "crowd_chant")
        self.assertEqual(pads_by_id["pad-empty-category"]["category"], "misc")
        self.assertEqual(pads_by_id["pad-goal-away"]["category"], "goal_away")
        self.assertEqual(pads_by_id["pad-penalty-home"]["category"], "penalty_home")

        groups = cfg["settings"]["soundboardGroups"]
        self.assertEqual(
            groups,
            [
                {"id": "group-intro", "label": "Intro & Uppvärmning", "isBuiltin": False},
                {"id": "misc", "label": "Övrigt / Paus", "isBuiltin": True},
                {"id": "crowd_chant", "label": "Crowd Chant"},
            ],
        )

        group_ids = [g["id"] for g in groups]
        self.assertEqual(len(group_ids), len(set(group_ids)))
        for event_cat in ("goal_home", "goal_away", "penalty_home", "penalty_away"):
            self.assertNotIn(event_cat, group_ids)

        prof = cfg["matchProfiles"][0]
        self.assertEqual(
            prof["settings"]["soundboardGroups"],
            [
                {"id": "group-intro", "label": "Intro & Uppvärmning", "isBuiltin": False},
                {"id": "intermission-show", "label": "Intermission Show"},
            ],
        )
        self.assertEqual(prof["soundPads"][0]["category"], "group-intro")
        self.assertEqual(prof["soundPads"][1]["category"], "intermission-show")
        self.assertEqual(res["directProfile"], prof)

        legacy_groups = res["legacyWithCustomPadGroups"]
        self.assertEqual(len(legacy_groups), res["defaultGroupsCount"] + 1)
        self.assertEqual(
            legacy_groups[-1],
            {"id": "period-break-mix", "label": "Period Break Mix"},
        )
        self.assertEqual(res["legacyCustomPadCategory"], "period-break-mix")

    def test_15_local_audio_uri_and_filename_parsing(self) -> None:
        """Verify isLocalAudioUri, createLocalAudioUri, tryParseSpotifyUri/parseSpotifyUri, extractSpotifyTrackId(local), and parseLocalAudioFilename."""
        script = """
import {
  createLocalAudioUri,
  extractSpotifyTrackId,
  isLocalAudioUri,
  parseLocalAudioFilename,
  parseSpotifyUri,
  tryParseSpotifyUri,
} from './src/utils/domain.ts';

function expectThrows(fn) {
  try {
    fn();
    return false;
  } catch {
    return true;
  }
}

const generatedA = createLocalAudioUri();
const generatedB = createLocalAudioUri();

const result = {
  isValidSimple: isLocalAudioUri('local:audio:test_1'),
  isValidTrimmed: isLocalAudioUri('  local:audio:goal-horn_01  '),
  isInvalidTooShort: isLocalAudioUri('local:audio:ab'),
  isInvalidSpaces: isLocalAudioUri('local:audio:bad space'),
  isInvalidSpotify: isLocalAudioUri('spotify:track:4uLU6hMCjMI75M1A2tKUQC'),
  isInvalidEmpty: isLocalAudioUri(''),
  createdCustomId: createLocalAudioUri('horn_01'),
  createdAlreadyUri: createLocalAudioUri('local:audio:already_valid'),
  createdSanitized: createLocalAudioUri('Goal Horn! #1'),
  generatedA,
  generatedB,
  generatedAValid: isLocalAudioUri(generatedA),
  generatedBValid: isLocalAudioUri(generatedB),
  tryLocalOk: tryParseSpotifyUri('local:audio:test_1'),
  tryLocalTrimmedOk: tryParseSpotifyUri('  local:audio:horn-99  '),
  tryLocalInvalid: tryParseSpotifyUri('local:audio:x'),
  parseLocalOk: parseSpotifyUri('local:audio:test_1'),
  parseLocalInvalidThrows: expectThrows(() => parseSpotifyUri('local:audio:x')),
  extractLocalNull: extractSpotifyTrackId('local:audio:test_1'),
  extractLocalTrimmedNull: extractSpotifyTrackId('  local:audio:goal_horn_1  '),
  parsedArtistTitle: parseLocalAudioFilename('Zombie Nation - Kernkraft 400.mp3'),
  parsedGoalHorn: parseLocalAudioFilename('Goal_Horn_Sundsvall.wav'),
  parsedWindowsPath: parseLocalAudioFilename('C:\\\\Audio\\\\Arena_DJ - Power_Play.ogg'),
  parsedEnDash: parseLocalAudioFilename('Track – Subtitle.m4a'),
  parsedEmpty: parseLocalAudioFilename(''),
};

console.log(JSON.stringify(result));
"""
        res = run_ts_script(script)

        self.assertTrue(res["isValidSimple"])
        self.assertTrue(res["isValidTrimmed"])
        self.assertFalse(res["isInvalidTooShort"])
        self.assertFalse(res["isInvalidSpaces"])
        self.assertFalse(res["isInvalidSpotify"])
        self.assertFalse(res["isInvalidEmpty"])

        self.assertEqual(res["createdCustomId"], "local:audio:horn_01")
        self.assertEqual(res["createdAlreadyUri"], "local:audio:already_valid")
        self.assertEqual(res["createdSanitized"], "local:audio:Goal-Horn-1")
        self.assertTrue(res["generatedAValid"])
        self.assertTrue(res["generatedBValid"])
        self.assertTrue(res["generatedA"].startswith("local:audio:"))
        self.assertTrue(res["generatedB"].startswith("local:audio:"))

        self.assertEqual(res["tryLocalOk"], {"ok": True, "uri": "local:audio:test_1"})
        self.assertEqual(res["tryLocalTrimmedOk"], {"ok": True, "uri": "local:audio:horn-99"})
        self.assertFalse(res["tryLocalInvalid"]["ok"])
        self.assertEqual(res["parseLocalOk"], "local:audio:test_1")
        self.assertTrue(res["parseLocalInvalidThrows"])

        self.assertIsNone(res["extractLocalNull"])
        self.assertIsNone(res["extractLocalTrimmedNull"])

        self.assertEqual(
            res["parsedArtistTitle"],
            {"title": "Kernkraft 400", "artist": "Zombie Nation"},
        )
        self.assertEqual(
            res["parsedGoalHorn"],
            {"title": "Goal Horn Sundsvall", "artist": "Lokal ljudfil"},
        )
        self.assertEqual(
            res["parsedWindowsPath"],
            {"title": "Power Play", "artist": "Arena DJ"},
        )
        self.assertEqual(
            res["parsedEnDash"],
            {"title": "Subtitle", "artist": "Track"},
        )
        self.assertEqual(
            res["parsedEmpty"],
            {"title": "Lokal ljudfil", "artist": "Lokal ljudfil"},
        )

    def test_16_sanitize_match_config_local_audio_tracks(self) -> None:
        """Verify sanitizeMatchConfig preserves local audio metadata, explicit spotify sourceType, and omits sourceType on legacy/mismatched Spotify tracks."""
        script = """
import { sanitizeMatchConfig } from './src/utils/domain.ts';

const rawConfig = {
  version: 1,
  soundPads: [
    {
      id: 'pad-local-goal',
      label: 'Lokalt Målhorn',
      category: 'goal_home',
      color: '#2563eb',
      volume: 0.95,
      triggerFlow: 'goal_home',
      tracks: [
        {
          trackUri: 'local:audio:horn_01',
          title: 'Goal Horn Sundsvall',
          artist: 'Lokal ljudfil',
          startTimeMs: 1200,
          sourceType: 'local',
          localFileName: 'Goal_Horn_Sundsvall.wav',
          mimeType: 'audio/wav',
        },
        {
          trackUri: 'local:audio:kernkraft_400',
          title: 'Kernkraft 400',
          artist: 'Zombie Nation',
          startTimeMs: 45000,
          sourceType: 'spotify',
          localFileName: 'Zombie Nation - Kernkraft 400.mp3',
          mimeType: 'audio/mpeg',
        },
        {
          trackUri: 'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC',
          title: 'Spotify Legacy Track',
          artist: 'Arena Band',
          startTimeMs: 0,
        },
        {
          trackUri: 'spotify:track:2KH16WveTQWT6KOG9Rg6e2',
          title: 'Spotify Explicit Track',
          artist: 'Survivor',
          startTimeMs: 42000,
          sourceType: 'spotify',
        },
        {
          trackUri: 'spotify:track:5CQ30WqJwcep0pYcV4AMNc',
          title: 'Spotify Mismatched SourceType',
          artist: 'House of Pain',
          startTimeMs: 18000,
          sourceType: 'local',
          localFileName: 'should_not_persist.mp3',
          mimeType: 'audio/mpeg',
        },
      ],
    },
  ],
  matchProfiles: [
    {
      id: 'prof-local-audio',
      name: 'Profil med lokalt ljud',
      soundPads: [
        {
          id: 'prof-pad-local',
          label: 'Profil Lokal Jingle',
          category: 'hype',
          color: '#059669',
          volume: 0.9,
          triggerFlow: null,
          tracks: [
            {
              trackUri: 'local:audio:profile_horn_99',
              title: 'Period Jingle',
              artist: 'Arena Audio',
              startTimeMs: 500,
              sourceType: 'local',
              localFileName: 'Period_Jingle.ogg',
              mimeType: 'audio/ogg',
            },
          ],
        },
      ],
      updatedAt: '2026-11-19T12:00:00.000Z',
    },
  ],
};

const sanitized = sanitizeMatchConfig(rawConfig);
const sanitizedFromEnvelope = sanitizeMatchConfig({ state: rawConfig, version: 1 });

console.log(JSON.stringify({
  sanitized,
  sanitizedFromEnvelope,
}));
"""
        res = run_ts_script(script)
        cfg = res["sanitized"]
        self.assertEqual(res["sanitizedFromEnvelope"], cfg)

        tracks = cfg["soundPads"][0]["tracks"]
        self.assertEqual(len(tracks), 5)

        self.assertEqual(
            tracks[0],
            {
                "trackUri": "local:audio:horn_01",
                "title": "Goal Horn Sundsvall",
                "artist": "Lokal ljudfil",
                "startTimeMs": 1200,
                "sourceType": "local",
                "localFileName": "Goal_Horn_Sundsvall.wav",
                "mimeType": "audio/wav",
            },
        )
        self.assertEqual(
            tracks[1],
            {
                "trackUri": "local:audio:kernkraft_400",
                "title": "Kernkraft 400",
                "artist": "Zombie Nation",
                "startTimeMs": 45000,
                "sourceType": "local",
                "localFileName": "Zombie Nation - Kernkraft 400.mp3",
                "mimeType": "audio/mpeg",
            },
        )
        self.assertEqual(
            tracks[2],
            {
                "trackUri": "spotify:track:4uLU6hMCjMI75M1A2tKUQC",
                "title": "Spotify Legacy Track",
                "artist": "Arena Band",
                "startTimeMs": 0,
            },
        )
        self.assertNotIn("sourceType", tracks[2])
        self.assertEqual(
            tracks[3],
            {
                "trackUri": "spotify:track:2KH16WveTQWT6KOG9Rg6e2",
                "title": "Spotify Explicit Track",
                "artist": "Survivor",
                "startTimeMs": 42000,
                "sourceType": "spotify",
            },
        )
        self.assertEqual(
            tracks[4],
            {
                "trackUri": "spotify:track:5CQ30WqJwcep0pYcV4AMNc",
                "title": "Spotify Mismatched SourceType",
                "artist": "House of Pain",
                "startTimeMs": 18000,
            },
        )
        self.assertNotIn("sourceType", tracks[4])
        self.assertNotIn("localFileName", tracks[4])
        self.assertNotIn("mimeType", tracks[4])

        profile_tracks = cfg["matchProfiles"][0]["soundPads"][0]["tracks"]
        self.assertEqual(
            profile_tracks,
            [
                {
                    "trackUri": "local:audio:profile_horn_99",
                    "title": "Period Jingle",
                    "artist": "Arena Audio",
                    "startTimeMs": 500,
                    "sourceType": "local",
                    "localFileName": "Period_Jingle.ogg",
                    "mimeType": "audio/ogg",
                }
            ],
        )

    def test_17_is_accepted_audio_file_name(self) -> None:
        """Verify isAcceptedAudioFileName accepts all 8 audio extensions case-insensitively and rejects non-audio or hidden files."""
        script = """
import {
  ACCEPTED_AUDIO_EXTENSIONS,
  isAcceptedAudioFileName,
} from './src/utils/domain.ts';

const accepted = {
  mp3Lower: isAcceptedAudioFileName('horn.mp3'),
  wavLower: isAcceptedAudioFileName('goal.wav'),
  oggLower: isAcceptedAudioFileName('chant.ogg'),
  m4aLower: isAcceptedAudioFileName('organ.m4a'),
  flacLower: isAcceptedAudioFileName('anthem.flac'),
  aacLower: isAcceptedAudioFileName('jingle.aac'),
  webmLower: isAcceptedAudioFileName('clip.webm'),
  opusLower: isAcceptedAudioFileName('drop.opus'),
  mp3Upper: isAcceptedAudioFileName('GOAL_HORN.MP3'),
  wavMixed: isAcceptedAudioFileName('PowerPlay.Wav'),
  oggMixed: isAcceptedAudioFileName('Arena_Chant.OgG'),
  m4aTrimmed: isAcceptedAudioFileName('  Organ_Loop.M4a  '),
  flacNestedPosix: isAcceptedAudioFileName('intermission/Anthem.FLAC'),
  aacMixed: isAcceptedAudioFileName('Jingle.AaC'),
  webmMixed: isAcceptedAudioFileName('Clip.WeBm'),
  opusNestedWin: isAcceptedAudioFileName('C:\\\\Media\\\\Sounds\\\\Drop.OPUS'),
};

const rejected = {
  txt: isAcceptedAudioFileName('readme.txt'),
  png: isAcceptedAudioFileName('logo.png'),
  gitkeep: isAcceptedAudioFileName('.gitkeep'),
  dsStore: isAcceptedAudioFileName('.DS_Store'),
  hiddenMp3: isAcceptedAudioFileName('.hidden.mp3'),
  hiddenNestedPosix: isAcceptedAudioFileName('subfolder/.hidden.wav'),
  hiddenNestedWin: isAcceptedAudioFileName('C:\\\\Audio\\\\.secret.ogg'),
  empty: isAcceptedAudioFileName(''),
  whitespace: isAcceptedAudioFileName('   '),
  trailingSlashPosix: isAcceptedAudioFileName('folder/'),
  trailingSlashWin: isAcceptedAudioFileName('folder\\\\'),
  noDotMp3: isAcceptedAudioFileName('mp3'),
  noExtension: isAcceptedAudioFileName('noextension'),
  backupExt: isAcceptedAudioFileName('song.mp3.bak'),
};

console.log(JSON.stringify({
  acceptedExtensions: [...ACCEPTED_AUDIO_EXTENSIONS],
  accepted,
  rejected,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(
            res["acceptedExtensions"],
            [".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".webm", ".opus"],
        )
        for key, val in res["accepted"].items():
            self.assertIs(val, True, f"Expected True for accepted case {key!r}, got {val!r}")
        for key, val in res["rejected"].items():
            self.assertIs(val, False, f"Expected False for rejected case {key!r}, got {val!r}")

    def test_18_infer_audio_mime_type(self) -> None:
        """Verify inferAudioMimeType maps all supported audio extensions (case-insensitive) and returns octet-stream fallback."""
        script = """
import { inferAudioMimeType } from './src/utils/domain.ts';

console.log(JSON.stringify({
  mp3Lower: inferAudioMimeType('speaker.mp3'),
  mp3UpperNested: inferAudioMimeType('archive/SPEAKER.MP3'),
  wavLower: inferAudioMimeType('horn.wav'),
  wavUpper: inferAudioMimeType('HORN.WAV'),
  oggLower: inferAudioMimeType('chant.ogg'),
  oggUpper: inferAudioMimeType('CHANT.OGG'),
  ogaLower: inferAudioMimeType('chant.oga'),
  m4aLower: inferAudioMimeType('organ.m4a'),
  m4aUpper: inferAudioMimeType('ORGAN.M4A'),
  mp4Lower: inferAudioMimeType('clip.mp4'),
  flacLower: inferAudioMimeType('anthem.flac'),
  flacUpper: inferAudioMimeType('ANTHEM.FLAC'),
  aacLower: inferAudioMimeType('jingle.aac'),
  aacUpper: inferAudioMimeType('JINGLE.AAC'),
  webmLower: inferAudioMimeType('stream.webm'),
  webmUpper: inferAudioMimeType('STREAM.WEBM'),
  opusLower: inferAudioMimeType('voice.opus'),
  opusUpper: inferAudioMimeType('VOICE.OPUS'),
  txtFallback: inferAudioMimeType('notes.txt'),
  pngFallback: inferAudioMimeType('cover.png'),
  gitkeepFallback: inferAudioMimeType('.gitkeep'),
  emptyFallback: inferAudioMimeType(''),
  noExtFallback: inferAudioMimeType('audiofile'),
}));
"""
        res = run_ts_script(script)
        expected = {
            "mp3Lower": "audio/mpeg",
            "mp3UpperNested": "audio/mpeg",
            "wavLower": "audio/wav",
            "wavUpper": "audio/wav",
            "oggLower": "audio/ogg",
            "oggUpper": "audio/ogg",
            "ogaLower": "audio/ogg",
            "m4aLower": "audio/mp4",
            "m4aUpper": "audio/mp4",
            "mp4Lower": "audio/mp4",
            "flacLower": "audio/flac",
            "flacUpper": "audio/flac",
            "aacLower": "audio/aac",
            "aacUpper": "audio/aac",
            "webmLower": "audio/webm",
            "webmUpper": "audio/webm",
            "opusLower": "audio/opus",
            "opusUpper": "audio/opus",
            "txtFallback": "application/octet-stream",
            "pngFallback": "application/octet-stream",
            "gitkeepFallback": "application/octet-stream",
            "emptyFallback": "application/octet-stream",
            "noExtFallback": "application/octet-stream",
        }
        for key, mime in expected.items():
            self.assertEqual(res[key], mime, f"MIME mismatch for {key!r}")

    def test_19_build_embedded_media_uri(self) -> None:
        """Verify buildEmbeddedMediaUri produces deterministic, valid local:audio:media-... URIs without collisions."""
        script = """
import {
  buildEmbeddedMediaUri,
  isLocalAudioUri,
  tryParseSpotifyUri,
} from './src/utils/domain.ts';

const realFileA = buildEmbeddedMediaUri('matchva-rd-speaker-kvinna-standard.mp3');
const realFileARepeat = buildEmbeddedMediaUri('matchva-rd-speaker-kvinna-standard.mp3');

const normVariants = [
  buildEmbeddedMediaUri('goals/horn.mp3'),
  buildEmbeddedMediaUri('./goals/horn.mp3'),
  buildEmbeddedMediaUri('/goals/horn.mp3'),
  buildEmbeddedMediaUri('goals\\\\horn.mp3'),
  buildEmbeddedMediaUri('goals//horn.mp3'),
  buildEmbeddedMediaUri('  goals/horn.mp3  '),
];

const emptyFallback = buildEmbeddedMediaUri('');
const whitespaceFallback = buildEmbeddedMediaUri('   ');

const longPrefix = 'very-long-archive-directory-name-exceeding-eighty-characters-to-verify-slug-truncation-001';
const distinctInputs = [
  'horn.mp3',
  'period1/horn.mp3',
  'period2/horn.mp3',
  'period1/sub/horn.mp3',
  'horn.wav',
  'horn.ogg',
  'horn.m4a',
  'horn.flac',
  'horn.aac',
  'horn.webm',
  'horn.opus',
  'goal_horn.mp3',
  'goal-horn.mp3',
  'goal horn.mp3',
  'målhorn.mp3',
  'malhorn.mp3',
  'hörn.wav',
  'horn_sv.wav',
  `${longPrefix}/track-alpha.mp3`,
  `${longPrefix}/track-beta.mp3`,
];

const distinctUris = distinctInputs.map((input) => buildEmbeddedMediaUri(input));
const allUris = [realFileA, emptyFallback, whitespaceFallback, ...normVariants, ...distinctUris];

console.log(JSON.stringify({
  realFileA,
  realFileARepeat,
  normVariants,
  emptyFallback,
  whitespaceFallback,
  distinctUris,
  allValidLocal: allUris.every((uri) => isLocalAudioUri(uri)),
  allStartWithMediaPrefix: allUris.every((uri) => uri.startsWith('local:audio:media-')),
  allPassTryParse: allUris.every((uri) => {
    const parsed = tryParseSpotifyUri(uri);
    return parsed.ok && parsed.uri === uri;
  }),
}));
"""
        res = run_ts_script(script)
        self.assertTrue(res["allValidLocal"])
        self.assertTrue(res["allStartWithMediaPrefix"])
        self.assertTrue(res["allPassTryParse"])

        self.assertEqual(res["realFileA"], res["realFileARepeat"])
        self.assertEqual(res["emptyFallback"], res["whitespaceFallback"])

        for variant in res["normVariants"]:
            self.assertEqual(variant, res["normVariants"][0])

        distinct_uris = res["distinctUris"]
        self.assertEqual(
            len(distinct_uris),
            len(set(distinct_uris)),
            f"URI collision detected in buildEmbeddedMediaUri: {distinct_uris}",
        )

    def test_20_normalize_jersey_and_lookup_player_name(self) -> None:
        """Verify normalizeJerseyNumber and lookupPlayerName ('#12'<->'12', '06'<->'6', '00' vs '0', '12.', 'Nr 6')."""
        script = """
import { lookupPlayerName, normalizeJerseyNumber } from './src/utils/domain.ts';

const normalized = {
  hash12: normalizeJerseyNumber('#12'),
  hashSpace12: normalizeJerseyNumber('# 12'),
  plain12: normalizeJerseyNumber('12'),
  dot12: normalizeJerseyNumber('12.'),
  nr6: normalizeJerseyNumber('Nr 6'),
  nrDot6: normalizeJerseyNumber('nr. 6'),
  no6: normalizeJerseyNumber('No. 6'),
  dash14: normalizeJerseyNumber('# 14 -'),
  zeroZero: normalizeJerseyNumber('00'),
  hashZeroZero: normalizeJerseyNumber('#00'),
  singleZero: normalizeJerseyNumber('0'),
  leadingZeroSix: normalizeJerseyNumber('06'),
  empty: normalizeJerseyNumber(''),
  whitespace: normalizeJerseyNumber('   '),
};

const rosterStandard = {
  '00': 'Oscar Holm (MV)',
  '6': 'Erik Lind',
  '12': 'Kalle Svensson',
  '22': 'Rasmus Karlsson',
};

const rosterZeroOnly = {
  '0': 'Nollan Reserv',
};

const rosterBothZeros = {
  '00': 'Oscar Holm (MV)',
  '0': 'Nollan Reserv',
};

const rosterPrefixedAndPadded = {
  '#12': 'Kalle Prefixed',
  '06': 'Erik Padded',
};

const lookups = {
  hash12OnStd: lookupPlayerName(rosterStandard, '#12'),
  dot12OnStd: lookupPlayerName(rosterStandard, '12.'),
  nr6OnStd: lookupPlayerName(rosterStandard, 'Nr 6'),
  padded06OnStd: lookupPlayerName(rosterStandard, '06'),
  hash06OnStd: lookupPlayerName(rosterStandard, '#06'),
  nr06OnStd: lookupPlayerName(rosterStandard, 'Nr 06'),
  plain12OnPrefixed: lookupPlayerName(rosterPrefixedAndPadded, '12'),
  hash12OnPrefixed: lookupPlayerName(rosterPrefixedAndPadded, '#12'),
  plain6OnPadded: lookupPlayerName(rosterPrefixedAndPadded, '6'),
  hash6OnPadded: lookupPlayerName(rosterPrefixedAndPadded, '#6'),
  nr6OnPadded: lookupPlayerName(rosterPrefixedAndPadded, 'Nr 6'),
  padded06OnPadded: lookupPlayerName(rosterPrefixedAndPadded, '06'),
  zeroZeroOnStd: lookupPlayerName(rosterStandard, '00'),
  hashZeroZeroOnStd: lookupPlayerName(rosterStandard, '#00'),
  singleZeroOnStd: lookupPlayerName(rosterStandard, '0') ?? null,
  hashSingleZeroOnStd: lookupPlayerName(rosterStandard, '#0') ?? null,
  zeroZeroOnZeroOnly: lookupPlayerName(rosterZeroOnly, '00') ?? null,
  singleZeroOnZeroOnly: lookupPlayerName(rosterZeroOnly, '0'),
  zeroZeroOnBoth: lookupPlayerName(rosterBothZeros, '00'),
  singleZeroOnBoth: lookupPlayerName(rosterBothZeros, '0'),
  missingOnStd: lookupPlayerName(rosterStandard, '99') ?? null,
  emptyOnStd: lookupPlayerName(rosterStandard, '   ') ?? null,
  undefinedRoster: lookupPlayerName(undefined, '12') ?? null,
};

console.log(JSON.stringify({ normalized, lookups }));
"""
        res = run_ts_script(script)
        n = res["normalized"]
        self.assertEqual(n["hash12"], "12")
        self.assertEqual(n["hashSpace12"], "12")
        self.assertEqual(n["plain12"], "12")
        self.assertEqual(n["dot12"], "12")
        self.assertEqual(n["nr6"], "6")
        self.assertEqual(n["nrDot6"], "6")
        self.assertEqual(n["no6"], "6")
        self.assertEqual(n["dash14"], "14")
        self.assertEqual(n["zeroZero"], "00")
        self.assertEqual(n["hashZeroZero"], "00")
        self.assertEqual(n["singleZero"], "0")
        self.assertEqual(n["leadingZeroSix"], "06")
        self.assertEqual(n["empty"], "")
        self.assertEqual(n["whitespace"], "")

        lkp = res["lookups"]
        self.assertEqual(lkp["hash12OnStd"], "Kalle Svensson")
        self.assertEqual(lkp["dot12OnStd"], "Kalle Svensson")
        self.assertEqual(lkp["nr6OnStd"], "Erik Lind")
        self.assertEqual(lkp["padded06OnStd"], "Erik Lind")
        self.assertEqual(lkp["hash06OnStd"], "Erik Lind")
        self.assertEqual(lkp["nr06OnStd"], "Erik Lind")
        self.assertEqual(lkp["plain12OnPrefixed"], "Kalle Prefixed")
        self.assertEqual(lkp["hash12OnPrefixed"], "Kalle Prefixed")
        self.assertEqual(lkp["plain6OnPadded"], "Erik Padded")
        self.assertEqual(lkp["hash6OnPadded"], "Erik Padded")
        self.assertEqual(lkp["nr6OnPadded"], "Erik Padded")
        self.assertEqual(lkp["padded06OnPadded"], "Erik Padded")
        self.assertEqual(lkp["zeroZeroOnStd"], "Oscar Holm (MV)")
        self.assertEqual(lkp["hashZeroZeroOnStd"], "Oscar Holm (MV)")
        self.assertIsNone(lkp["singleZeroOnStd"])
        self.assertIsNone(lkp["hashSingleZeroOnStd"])
        self.assertIsNone(lkp["zeroZeroOnZeroOnly"])
        self.assertEqual(lkp["singleZeroOnZeroOnly"], "Nollan Reserv")
        self.assertEqual(lkp["zeroZeroOnBoth"], "Oscar Holm (MV)")
        self.assertEqual(lkp["singleZeroOnBoth"], "Nollan Reserv")
        self.assertIsNone(lkp["missingOnStd"])
        self.assertIsNone(lkp["emptyOnStd"])
        self.assertIsNone(lkp["undefinedRoster"])

    def test_21_parse_roster_text_extended_formats(self) -> None:
        """Verify parseRosterText handles dots, Nr prefix, spaced hashes, suffix #number, and (MV) goalie suffix."""
        script = """
import { parseRosterText } from './src/utils/domain.ts';

const multiLineRoster = parseRosterText([
  '12. Kalle Svensson',
  'Nr 6 Erik Lind',
  '# 14 - Erik Svensson',
  '22 Rasmus Karlsson',
  '00 Oscar Holm (MV)',
].join('\\n'));

const suffixAndZeroRoster = parseRosterText([
  'Kalle Svensson #12',
  '0 Nollan Reserv',
  '00 Oscar Holm (MV)',
].join('\\n'));

console.log(JSON.stringify({
  multiLineRoster,
  suffixAndZeroRoster,
}));
"""
        res = run_ts_script(script)
        self.assertEqual(
            res["multiLineRoster"],
            {
                "12": "Kalle Svensson",
                "6": "Erik Lind",
                "14": "Erik Svensson",
                "22": "Rasmus Karlsson",
                "00": "Oscar Holm (MV)",
            },
        )
        self.assertEqual(
            res["suffixAndZeroRoster"],
            {
                "12": "Kalle Svensson",
                "0": "Nollan Reserv",
                "00": "Oscar Holm (MV)",
            },
        )

    def test_22_generate_scripts_roster_fallback_aliases_and_guaranteed_names(self) -> None:
        """Verify generateGoalScript and generatePenaltyScript roster fallback, alias placeholders, and guaranteed scorer name insertion."""
        script = """
import { DEFAULT_SETTINGS } from './src/data/defaults.ts';
import { generateGoalScript, generatePenaltyScript } from './src/utils/domain.ts';

const roster = {
  '00': 'Oscar Holm (MV)',
  '6': 'Erik Lind',
  '12': 'Kalle Svensson',
  '22': 'Rasmus Karlsson',
};

// 1. Roster fallback with normalized jersey numbers & '00' vs '0' distinction
const goalRosterFallback = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '#12',
  assists: [{ number: '06' }, { number: 'Nr 22' }],
  roster,
});

const goalZeroZeroRoster = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '#00',
  roster,
});

const goalSingleZeroDoesNotMatchDoubleZero = generateGoalScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '0',
  roster,
});

const penaltyRosterFallback = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Tripping',
  duration: '2 minuter',
  playerNumber: 'Nr 6',
  roster,
});

const penaltyExplicitNameOverridesRoster = generatePenaltyScript(DEFAULT_SETTINGS, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Tripping',
  duration: '2 minuter',
  playerNumber: '12',
  playerName: 'Annan Spelare',
  roster,
});

// 2. Alias placeholders ({name}, {playerName}, {number}, {playerNumber}, {scorerNumber}, {scorerName})
const aliasGoalSettings = {
  ...DEFAULT_SETTINGS,
  scriptTemplates: {
    ...DEFAULT_SETTINGS.scriptTemplates,
    goal: 'MÅL! {team} nr {number} {name}!',
    goalWithAssist: 'MÅL! {team} #{playerNumber} ({playerName}) - pass: {assists}.',
  },
};

const goalAliasNoAssist = generateGoalScript(aliasGoalSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '12.',
  roster,
});

const goalAliasWithAssist = generateGoalScript(aliasGoalSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '#12',
  assists: [{ number: '#6' }],
  roster,
});

const goalAliasUnknownSettings = {
  ...DEFAULT_SETTINGS,
  scriptTemplates: {
    ...DEFAULT_SETTINGS.scriptTemplates,
    goal: 'MÅL {team} #{number}, {playerName}!',
  },
};

const goalAliasUnknown = generateGoalScript(goalAliasUnknownSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '99',
  roster,
});

const penaltyAliasSettingsA = {
  ...DEFAULT_SETTINGS,
  scriptTemplates: {
    ...DEFAULT_SETTINGS.scriptTemplates,
    penalty: 'Utvisning {team}: #{playerNumber}, {playerName}, {duration} ({reason}).',
  },
};

const penaltyAliasSettingsB = {
  ...DEFAULT_SETTINGS,
  scriptTemplates: {
    ...DEFAULT_SETTINGS.scriptTemplates,
    penalty: 'Utvisning {team}: #{scorerNumber}, {scorerName}, {duration} ({reason}).',
  },
};

const penaltyAliasPlayer = generatePenaltyScript(penaltyAliasSettingsA, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Tripping',
  duration: '2 minuter',
  playerNumber: '#12',
  roster,
});

const penaltyAliasScorer = generatePenaltyScript(penaltyAliasSettingsB, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Hooking',
  duration: '2 minuter',
  playerNumber: '22.',
  roster,
});

const penaltyAliasUnknown = generatePenaltyScript(penaltyAliasSettingsA, {
  teamName: 'Sundsvall Hockey',
  penaltyLabel: 'Slashing',
  duration: '2 minuter',
  playerNumber: '99',
  roster,
});

// 3. Guaranteed scorer name insertion even when goal templates omit {scorerName}/{name}/{playerName}
const missingScorerNameSettings = {
  ...DEFAULT_SETTINGS,
  scriptTemplates: {
    ...DEFAULT_SETTINGS.scriptTemplates,
    goal: 'Mål för {team}! Målskytt nummer {scorerNumber}.',
    goalWithAssist: 'Mål för {team}! Målskytt nummer {scorerNumber}. Framspelad av {assists}.',
  },
};

const goalMissingPlaceholderRosterNoAssist = generateGoalScript(missingScorerNameSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '#12',
  assists: [],
  roster,
});

const goalMissingPlaceholderRosterWithAssist = generateGoalScript(missingScorerNameSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '#12',
  assists: [{ number: '06' }],
  roster,
});

const goalMissingPlaceholderExplicitName = generateGoalScript(missingScorerNameSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '22',
  scorerName: 'Rasmus Karlsson',
});

const goalMissingPlaceholderUnknownName = generateGoalScript(missingScorerNameSettings, {
  teamName: 'Sundsvall Hockey',
  scorerNumber: '99',
  roster,
});

console.log(JSON.stringify({
  goalRosterFallback,
  goalZeroZeroRoster,
  goalSingleZeroDoesNotMatchDoubleZero,
  penaltyRosterFallback,
  penaltyExplicitNameOverridesRoster,
  goalAliasNoAssist,
  goalAliasWithAssist,
  goalAliasUnknown,
  penaltyAliasPlayer,
  penaltyAliasScorer,
  penaltyAliasUnknown,
  goalMissingPlaceholderRosterNoAssist,
  goalMissingPlaceholderRosterWithAssist,
  goalMissingPlaceholderExplicitName,
  goalMissingPlaceholderUnknownName,
}));
"""
        res = run_ts_script(script)

        self.assertEqual(
            res["goalRosterFallback"],
            "Mål för Sundsvall Hockey! Målskytt nummer 12, Kalle Svensson. Framspelad av nummer 06 Erik Lind och nummer 22 Rasmus Karlsson.",
        )
        self.assertEqual(
            res["goalZeroZeroRoster"],
            "Mål för Sundsvall Hockey! Målskytt nummer 00, Oscar Holm (MV).",
        )
        self.assertEqual(
            res["goalSingleZeroDoesNotMatchDoubleZero"],
            "Mål för Sundsvall Hockey! Målskytt nummer 0.",
        )
        self.assertEqual(
            res["penaltyRosterFallback"],
            "Sundsvall Hockey drar på sig en utvisning genom nummer 6, Erik Lind, 2 minuter för Tripping.",
        )
        self.assertEqual(
            res["penaltyExplicitNameOverridesRoster"],
            "Sundsvall Hockey drar på sig en utvisning genom nummer 12, Annan Spelare, 2 minuter för Tripping.",
        )
        self.assertEqual(
            res["goalAliasNoAssist"],
            "MÅL! Sundsvall Hockey nr 12 Kalle Svensson!",
        )
        self.assertEqual(
            res["goalAliasWithAssist"],
            "MÅL! Sundsvall Hockey #12 (Kalle Svensson) - pass: nummer 6 Erik Lind.",
        )
        self.assertEqual(
            res["goalAliasUnknown"],
            "MÅL Sundsvall Hockey #99!",
        )
        self.assertEqual(
            res["penaltyAliasPlayer"],
            "Utvisning Sundsvall Hockey: #12, Kalle Svensson, 2 minuter (Tripping).",
        )
        self.assertEqual(
            res["penaltyAliasScorer"],
            "Utvisning Sundsvall Hockey: #22, Rasmus Karlsson, 2 minuter (Hooking).",
        )
        self.assertEqual(
            res["penaltyAliasUnknown"],
            "Utvisning Sundsvall Hockey: #99, 2 minuter (Slashing).",
        )
        self.assertEqual(
            res["goalMissingPlaceholderRosterNoAssist"],
            "Mål för Sundsvall Hockey! Målskytt nummer 12, Kalle Svensson.",
        )
        self.assertEqual(
            res["goalMissingPlaceholderRosterWithAssist"],
            "Mål för Sundsvall Hockey! Målskytt nummer 12, Kalle Svensson. Framspelad av nummer 06 Erik Lind.",
        )
        self.assertEqual(
            res["goalMissingPlaceholderExplicitName"],
            "Mål för Sundsvall Hockey! Målskytt nummer 22, Rasmus Karlsson.",
        )
        self.assertEqual(
            res["goalMissingPlaceholderUnknownName"],
            "Mål för Sundsvall Hockey! Målskytt nummer 99.",
        )

        for key, text in res.items():
            self.assertNotIn("{", text, f"Unreplaced placeholder in {key}: {text}")
            self.assertNotIn("}", text, f"Unreplaced placeholder in {key}: {text}")

    def test_23_crossfade_settings_sanitize_match_config_and_profile(self) -> None:
        """Verify crossfadeEnabled and crossfadeDurationMs defaults, [0, 5000] clamping, and explicit false/custom preservation in sanitizeMatchConfig & sanitizeMatchProfile."""
        script = """
import { DEFAULT_MATCH_PROFILES, DEFAULT_SETTINGS, DEFAULT_SOUND_PADS } from './src/data/defaults.ts';
import { sanitizeMatchConfig, sanitizeMatchProfile } from './src/utils/domain.ts';

// 1. Legacy configurations missing crossfadeEnabled / crossfadeDurationMs
const missingSettingsCompletely = sanitizeMatchConfig({
  version: 1,
});

const legacyWithoutCrossfade = sanitizeMatchConfig({
  version: 1,
  settings: {
    duckVolume: 0.25,
    fadeOutDurationMs: 500,
  },
});

const invalidTypesConfig = sanitizeMatchConfig({
  version: 1,
  settings: {
    crossfadeEnabled: 'false',
    crossfadeDurationMs: 'not-a-number',
  },
});

// 2. Clamping [0, 5000] and rounding in sanitizeMatchConfig
const clampedBelowConfig = sanitizeMatchConfig({
  version: 1,
  settings: {
    crossfadeEnabled: true,
    crossfadeDurationMs: -50,
  },
});

const clampedAboveConfig = sanitizeMatchConfig({
  version: 1,
  settings: {
    crossfadeEnabled: true,
    crossfadeDurationMs: 9999,
  },
});

const explicitZeroConfig = sanitizeMatchConfig({
  version: 1,
  settings: {
    crossfadeEnabled: true,
    crossfadeDurationMs: 0,
  },
});

const explicitMaxConfig = sanitizeMatchConfig({
  version: 1,
  settings: {
    crossfadeEnabled: true,
    crossfadeDurationMs: 5000,
  },
});

// 3. Explicit false and custom duration (600ms) preserved across config + Zustand envelope
const explicitFalseCustomRaw = {
  version: 1,
  settings: {
    crossfadeEnabled: false,
    crossfadeDurationMs: 600,
  },
  matchProfiles: [
    {
      id: 'prof-crossfade-false',
      name: 'Crossfade AV 600ms',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        crossfadeEnabled: false,
        crossfadeDurationMs: 600,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
    {
      id: 'prof-crossfade-clamped-low',
      name: 'Crossfade Klampad Låg',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        crossfadeEnabled: true,
        crossfadeDurationMs: -50,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
    {
      id: 'prof-crossfade-clamped-high',
      name: 'Crossfade Klampad Hög',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        crossfadeEnabled: true,
        crossfadeDurationMs: 9999,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
    {
      id: 'prof-legacy-no-crossfade',
      name: 'Äldre Profil',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        duckVolume: 0.3,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
  ],
};

const explicitFalseCustomConfig = sanitizeMatchConfig(explicitFalseCustomRaw);
const explicitFalseCustomEnvelope = sanitizeMatchConfig({ state: explicitFalseCustomRaw, version: 1 });

// 4. Direct sanitizeMatchProfile checks
const directProfileFalseCustom = sanitizeMatchProfile({
  id: 'direct-false',
  name: 'Direkt Profil',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    crossfadeEnabled: false,
    crossfadeDurationMs: 600,
  },
});

const directProfileClampedLow = sanitizeMatchProfile({
  id: 'direct-low',
  name: 'Direkt Låg',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    crossfadeDurationMs: -50,
  },
});

const directProfileClampedHigh = sanitizeMatchProfile({
  id: 'direct-high',
  name: 'Direkt Hög',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    crossfadeDurationMs: 9999,
  },
});

const directProfileZero = sanitizeMatchProfile({
  id: 'direct-zero',
  name: 'Direkt Noll',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    crossfadeEnabled: true,
    crossfadeDurationMs: 0,
  },
});

const directProfileInvalidDuration = sanitizeMatchProfile({
  id: 'direct-invalid-dur',
  name: 'Direkt Ogiltig Tid',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    crossfadeEnabled: 'false',
    crossfadeDurationMs: 'invalid',
  },
});

const directProfileLegacyMissing = sanitizeMatchProfile({
  id: 'direct-legacy-missing',
  name: 'Direkt Äldre',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    duckVolume: 0.25,
  },
});

console.log(JSON.stringify({
  defaultCrossfadeEnabled: DEFAULT_SETTINGS.crossfadeEnabled,
  defaultCrossfadeDurationMs: DEFAULT_SETTINGS.crossfadeDurationMs,
  defaultProfilesCrossfade: DEFAULT_MATCH_PROFILES.map((p) => ({
    id: p.id,
    crossfadeEnabled: p.settings?.crossfadeEnabled,
    crossfadeDurationMs: p.settings?.crossfadeDurationMs,
  })),
  missingSettingsCompletely: {
    crossfadeEnabled: missingSettingsCompletely.settings.crossfadeEnabled,
    crossfadeDurationMs: missingSettingsCompletely.settings.crossfadeDurationMs,
    profileCount: missingSettingsCompletely.matchProfiles?.length ?? 0,
    firstProfileCrossfadeEnabled: missingSettingsCompletely.matchProfiles?.[0]?.settings?.crossfadeEnabled,
    firstProfileCrossfadeDurationMs: missingSettingsCompletely.matchProfiles?.[0]?.settings?.crossfadeDurationMs,
  },
  legacyWithoutCrossfade: {
    crossfadeEnabled: legacyWithoutCrossfade.settings.crossfadeEnabled,
    crossfadeDurationMs: legacyWithoutCrossfade.settings.crossfadeDurationMs,
  },
  invalidTypesConfig: {
    crossfadeEnabled: invalidTypesConfig.settings.crossfadeEnabled,
    crossfadeDurationMs: invalidTypesConfig.settings.crossfadeDurationMs,
  },
  clampedBelowConfig: clampedBelowConfig.settings.crossfadeDurationMs,
  clampedAboveConfig: clampedAboveConfig.settings.crossfadeDurationMs,
  explicitZeroConfig: explicitZeroConfig.settings.crossfadeDurationMs,
  explicitMaxConfig: explicitMaxConfig.settings.crossfadeDurationMs,
  explicitFalseCustomConfig: {
    settingsEnabled: explicitFalseCustomConfig.settings.crossfadeEnabled,
    settingsDuration: explicitFalseCustomConfig.settings.crossfadeDurationMs,
    profiles: explicitFalseCustomConfig.matchProfiles?.map((p) => ({
      id: p.id,
      crossfadeEnabled: p.settings?.crossfadeEnabled ?? null,
      crossfadeDurationMs: p.settings?.crossfadeDurationMs ?? null,
    })),
  },
  envelopeMatchesConfig:
    JSON.stringify(explicitFalseCustomEnvelope) === JSON.stringify(explicitFalseCustomConfig),
  directProfileFalseCustom: directProfileFalseCustom?.settings ?? null,
  directProfileClampedLow: directProfileClampedLow?.settings ?? null,
  directProfileClampedHigh: directProfileClampedHigh?.settings ?? null,
  directProfileZero: directProfileZero?.settings ?? null,
  directProfileInvalidDuration: directProfileInvalidDuration?.settings ?? null,
  directProfileLegacyMissing: directProfileLegacyMissing?.settings ?? null,
}));
"""
        res = run_ts_script(script)

        self.assertIs(res["defaultCrossfadeEnabled"], True)
        self.assertEqual(res["defaultCrossfadeDurationMs"], 350)

        self.assertGreaterEqual(len(res["defaultProfilesCrossfade"]), 2)
        for prof in res["defaultProfilesCrossfade"]:
            self.assertIs(prof["crossfadeEnabled"], True)
            self.assertEqual(prof["crossfadeDurationMs"], 350)

        self.assertIs(res["missingSettingsCompletely"]["crossfadeEnabled"], True)
        self.assertEqual(res["missingSettingsCompletely"]["crossfadeDurationMs"], 350)
        self.assertGreaterEqual(res["missingSettingsCompletely"]["profileCount"], 2)
        self.assertIs(res["missingSettingsCompletely"]["firstProfileCrossfadeEnabled"], True)
        self.assertEqual(res["missingSettingsCompletely"]["firstProfileCrossfadeDurationMs"], 350)

        self.assertIs(res["legacyWithoutCrossfade"]["crossfadeEnabled"], True)
        self.assertEqual(res["legacyWithoutCrossfade"]["crossfadeDurationMs"], 350)

        self.assertIs(res["invalidTypesConfig"]["crossfadeEnabled"], True)
        self.assertEqual(res["invalidTypesConfig"]["crossfadeDurationMs"], 350)

        self.assertEqual(res["clampedBelowConfig"], 0)
        self.assertEqual(res["clampedAboveConfig"], 5000)
        self.assertEqual(res["explicitZeroConfig"], 0)
        self.assertEqual(res["explicitMaxConfig"], 5000)

        cfg_res = res["explicitFalseCustomConfig"]
        self.assertIs(cfg_res["settingsEnabled"], False)
        self.assertEqual(cfg_res["settingsDuration"], 600)
        self.assertTrue(res["envelopeMatchesConfig"])

        profiles_by_id = {p["id"]: p for p in cfg_res["profiles"]}
        self.assertIs(profiles_by_id["prof-crossfade-false"]["crossfadeEnabled"], False)
        self.assertEqual(profiles_by_id["prof-crossfade-false"]["crossfadeDurationMs"], 600)
        self.assertIs(profiles_by_id["prof-crossfade-clamped-low"]["crossfadeEnabled"], True)
        self.assertEqual(profiles_by_id["prof-crossfade-clamped-low"]["crossfadeDurationMs"], 0)
        self.assertIs(profiles_by_id["prof-crossfade-clamped-high"]["crossfadeEnabled"], True)
        self.assertEqual(profiles_by_id["prof-crossfade-clamped-high"]["crossfadeDurationMs"], 5000)
        self.assertIsNone(profiles_by_id["prof-legacy-no-crossfade"]["crossfadeEnabled"])
        self.assertIsNone(profiles_by_id["prof-legacy-no-crossfade"]["crossfadeDurationMs"])

        self.assertEqual(
            res["directProfileFalseCustom"],
            {"crossfadeEnabled": False, "crossfadeDurationMs": 600},
        )
        self.assertEqual(res["directProfileClampedLow"], {"crossfadeDurationMs": 0})
        self.assertEqual(res["directProfileClampedHigh"], {"crossfadeDurationMs": 5000})
        self.assertEqual(
            res["directProfileZero"],
            {"crossfadeEnabled": True, "crossfadeDurationMs": 0},
        )
        self.assertEqual(res["directProfileInvalidDuration"], {"crossfadeDurationMs": 350})
        self.assertEqual(res["directProfileLegacyMissing"], {"duckVolume": 0.25})

    def test_24_piper_voice_ids_and_length_scale(self) -> None:
        """Verify PIPER_VOICE_IDS, isValidPiperVoiceId, isValidTtsEngine, and calculatePiperLengthScale."""
        script = """
import {
  PIPER_VOICE_IDS,
  calculatePiperLengthScale,
  isValidPiperVoiceId,
  isValidTtsEngine,
} from './src/utils/domain.ts';

const voiceChecks = {
  nst: isValidPiperVoiceId('sv_SE-nst-medium'),
  lisa: isValidPiperVoiceId('sv_SE-lisa-medium'),
  alma: isValidPiperVoiceId('sv_SE-alma-medium'),
  traversalUnix: isValidPiperVoiceId('../etc/passwd'),
  traversalWin: isValidPiperVoiceId('..\\\\..\\\\windows\\\\system32'),
  traversalNested: isValidPiperVoiceId('sv_SE-nst-medium/../sv_SE-lisa-medium'),
  withExt: isValidPiperVoiceId('sv_SE-nst-medium.onnx'),
  withWhitespace: isValidPiperVoiceId(' sv_SE-nst-medium '),
  empty: isValidPiperVoiceId(''),
  spaces: isValidPiperVoiceId('   '),
  otherLocale: isValidPiperVoiceId('en_US'),
  unknownQuality: isValidPiperVoiceId('sv_SE-nst-high'),
  nullVal: isValidPiperVoiceId(null),
  undefinedVal: isValidPiperVoiceId(undefined),
  numVal: isValidPiperVoiceId(123),
};

const engineChecks = {
  piper: isValidTtsEngine('piper'),
  webspeech: isValidTtsEngine('webspeech'),
  invalidStr: isValidTtsEngine('elevenlabs'),
  empty: isValidTtsEngine(''),
  nullVal: isValidTtsEngine(null),
  undefinedVal: isValidTtsEngine(undefined),
};

const lengthScales = {
  rate1_0: calculatePiperLengthScale(1.0),
  rate1_25: calculatePiperLengthScale(1.25),
  rate0_5: calculatePiperLengthScale(0.5),
  rate2_0: calculatePiperLengthScale(2.0),
  rate1_5: calculatePiperLengthScale(1.5),
  rate0_75: calculatePiperLengthScale(0.75),
  clampLow0_1: calculatePiperLengthScale(0.1),
  clampLowTiny: calculatePiperLengthScale(0.001),
  clampHigh5_0: calculatePiperLengthScale(5.0),
  clampHigh99: calculatePiperLengthScale(99),
  zero: calculatePiperLengthScale(0),
  negZero: calculatePiperLengthScale(-0),
  negative: calculatePiperLengthScale(-1.5),
  nanVal: calculatePiperLengthScale(Number.NaN),
  posInf: calculatePiperLengthScale(Number.POSITIVE_INFINITY),
  negInf: calculatePiperLengthScale(Number.NEGATIVE_INFINITY),
  stringVal: calculatePiperLengthScale('1.25'),
  undefinedVal: calculatePiperLengthScale(undefined),
};

console.log(JSON.stringify({
  PIPER_VOICE_IDS: [...PIPER_VOICE_IDS],
  voiceChecks,
  engineChecks,
  lengthScales,
}));
"""
        res = run_ts_script(script)

        self.assertEqual(
            res["PIPER_VOICE_IDS"],
            ["sv_SE-nst-medium", "sv_SE-lisa-medium", "sv_SE-alma-medium"],
        )

        vc = res["voiceChecks"]
        self.assertIs(vc["nst"], True)
        self.assertIs(vc["lisa"], True)
        self.assertIs(vc["alma"], True)
        for invalid_key in (
            "traversalUnix",
            "traversalWin",
            "traversalNested",
            "withExt",
            "withWhitespace",
            "empty",
            "spaces",
            "otherLocale",
            "unknownQuality",
            "nullVal",
            "undefinedVal",
            "numVal",
        ):
            self.assertIs(vc[invalid_key], False, f"Expected {invalid_key} to be rejected")

        ec = res["engineChecks"]
        self.assertIs(ec["piper"], True)
        self.assertIs(ec["webspeech"], True)
        for invalid_key in ("invalidStr", "empty", "nullVal", "undefinedVal"):
            self.assertIs(ec[invalid_key], False, f"Expected engine {invalid_key} to be rejected")

        ls = res["lengthScales"]
        self.assertEqual(ls["rate1_0"], 1.0)
        self.assertEqual(ls["rate1_25"], 0.8)
        self.assertEqual(ls["rate0_5"], 2.0)
        self.assertEqual(ls["rate2_0"], 0.5)
        self.assertEqual(ls["rate1_5"], 0.667)
        self.assertEqual(ls["rate0_75"], 1.333)
        self.assertEqual(ls["clampLow0_1"], 2.0)
        self.assertEqual(ls["clampLowTiny"], 2.0)
        self.assertEqual(ls["clampHigh5_0"], 0.5)
        self.assertEqual(ls["clampHigh99"], 0.5)
        self.assertEqual(ls["zero"], 1.0)
        self.assertEqual(ls["negZero"], 1.0)
        self.assertEqual(ls["negative"], 1.0)
        self.assertEqual(ls["nanVal"], 1.0)
        self.assertEqual(ls["posInf"], 1.0)
        self.assertEqual(ls["negInf"], 1.0)
        self.assertEqual(ls["stringVal"], 1.0)
        self.assertEqual(ls["undefinedVal"], 1.0)

    def test_25_tts_settings_sanitize_match_config_and_profile(self) -> None:
        """Verify backward compatibility and clamping of tts* settings in sanitizeSettings (via sanitizeMatchConfig) and sanitizeMatchProfile."""
        script = """
import {
  DEFAULT_MATCH_PROFILES,
  DEFAULT_SETTINGS,
  DEFAULT_SOUND_PADS,
  DEFAULT_TEAMS,
} from './src/data/defaults.ts';
import { sanitizeMatchConfig, sanitizeMatchProfile } from './src/utils/domain.ts';

function pickTtsSettings(s) {
  if (!s) return null;
  return {
    ttsEnabled: s.ttsEnabled,
    ttsEngine: s.ttsEngine,
    ttsVoiceId: s.ttsVoiceId,
    ttsRate: s.ttsRate,
    ttsVolume: s.ttsVolume,
    ttsAutoRead: s.ttsAutoRead,
    ttsRestoreMusicAfter: s.ttsRestoreMusicAfter,
  };
}

// 1. Missing settings completely & legacy settings lacking tts* fields
const missingSettingsCompletely = sanitizeMatchConfig({ version: 1 });
const legacyWithoutTts = sanitizeMatchConfig({
  version: 1,
  settings: {
    duckVolume: 0.3,
    fadeOutDurationMs: 450,
  },
});

// 2. Custom fallback preservation when raw settings is missing or lacks tts* fields
const customFallbackSnapshot = {
  version: 1,
  teams: DEFAULT_TEAMS,
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ...DEFAULT_SETTINGS,
    ttsEnabled: false,
    ttsEngine: 'webspeech',
    ttsVoiceId: 'sv_SE-lisa-medium',
    ttsRate: 1.4,
    ttsVolume: 0.7,
    ttsAutoRead: true,
    ttsRestoreMusicAfter: false,
  },
};
const nonObjectSettingsWithCustomFallback = sanitizeMatchConfig(
  { version: 1, settings: null },
  customFallbackSnapshot,
);
const legacyMissingTtsWithCustomFallback = sanitizeMatchConfig(
  { version: 1, settings: { duckVolume: 0.15 } },
  customFallbackSnapshot,
);

// 3. Invalid & out-of-range tts* fields in sanitizeMatchConfig (exercises sanitizeSettings)
const invalidAndOutOfRangeLow = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsEnabled: 'yes',
    ttsEngine: 'elevenlabs',
    ttsVoiceId: '../etc/passwd',
    ttsRate: 0.1,
    ttsVolume: -0.4,
    ttsAutoRead: 'true',
    ttsRestoreMusicAfter: 0,
  },
});

const outOfRangeHighAndTrimmed = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsEnabled: false,
    ttsEngine: 'webspeech',
    ttsVoiceId: '  sv_SE-lisa-medium  ',
    ttsRate: 5.0,
    ttsVolume: 2.5,
    ttsAutoRead: true,
    ttsRestoreMusicAfter: false,
  },
});

const nanAndNumericStrings = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsVoiceId: 'en_US',
    ttsRate: 'not-a-number',
    ttsVolume: '0.65',
  },
});

const numericStringRateAndZeroVol = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsRate: '1.35',
    ttsVolume: 0,
  },
});

// 4. Custom valid values preserved across config & Zustand persist envelope
const validCustomRaw = {
  version: 1,
  settings: {
    ttsEnabled: false,
    ttsEngine: 'webspeech',
    ttsVoiceId: 'sv_SE-lisa-medium',
    ttsRate: 1.25,
    ttsVolume: 0.75,
    ttsAutoRead: true,
    ttsRestoreMusicAfter: false,
  },
  matchProfiles: [
    {
      id: 'prof-tts-custom',
      name: 'TTS Custom Profil',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        ttsEnabled: false,
        ttsEngine: 'webspeech',
        ttsVoiceId: 'sv_SE-lisa-medium',
        ttsRate: 1.5,
        ttsVolume: 0.8,
        ttsAutoRead: true,
        ttsRestoreMusicAfter: false,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
    {
      id: 'prof-tts-legacy',
      name: 'Äldre Profil utan TTS',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        duckVolume: 0.25,
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
    {
      id: 'prof-tts-invalid',
      name: 'Profil med Ogiltig TTS',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        ttsEnabled: 'invalid',
        ttsEngine: 'bogus',
        ttsVoiceId: '../etc/shadow',
        ttsRate: 0.1,
        ttsVolume: 3.0,
        ttsAutoRead: 1,
        ttsRestoreMusicAfter: 'no',
      },
      updatedAt: '2026-11-19T00:00:00.000Z',
    },
  ],
};

const validCustomConfig = sanitizeMatchConfig(validCustomRaw);
const validCustomEnvelope = sanitizeMatchConfig({ state: validCustomRaw, version: 1 });

// 5. Direct sanitizeMatchProfile checks
const directProfileLegacy = sanitizeMatchProfile({
  id: 'direct-legacy',
  name: 'Direkt Äldre',
  soundPads: DEFAULT_SOUND_PADS,
  settings: { duckVolume: 0.25 },
});

const directProfileCustom = sanitizeMatchProfile({
  id: 'direct-custom',
  name: 'Direkt Custom',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsEnabled: false,
    ttsEngine: 'webspeech',
    ttsVoiceId: '  sv_SE-lisa-medium ',
    ttsRate: 1.75,
    ttsVolume: 0.4,
    ttsAutoRead: true,
    ttsRestoreMusicAfter: false,
  },
});

const directProfileInvalidLow = sanitizeMatchProfile({
  id: 'direct-invalid-low',
  name: 'Direkt Ogiltig Låg',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsEnabled: 'false',
    ttsEngine: 'azure',
    ttsVoiceId: '../etc/passwd',
    ttsRate: 0.2,
    ttsVolume: -0.5,
    ttsAutoRead: 'yes',
    ttsRestoreMusicAfter: 'no',
  },
});

const directProfileInvalidHighAndNaN = sanitizeMatchProfile({
  id: 'direct-invalid-high',
  name: 'Direkt Ogiltig Hög',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsRate: 9.0,
    ttsVolume: 4.5,
  },
});

const directProfileNaN = sanitizeMatchProfile({
  id: 'direct-nan',
  name: 'Direkt NaN',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsRate: 'abc',
    ttsVolume: 'xyz',
  },
});

console.log(JSON.stringify({
  defaultSettingsTts: pickTtsSettings(DEFAULT_SETTINGS),
  defaultProfilesTts: DEFAULT_MATCH_PROFILES.map((p) => ({
    id: p.id,
    ...pickTtsSettings(p.settings),
  })),
  missingSettingsCompletely: pickTtsSettings(missingSettingsCompletely.settings),
  legacyWithoutTts: {
    duckVolume: legacyWithoutTts.settings.duckVolume,
    ...pickTtsSettings(legacyWithoutTts.settings),
  },
  nonObjectSettingsWithCustomFallback: pickTtsSettings(
    nonObjectSettingsWithCustomFallback.settings,
  ),
  legacyMissingTtsWithCustomFallback: {
    duckVolume: legacyMissingTtsWithCustomFallback.settings.duckVolume,
    ...pickTtsSettings(legacyMissingTtsWithCustomFallback.settings),
  },
  invalidAndOutOfRangeLow: pickTtsSettings(invalidAndOutOfRangeLow.settings),
  outOfRangeHighAndTrimmed: pickTtsSettings(outOfRangeHighAndTrimmed.settings),
  nanAndNumericStrings: pickTtsSettings(nanAndNumericStrings.settings),
  numericStringRateAndZeroVol: pickTtsSettings(numericStringRateAndZeroVol.settings),
  validCustomConfig: {
    settings: pickTtsSettings(validCustomConfig.settings),
    profiles: validCustomConfig.matchProfiles?.map((p) => ({
      id: p.id,
      settings: p.settings ?? null,
    })),
  },
  envelopeMatchesConfig:
    JSON.stringify(validCustomEnvelope) === JSON.stringify(validCustomConfig),
  directProfileLegacy: directProfileLegacy?.settings ?? null,
  directProfileCustom: directProfileCustom?.settings ?? null,
  directProfileInvalidLow: directProfileInvalidLow?.settings ?? null,
  directProfileInvalidHighAndNaN: directProfileInvalidHighAndNaN?.settings ?? null,
  directProfileNaN: directProfileNaN?.settings ?? null,
}));
"""
        res = run_ts_script(script)

        expected_defaults = {
            "ttsEnabled": True,
            "ttsEngine": "piper",
            "ttsVoiceId": "sv_SE-nst-medium",
            "ttsRate": 1.0,
            "ttsVolume": 1.0,
            "ttsAutoRead": False,
            "ttsRestoreMusicAfter": True,
        }
        self.assertEqual(res["defaultSettingsTts"], expected_defaults)

        self.assertGreaterEqual(len(res["defaultProfilesTts"]), 2)
        for prof in res["defaultProfilesTts"]:
            self.assertEqual(
                {k: prof[k] for k in expected_defaults},
                expected_defaults,
            )

        self.assertEqual(res["missingSettingsCompletely"], expected_defaults)
        self.assertEqual(
            res["legacyWithoutTts"],
            {"duckVolume": 0.3, **expected_defaults},
        )

        expected_custom_fallback = {
            "ttsEnabled": False,
            "ttsEngine": "webspeech",
            "ttsVoiceId": "sv_SE-lisa-medium",
            "ttsRate": 1.4,
            "ttsVolume": 0.7,
            "ttsAutoRead": True,
            "ttsRestoreMusicAfter": False,
        }
        self.assertEqual(res["nonObjectSettingsWithCustomFallback"], expected_custom_fallback)
        self.assertEqual(
            res["legacyMissingTtsWithCustomFallback"],
            {"duckVolume": 0.15, **expected_custom_fallback},
        )

        self.assertEqual(
            res["invalidAndOutOfRangeLow"],
            {
                "ttsEnabled": True,
                "ttsEngine": "piper",
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsRate": 0.5,
                "ttsVolume": 0.0,
                "ttsAutoRead": False,
                "ttsRestoreMusicAfter": True,
            },
        )
        self.assertEqual(
            res["outOfRangeHighAndTrimmed"],
            {
                "ttsEnabled": False,
                "ttsEngine": "webspeech",
                "ttsVoiceId": "sv_SE-lisa-medium",
                "ttsRate": 2.0,
                "ttsVolume": 1.0,
                "ttsAutoRead": True,
                "ttsRestoreMusicAfter": False,
            },
        )
        self.assertEqual(
            res["nanAndNumericStrings"],
            {
                "ttsEnabled": True,
                "ttsEngine": "piper",
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsRate": 1.0,
                "ttsVolume": 0.65,
                "ttsAutoRead": False,
                "ttsRestoreMusicAfter": True,
            },
        )
        self.assertEqual(
            res["numericStringRateAndZeroVol"],
            {
                "ttsEnabled": True,
                "ttsEngine": "piper",
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsRate": 1.35,
                "ttsVolume": 0.0,
                "ttsAutoRead": False,
                "ttsRestoreMusicAfter": True,
            },
        )

        cfg = res["validCustomConfig"]
        self.assertEqual(
            cfg["settings"],
            {
                "ttsEnabled": False,
                "ttsEngine": "webspeech",
                "ttsVoiceId": "sv_SE-lisa-medium",
                "ttsRate": 1.25,
                "ttsVolume": 0.75,
                "ttsAutoRead": True,
                "ttsRestoreMusicAfter": False,
            },
        )
        self.assertTrue(res["envelopeMatchesConfig"])

        profiles_by_id = {p["id"]: p["settings"] for p in cfg["profiles"]}
        self.assertEqual(
            profiles_by_id["prof-tts-custom"],
            {
                "ttsEnabled": False,
                "ttsEngine": "webspeech",
                "ttsVoiceId": "sv_SE-lisa-medium",
                "ttsRate": 1.5,
                "ttsVolume": 0.8,
                "ttsAutoRead": True,
                "ttsRestoreMusicAfter": False,
            },
        )
        self.assertEqual(profiles_by_id["prof-tts-legacy"], {"duckVolume": 0.25})
        self.assertEqual(
            profiles_by_id["prof-tts-invalid"],
            {
                "ttsEngine": "piper",
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsRate": 0.5,
                "ttsVolume": 1.0,
            },
        )

        self.assertEqual(res["directProfileLegacy"], {"duckVolume": 0.25})
        self.assertEqual(
            res["directProfileCustom"],
            {
                "ttsEnabled": False,
                "ttsEngine": "webspeech",
                "ttsVoiceId": "sv_SE-lisa-medium",
                "ttsRate": 1.75,
                "ttsVolume": 0.4,
                "ttsAutoRead": True,
                "ttsRestoreMusicAfter": False,
            },
        )
        self.assertEqual(
            res["directProfileInvalidLow"],
            {
                "ttsEngine": "piper",
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsRate": 0.5,
                "ttsVolume": 0.0,
            },
        )
        self.assertEqual(
            res["directProfileInvalidHighAndNaN"],
            {
                "ttsRate": 2.0,
                "ttsVolume": 1.0,
            },
        )
        self.assertEqual(
            res["directProfileNaN"],
            {
                "ttsRate": 1.0,
                "ttsVolume": 1.0,
            },
        )

    def test_26_piper_alma_and_tts_audio_profiles(self) -> None:
        """Verify PIPER_VOICE_IDS includes sv_SE-alma-medium (3 Swedish voices), isValidTtsAudioProfile, and labels."""
        script = """
import {
  PIPER_VOICE_IDS,
  TTS_AUDIO_PROFILES,
  getPiperVoiceShortLabel,
  getTtsAudioProfileLabel,
  isValidPiperVoiceId,
  isValidTtsAudioProfile,
} from './src/utils/domain.ts';

console.log(JSON.stringify({
  voices: [...PIPER_VOICE_IDS],
  almaValid: isValidPiperVoiceId('sv_SE-alma-medium'),
  profiles: [...TTS_AUDIO_PROFILES],
  profileChecks: {
    studio: isValidTtsAudioProfile('studio'),
    booth: isValidTtsAudioProfile('booth'),
    arena_pa: isValidTtsAudioProfile('arena_pa'),
    arena: isValidTtsAudioProfile('arena'),
    upper: isValidTtsAudioProfile('STUDIO'),
    padded: isValidTtsAudioProfile(' arena_pa '),
    empty: isValidTtsAudioProfile(''),
    nullVal: isValidTtsAudioProfile(null),
    undefinedVal: isValidTtsAudioProfile(undefined),
    numVal: isValidTtsAudioProfile(42),
    objVal: isValidTtsAudioProfile({}),
  },
  voiceShortLabels: {
    nst: getPiperVoiceShortLabel('sv_SE-nst-medium'),
    lisa: getPiperVoiceShortLabel('sv_SE-lisa-medium'),
    alma: getPiperVoiceShortLabel('sv_SE-alma-medium'),
  },
  profileLabels: {
    studio: getTtsAudioProfileLabel('studio'),
    booth: getTtsAudioProfileLabel('booth'),
    arena_pa: getTtsAudioProfileLabel('arena_pa'),
  },
}));
"""
        res = run_ts_script(script)

        self.assertEqual(len(res["voices"]), 3)
        self.assertIn("sv_SE-alma-medium", res["voices"])
        self.assertEqual(
            res["voices"],
            ["sv_SE-nst-medium", "sv_SE-lisa-medium", "sv_SE-alma-medium"],
        )
        self.assertIs(res["almaValid"], True)

        self.assertEqual(res["profiles"], ["studio", "booth", "arena_pa"])
        pc = res["profileChecks"]
        self.assertIs(pc["studio"], True)
        self.assertIs(pc["booth"], True)
        self.assertIs(pc["arena_pa"], True)
        for bad_key in ("arena", "upper", "padded", "empty", "nullVal", "undefinedVal", "numVal", "objVal"):
            self.assertIs(pc[bad_key], False, f"Expected {bad_key} to be rejected by isValidTtsAudioProfile")

        self.assertEqual(res["voiceShortLabels"], {"nst": "NST", "lisa": "Lisa", "alma": "Alma"})
        self.assertEqual(
            res["profileLabels"],
            {
                "studio": "Ren / Studio",
                "booth": "Radiospeaker / Båset",
                "arena_pa": "Ishall PA",
            },
        )

    def test_27_calculate_piper_prosody_params(self) -> None:
        """Verify calculatePiperProsodyParams calibrated defaults, VITS sweet-spot clamping, NST compensation, and zero/NaN safety."""
        script = """
import { calculatePiperProsodyParams } from './src/utils/domain.ts';

console.log(JSON.stringify({
  noArg: calculatePiperProsodyParams(),
  emptyObj: calculatePiperProsodyParams({}),
  nstDefault: calculatePiperProsodyParams({ voiceId: 'sv_SE-nst-medium' }),
  customValid: calculatePiperProsodyParams({
    rate: 1.25,
    sentenceSilenceSec: 0.9,
    expressiveness: 1.05,
  }),
  clampLow: calculatePiperProsodyParams({
    rate: 0.1,
    sentenceSilenceSec: 0.01,
    expressiveness: 0.05,
  }),
  clampHigh: calculatePiperProsodyParams({
    rate: 5.0,
    sentenceSilenceSec: 4.0,
    expressiveness: 2.5,
  }),
  boundsExactMin: calculatePiperProsodyParams({
    rate: 0.5,
    sentenceSilenceSec: 0.1,
    expressiveness: 0.3,
  }),
  boundsExactMax: calculatePiperProsodyParams({
    rate: 2.0,
    sentenceSilenceSec: 1.5,
    expressiveness: 1.2,
  }),
  zeros: calculatePiperProsodyParams({
    rate: 0,
    sentenceSilenceSec: 0,
    expressiveness: 0,
  }),
  negatives: calculatePiperProsodyParams({
    rate: -1,
    sentenceSilenceSec: -2,
    expressiveness: -1,
  }),
  nans: calculatePiperProsodyParams({
    rate: Number.NaN,
    sentenceSilenceSec: Number.NaN,
    expressiveness: Number.NaN,
  }),
  posInf: calculatePiperProsodyParams({
    rate: Number.POSITIVE_INFINITY,
    sentenceSilenceSec: Number.POSITIVE_INFINITY,
    expressiveness: Number.POSITIVE_INFINITY,
  }),
  negInf: calculatePiperProsodyParams({
    rate: Number.NEGATIVE_INFINITY,
    sentenceSilenceSec: Number.NEGATIVE_INFINITY,
    expressiveness: Number.NEGATIVE_INFINITY,
  }),
  invalidStrings: calculatePiperProsodyParams({
    rate: 'fast',
    sentenceSilenceSec: 'abc',
    expressiveness: '',
  }),
}));
"""
        res = run_ts_script(script)

        expected_default = {
            "lengthScale": 1.0,
            "sentenceSilence": 0.45,
            "noiseScale": 0.72,
            "noiseW": 0.784,
        }
        self.assertEqual(res["noArg"], expected_default)
        self.assertEqual(res["emptyObj"], expected_default)
        self.assertEqual(
            res["nstDefault"],
            {
                "lengthScale": 0.84,
                "sentenceSilence": 0.293,
                "noiseScale": 0.72,
                "noiseW": 0.784,
            },
        )
        self.assertEqual(
            res["customValid"],
            {
                "lengthScale": 0.8,
                "sentenceSilence": 0.9,
                "noiseScale": 0.844,
                "noiseW": 0.84,
            },
        )
        self.assertEqual(
            res["clampLow"],
            {
                "lengthScale": 2.0,
                "sentenceSilence": 0.1,
                "noiseScale": 0.5,
                "noiseW": 0.685,
            },
        )
        self.assertEqual(
            res["clampHigh"],
            {
                "lengthScale": 0.5,
                "sentenceSilence": 1.5,
                "noiseScale": 0.86,
                "noiseW": 0.847,
            },
        )
        self.assertEqual(
            res["boundsExactMin"],
            {
                "lengthScale": 2.0,
                "sentenceSilence": 0.1,
                "noiseScale": 0.5,
                "noiseW": 0.685,
            },
        )
        self.assertEqual(
            res["boundsExactMax"],
            {
                "lengthScale": 0.5,
                "sentenceSilence": 1.5,
                "noiseScale": 0.86,
                "noiseW": 0.847,
            },
        )
        self.assertEqual(
            res["zeros"],
            {
                "lengthScale": 1.0,
                "sentenceSilence": 0.1,
                "noiseScale": 0.5,
                "noiseW": 0.685,
            },
        )
        self.assertEqual(
            res["negatives"],
            {
                "lengthScale": 1.0,
                "sentenceSilence": 0.1,
                "noiseScale": 0.5,
                "noiseW": 0.685,
            },
        )
        self.assertEqual(res["nans"], expected_default)
        self.assertEqual(
            res["posInf"],
            {
                "lengthScale": 1.0,
                "sentenceSilence": 1.5,
                "noiseScale": 0.86,
                "noiseW": 0.847,
            },
        )
        self.assertEqual(
            res["negInf"],
            {
                "lengthScale": 1.0,
                "sentenceSilence": 0.1,
                "noiseScale": 0.5,
                "noiseW": 0.685,
            },
        )
        self.assertEqual(res["invalidStrings"], expected_default)

        for key, params in res.items():
            self.assertGreaterEqual(params["sentenceSilence"], 0.1, key)
            self.assertLessEqual(params["sentenceSilence"], 1.5, key)
            self.assertGreaterEqual(params["noiseScale"], 0.50, key)
            self.assertLessEqual(params["noiseScale"], 0.86, key)
            self.assertGreaterEqual(params["noiseW"], 0.65, key)
            self.assertLessEqual(params["noiseW"], 0.86, key)

    def test_28_format_text_for_arena_prosody(self) -> None:
        """Verify formatTextForArenaProsody with calibrated phrasing (no mid-phrase period), pauses before key clauses, Hockey->Håcki, and empty strings."""
        script = """
import { formatTextForArenaProsody } from './src/utils/domain.ts';

const goalInput = 'Mål för Sundsvall Hockey! Målskytt #12, Emil Lindblom, Framspelad av nr 14 Erik Svensson.';
const goalAssistedInput = 'Mål för Timrå IK! Målskytt #9, Matteo Sandström, Assisterad av #11, Tilda Vikman.';
const penaltyInput = 'Sundsvall Hockey drar på sig en utvisning genom #22, Rasmus Karlsson, 2 min för hakning.';
const nrDotMinDotInput = 'nr. 6 får 5 min. för slashing';
const leadingGoalPhrase = 'Målskytt #12, Emil Lindblom';

console.log(JSON.stringify({
  empty: formatTextForArenaProsody(''),
  whitespace: formatTextForArenaProsody('   \\n\\t  '),
  nonString: formatTextForArenaProsody(null),
  goalDramaticOn: formatTextForArenaProsody(goalInput, true),
  goalDramaticDefault: formatTextForArenaProsody(goalInput),
  goalDramaticOff: formatTextForArenaProsody(goalInput, false),
  goalAssistedOn: formatTextForArenaProsody(goalAssistedInput, true),
  penaltyDramaticOn: formatTextForArenaProsody(penaltyInput, true),
  penaltyDramaticOff: formatTextForArenaProsody(penaltyInput, false),
  nrDotMinDotOn: formatTextForArenaProsody(nrDotMinDotInput, true),
  nrDotMinDotOff: formatTextForArenaProsody(nrDotMinDotInput, false),
  leadingPhraseOn: formatTextForArenaProsody(leadingGoalPhrase, true),
}));
"""
        res = run_ts_script(script)

        self.assertEqual(res["empty"], "")
        self.assertEqual(res["whitespace"], "")
        self.assertEqual(res["nonString"], "")

        expected_goal_on = (
            "Mål för Sundsvall Håcki! Målskytt nummer 12, Emil Lindblom. "
            "Framspelad av nummer 14 Erik Svensson."
        )
        self.assertEqual(res["goalDramaticOn"], expected_goal_on)
        self.assertEqual(res["goalDramaticDefault"], expected_goal_on)
        self.assertEqual(
            res["goalDramaticOff"],
            "Mål för Sundsvall Håcki! Målskytt nummer 12, Emil Lindblom, Framspelad av nummer 14 Erik Svensson.",
        )
        self.assertEqual(
            res["goalAssistedOn"],
            "Mål för Timrå IK! Målskytt nummer 9, Matteo Sandström. Assisterad av nummer 11, Tilda Vikman.",
        )

        self.assertEqual(
            res["penaltyDramaticOn"],
            "Sundsvall Håcki drar på sig en utvisning genom nummer 22, Rasmus Karlsson. 2 minuter för hakning.",
        )
        self.assertEqual(
            res["penaltyDramaticOff"],
            "Sundsvall Håcki drar på sig en utvisning genom nummer 22, Rasmus Karlsson, 2 minuter för hakning.",
        )

        self.assertEqual(
            res["nrDotMinDotOn"],
            "nummer 6 får. 5 minuter för slashing",
        )
        self.assertEqual(
            res["nrDotMinDotOff"],
            "nummer 6 får 5 minuter för slashing",
        )
        self.assertEqual(
            res["leadingPhraseOn"],
            "Målskytt nummer 12, Emil Lindblom",
        )

    def test_29_compute_tts_dsp_chain_config(self) -> None:
        """Verify computeTtsDspChainConfig for studio, booth, arena_pa, bandpass reverb, voice highpass, and wet/dry mix scaling."""
        script = """
import { computeTtsDspChainConfig } from './src/utils/domain.ts';

console.log(JSON.stringify({
  studioDefault: computeTtsDspChainConfig('studio'),
  studioWithMixArg: computeTtsDspChainConfig('studio', 0.6),
  studioWithNst: computeTtsDspChainConfig('studio', 0.6, 'sv_SE-nst-medium'),
  boothDefault: computeTtsDspChainConfig('booth'),
  boothWithMixArg: computeTtsDspChainConfig('booth', 0.5),
  boothNst: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-nst-medium'),
  boothAlma: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-alma-medium'),
  boothLisa: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-lisa-medium'),
  arenaDefault: computeTtsDspChainConfig('arena_pa'),
  arenaNst: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-nst-medium'),
  arenaAlma: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-alma-medium'),
  arenaLisa: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-lisa-medium'),
  arenaCustomMix: computeTtsDspChainConfig('arena_pa', 0.45),
  arenaClampLow: computeTtsDspChainConfig('arena_pa', -0.5),
  arenaClampZero: computeTtsDspChainConfig('arena_pa', 0.0),
  arenaClampHigh: computeTtsDspChainConfig('arena_pa', 1.5),
  arenaClampNaN: computeTtsDspChainConfig('arena_pa', Number.NaN),
  arenaClampPosInf: computeTtsDspChainConfig('arena_pa', Number.POSITIVE_INFINITY),
  arenaClampNegInf: computeTtsDspChainConfig('arena_pa', Number.NEGATIVE_INFINITY),
  invalidProfileFallback: computeTtsDspChainConfig('unknown_profile', 0.4),
}));
"""
        res = run_ts_script(script)

        studio = res["studioDefault"]
        self.assertEqual(studio["profile"], "studio")
        self.assertIs(studio["bypass"], True)
        self.assertEqual(studio["highpassHz"], 20)
        self.assertEqual(studio["reverbHighpassHz"], 20)
        self.assertEqual(studio["reverbLowpassHz"], 20000)
        self.assertEqual(studio["wetMix"], 0)
        self.assertEqual(studio["dryMix"], 1.0)
        self.assertEqual(studio["slapbackDelaySec"], 0)
        self.assertEqual(studio["reverbDurationSec"], 0)
        self.assertEqual(res["studioWithMixArg"]["wetMix"], 0)
        self.assertIs(res["studioWithMixArg"]["bypass"], True)
        self.assertEqual(res["studioWithNst"]["highpassHz"], 20)

        booth = res["boothDefault"]
        self.assertEqual(booth["profile"], "booth")
        self.assertIs(booth["bypass"], False)
        self.assertEqual(booth["wetMix"], 0)
        self.assertEqual(booth["dryMix"], 1.0)
        self.assertEqual(booth["deHarshLowpassHz"], 7800)
        self.assertEqual(booth["highpassHz"], 125)
        self.assertEqual(booth["reverbHighpassHz"], 20)
        self.assertEqual(booth["reverbLowpassHz"], 20000)
        self.assertEqual(booth["slapbackDelaySec"], 0)
        self.assertEqual(booth["reverbDurationSec"], 0)
        self.assertEqual(res["boothWithMixArg"]["wetMix"], 0)
        self.assertEqual(res["boothNst"]["highpassHz"], 145)
        self.assertEqual(res["boothAlma"]["highpassHz"], 125)
        self.assertEqual(res["boothLisa"]["highpassHz"], 125)

        arena = res["arenaDefault"]
        self.assertEqual(arena["profile"], "arena_pa")
        self.assertIs(arena["bypass"], False)
        self.assertEqual(arena["highpassHz"], 125)
        self.assertEqual(arena["slapbackDelaySec"], 0.075)
        self.assertEqual(arena["slapbackFeedback"], 0.12)
        self.assertEqual(arena["reverbDurationSec"], 1.15)
        self.assertEqual(arena["deHarshLowpassHz"], 7800)
        self.assertEqual(arena["reverbHighpassHz"], 280)
        self.assertEqual(arena["reverbLowpassHz"], 2600)
        self.assertEqual(arena["wetMix"], 0.099)
        self.assertEqual(arena["dryMix"], 0.96)

        self.assertEqual(res["arenaNst"]["highpassHz"], 145)
        self.assertEqual(res["arenaNst"]["reverbHighpassHz"], 280)
        self.assertEqual(res["arenaNst"]["reverbLowpassHz"], 2600)
        self.assertEqual(res["arenaAlma"]["highpassHz"], 125)
        self.assertEqual(res["arenaLisa"]["highpassHz"], 125)

        self.assertEqual(res["arenaCustomMix"]["wetMix"], 0.203)
        self.assertEqual(res["arenaCustomMix"]["dryMix"], 0.919)
        self.assertEqual(res["arenaClampLow"]["wetMix"], 0.0)
        self.assertEqual(res["arenaClampLow"]["dryMix"], 1.0)
        self.assertEqual(res["arenaClampZero"]["wetMix"], 0.0)
        self.assertEqual(res["arenaClampZero"]["dryMix"], 1.0)
        self.assertEqual(res["arenaClampHigh"]["wetMix"], 0.36)
        self.assertEqual(res["arenaClampHigh"]["dryMix"], 0.856)
        self.assertEqual(res["arenaClampNaN"]["wetMix"], 0.099)
        self.assertEqual(res["arenaClampNaN"]["dryMix"], 0.96)
        self.assertEqual(res["arenaClampPosInf"]["wetMix"], 0.36)
        self.assertEqual(res["arenaClampPosInf"]["dryMix"], 0.856)
        self.assertEqual(res["arenaClampNegInf"]["wetMix"], 0.0)
        self.assertEqual(res["arenaClampNegInf"]["dryMix"], 1.0)

        self.assertEqual(res["invalidProfileFallback"]["profile"], "arena_pa")
        self.assertEqual(res["invalidProfileFallback"]["wetMix"], 0.18)
        self.assertEqual(res["invalidProfileFallback"]["dryMix"], 0.928)

    def test_30_tts_dsp_prosody_sanitize_match_config_and_profile(self) -> None:
        """Verify backward compatibility and clamping of the 6 new tts* fields + Alma voice in sanitizeSettings, sanitizeMatchProfile, and sanitizeMatchConfig."""
        script = """
import {
  DEFAULT_MATCH_PROFILES,
  DEFAULT_SETTINGS,
  DEFAULT_SOUND_PADS,
  DEFAULT_TEAMS,
} from './src/data/defaults.ts';
import { sanitizeMatchConfig, sanitizeMatchProfile } from './src/utils/domain.ts';

function pickNewTtsFields(s) {
  if (!s) return null;
  return {
    ttsVoiceId: s.ttsVoiceId,
    ttsAudioProfile: s.ttsAudioProfile,
    ttsDramaticPauses: s.ttsDramaticPauses,
    ttsSentenceSilenceSec: s.ttsSentenceSilenceSec,
    ttsExpressiveness: s.ttsExpressiveness,
    ttsArenaReverbMix: s.ttsArenaReverbMix,
    ttsPreChimeEnabled: s.ttsPreChimeEnabled,
  };
}

// 1. Missing settings & legacy settings without the 6 new fields
const missingSettingsCompletely = sanitizeMatchConfig({ version: 1 });
const legacyWithoutDspFields = sanitizeMatchConfig({
  version: 1,
  settings: {
    duckVolume: 0.3,
    ttsEnabled: true,
    ttsVoiceId: 'sv_SE-lisa-medium',
  },
});

// 2. Custom fallback preservation when raw settings lacks the 6 new fields
const customFallbackSnapshot = {
  version: 1,
  teams: DEFAULT_TEAMS,
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ...DEFAULT_SETTINGS,
    ttsVoiceId: 'sv_SE-alma-medium',
    ttsAudioProfile: 'booth',
    ttsDramaticPauses: false,
    ttsSentenceSilenceSec: 1.1,
    ttsExpressiveness: 0.55,
    ttsArenaReverbMix: 0.45,
    ttsPreChimeEnabled: true,
  },
};
const nonObjectWithCustomFallback = sanitizeMatchConfig(
  { version: 1, settings: null },
  customFallbackSnapshot,
);
const legacyWithCustomFallback = sanitizeMatchConfig(
  { version: 1, settings: { duckVolume: 0.25 } },
  customFallbackSnapshot,
);

// 3. Invalid & out-of-range low/high/NaN/string values in sanitizeMatchConfig (exercises sanitizeSettings)
const invalidAndLow = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsVoiceId: 'sv_SE-alma-medium',
    ttsAudioProfile: 'stadium',
    ttsDramaticPauses: 'yes',
    ttsSentenceSilenceSec: 0.01,
    ttsExpressiveness: 0.05,
    ttsArenaReverbMix: -0.5,
    ttsPreChimeEnabled: 'true',
  },
});

const highAndTrimmed = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsVoiceId: '  sv_SE-alma-medium ',
    ttsAudioProfile: '  booth ',
    ttsDramaticPauses: false,
    ttsSentenceSilenceSec: 3.5,
    ttsExpressiveness: 2.5,
    ttsArenaReverbMix: 1.5,
    ttsPreChimeEnabled: true,
  },
});

const nanNumericStringAndZero = sanitizeMatchConfig({
  version: 1,
  settings: {
    ttsAudioProfile: 'studio',
    ttsSentenceSilenceSec: 'not-a-num',
    ttsExpressiveness: '0.95',
    ttsArenaReverbMix: 0,
  },
});

// 4. Valid custom values preserved across sanitizeMatchConfig and Zustand persist envelope
const customRaw = {
  version: 1,
  settings: {
    ttsVoiceId: 'sv_SE-alma-medium',
    ttsAudioProfile: 'studio',
    ttsDramaticPauses: false,
    ttsSentenceSilenceSec: 1.25,
    ttsExpressiveness: 0.9,
    ttsArenaReverbMix: 0.5,
    ttsPreChimeEnabled: true,
  },
  matchProfiles: [
    {
      id: 'prof-dsp-custom',
      name: 'Alma Studio Profil',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        ttsVoiceId: 'sv_SE-alma-medium',
        ttsAudioProfile: 'booth',
        ttsDramaticPauses: false,
        ttsSentenceSilenceSec: 0.95,
        ttsExpressiveness: 0.85,
        ttsArenaReverbMix: 0.6,
        ttsPreChimeEnabled: true,
      },
      updatedAt: '2026-11-20T00:00:00.000Z',
    },
    {
      id: 'prof-dsp-legacy',
      name: 'Äldre Profil utan DSP',
      soundPads: DEFAULT_SOUND_PADS,
      settings: { duckVolume: 0.25 },
      updatedAt: '2026-11-20T00:00:00.000Z',
    },
    {
      id: 'prof-dsp-invalid',
      name: 'Profil med Ogiltig DSP',
      soundPads: DEFAULT_SOUND_PADS,
      settings: {
        ttsAudioProfile: 'bad_profile',
        ttsDramaticPauses: 1,
        ttsSentenceSilenceSec: 0.0,
        ttsExpressiveness: 9.0,
        ttsArenaReverbMix: 2.0,
        ttsPreChimeEnabled: 'no',
      },
      updatedAt: '2026-11-20T00:00:00.000Z',
    },
  ],
};

const customConfig = sanitizeMatchConfig(customRaw);
const customEnvelope = sanitizeMatchConfig({ state: customRaw, version: 1 });

// 5. Direct sanitizeMatchProfile checks
const directLegacy = sanitizeMatchProfile({
  id: 'direct-legacy',
  name: 'Direkt Äldre',
  soundPads: DEFAULT_SOUND_PADS,
  settings: { duckVolume: 0.25 },
});

const directCustom = sanitizeMatchProfile({
  id: 'direct-custom',
  name: 'Direkt Custom DSP',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsVoiceId: 'sv_SE-alma-medium',
    ttsAudioProfile: '  studio ',
    ttsDramaticPauses: false,
    ttsSentenceSilenceSec: 0.4,
    ttsExpressiveness: 1.1,
    ttsArenaReverbMix: 0.15,
    ttsPreChimeEnabled: true,
  },
});

const directInvalidClamp = sanitizeMatchProfile({
  id: 'direct-invalid-clamp',
  name: 'Direkt Clamp',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsAudioProfile: 'bogus',
    ttsDramaticPauses: 'false',
    ttsSentenceSilenceSec: 5.0,
    ttsExpressiveness: 0.01,
    ttsArenaReverbMix: -1.0,
    ttsPreChimeEnabled: 0,
  },
});

const directNaN = sanitizeMatchProfile({
  id: 'direct-nan',
  name: 'Direkt NaN DSP',
  soundPads: DEFAULT_SOUND_PADS,
  settings: {
    ttsSentenceSilenceSec: 'abc',
    ttsExpressiveness: 'xyz',
    ttsArenaReverbMix: 'nope',
  },
});

console.log(JSON.stringify({
  defaultSettings: pickNewTtsFields(DEFAULT_SETTINGS),
  defaultProfiles: DEFAULT_MATCH_PROFILES.map((p) => ({
    id: p.id,
    ...pickNewTtsFields(p.settings),
  })),
  missingSettingsCompletely: pickNewTtsFields(missingSettingsCompletely.settings),
  legacyWithoutDspFields: pickNewTtsFields(legacyWithoutDspFields.settings),
  nonObjectWithCustomFallback: pickNewTtsFields(nonObjectWithCustomFallback.settings),
  legacyWithCustomFallback: pickNewTtsFields(legacyWithCustomFallback.settings),
  invalidAndLow: pickNewTtsFields(invalidAndLow.settings),
  highAndTrimmed: pickNewTtsFields(highAndTrimmed.settings),
  nanNumericStringAndZero: pickNewTtsFields(nanNumericStringAndZero.settings),
  customConfigSettings: pickNewTtsFields(customConfig.settings),
  customConfigProfiles: customConfig.matchProfiles?.map((p) => ({
    id: p.id,
    settings: p.settings ?? null,
  })),
  envelopeMatchesConfig:
    JSON.stringify(customEnvelope) === JSON.stringify(customConfig),
  directLegacy: directLegacy?.settings ?? null,
  directCustom: directCustom?.settings ?? null,
  directInvalidClamp: directInvalidClamp?.settings ?? null,
  directNaN: directNaN?.settings ?? null,
}));
"""
        res = run_ts_script(script)

        expected_defaults = {
            "ttsVoiceId": "sv_SE-nst-medium",
            "ttsAudioProfile": "arena_pa",
            "ttsDramaticPauses": True,
            "ttsSentenceSilenceSec": 0.45,
            "ttsExpressiveness": 0.72,
            "ttsArenaReverbMix": 0.22,
            "ttsPreChimeEnabled": False,
        }
        self.assertEqual(res["defaultSettings"], expected_defaults)
        self.assertGreaterEqual(len(res["defaultProfiles"]), 2)
        for prof in res["defaultProfiles"]:
            self.assertEqual(
                {k: prof[k] for k in expected_defaults},
                expected_defaults,
            )

        self.assertEqual(res["missingSettingsCompletely"], expected_defaults)
        self.assertEqual(
            res["legacyWithoutDspFields"],
            {
                **expected_defaults,
                "ttsVoiceId": "sv_SE-lisa-medium",
            },
        )

        expected_custom_fallback = {
            "ttsVoiceId": "sv_SE-alma-medium",
            "ttsAudioProfile": "booth",
            "ttsDramaticPauses": False,
            "ttsSentenceSilenceSec": 1.1,
            "ttsExpressiveness": 0.55,
            "ttsArenaReverbMix": 0.45,
            "ttsPreChimeEnabled": True,
        }
        self.assertEqual(res["nonObjectWithCustomFallback"], expected_custom_fallback)
        self.assertEqual(res["legacyWithCustomFallback"], expected_custom_fallback)

        self.assertEqual(
            res["invalidAndLow"],
            {
                "ttsVoiceId": "sv_SE-alma-medium",
                "ttsAudioProfile": "arena_pa",
                "ttsDramaticPauses": True,
                "ttsSentenceSilenceSec": 0.1,
                "ttsExpressiveness": 0.3,
                "ttsArenaReverbMix": 0.0,
                "ttsPreChimeEnabled": False,
            },
        )
        self.assertEqual(
            res["highAndTrimmed"],
            {
                "ttsVoiceId": "sv_SE-alma-medium",
                "ttsAudioProfile": "booth",
                "ttsDramaticPauses": False,
                "ttsSentenceSilenceSec": 1.5,
                "ttsExpressiveness": 1.2,
                "ttsArenaReverbMix": 0.8,
                "ttsPreChimeEnabled": True,
            },
        )
        self.assertEqual(
            res["nanNumericStringAndZero"],
            {
                "ttsVoiceId": "sv_SE-nst-medium",
                "ttsAudioProfile": "studio",
                "ttsDramaticPauses": True,
                "ttsSentenceSilenceSec": 0.45,
                "ttsExpressiveness": 0.95,
                "ttsArenaReverbMix": 0.0,
                "ttsPreChimeEnabled": False,
            },
        )
        self.assertEqual(
            res["customConfigSettings"],
            {
                "ttsVoiceId": "sv_SE-alma-medium",
                "ttsAudioProfile": "studio",
                "ttsDramaticPauses": False,
                "ttsSentenceSilenceSec": 1.25,
                "ttsExpressiveness": 0.9,
                "ttsArenaReverbMix": 0.5,
                "ttsPreChimeEnabled": True,
            },
        )
        self.assertTrue(res["envelopeMatchesConfig"])

        profiles_by_id = {p["id"]: p["settings"] for p in res["customConfigProfiles"]}
        self.assertEqual(
            profiles_by_id["prof-dsp-custom"],
            {
                "ttsVoiceId": "sv_SE-alma-medium",
                "ttsAudioProfile": "booth",
                "ttsDramaticPauses": False,
                "ttsSentenceSilenceSec": 0.95,
                "ttsExpressiveness": 0.85,
                "ttsArenaReverbMix": 0.6,
                "ttsPreChimeEnabled": True,
            },
        )
        self.assertEqual(profiles_by_id["prof-dsp-legacy"], {"duckVolume": 0.25})
        self.assertEqual(
            profiles_by_id["prof-dsp-invalid"],
            {
                "ttsAudioProfile": "arena_pa",
                "ttsSentenceSilenceSec": 0.1,
                "ttsExpressiveness": 1.2,
                "ttsArenaReverbMix": 0.8,
            },
        )

        self.assertEqual(res["directLegacy"], {"duckVolume": 0.25})
        self.assertEqual(
            res["directCustom"],
            {
                "ttsVoiceId": "sv_SE-alma-medium",
                "ttsAudioProfile": "studio",
                "ttsDramaticPauses": False,
                "ttsSentenceSilenceSec": 0.4,
                "ttsExpressiveness": 1.1,
                "ttsArenaReverbMix": 0.15,
                "ttsPreChimeEnabled": True,
            },
        )
        self.assertEqual(
            res["directInvalidClamp"],
            {
                "ttsAudioProfile": "arena_pa",
                "ttsSentenceSilenceSec": 1.5,
                "ttsExpressiveness": 0.3,
                "ttsArenaReverbMix": 0.0,
            },
        )
        self.assertEqual(
            res["directNaN"],
            {
                "ttsSentenceSilenceSec": 0.45,
                "ttsExpressiveness": 0.72,
                "ttsArenaReverbMix": 0.22,
            },
        )

    def test_31_pronunciation_lexicon_hockey_variants(self) -> None:
        """Verify Swedish pronunciation lexicon normalizes Hockey/ishockey across case, punctuation, and suffixes."""
        script = """
import { formatTextForArenaProsody } from './src/utils/domain.ts';

console.log(JSON.stringify({
  upperHockeyOn: formatTextForArenaProsody('Hockey', true),
  upperHockeyOff: formatTextForArenaProsody('Hockey', false),
  lowerHockeyOn: formatTextForArenaProsody('hockey', true),
  lowerHockeyOff: formatTextForArenaProsody('hockey', false),
  sundsvallHockeyOn: formatTextForArenaProsody('Sundsvall Hockey!', true),
  sundsvallHockeyOff: formatTextForArenaProsody('Sundsvall Hockey!', false),
  lowerIshockeyOn: formatTextForArenaProsody('ishockey', true),
  lowerIshockeyOff: formatTextForArenaProsody('ishockey', false),
  upperIshockeyOn: formatTextForArenaProsody('Ishockey', true),
  compoundsOn: formatTextForArenaProsody('Ishockeylag spelar Hockeymatch på hockeyplan med ishockeyns regler.', true),
  compoundsOff: formatTextForArenaProsody('Ishockeylag spelar Hockeymatch på hockeyplan med ishockeyns regler.', false),
  nonMatchWord: formatTextForArenaProsody('Vilken chock i tredje perioden!', true),
}));
"""
        res = run_ts_script(script)

        self.assertEqual(res["upperHockeyOn"], "Håcki")
        self.assertEqual(res["upperHockeyOff"], "Håcki")
        self.assertEqual(res["lowerHockeyOn"], "håcki")
        self.assertEqual(res["lowerHockeyOff"], "håcki")
        self.assertEqual(res["sundsvallHockeyOn"], "Sundsvall Håcki!")
        self.assertEqual(res["sundsvallHockeyOff"], "Sundsvall Håcki!")
        self.assertEqual(res["lowerIshockeyOn"], "ishåcki")
        self.assertEqual(res["lowerIshockeyOff"], "ishåcki")
        self.assertEqual(res["upperIshockeyOn"], "Ishåcki")
        self.assertEqual(
            res["compoundsOn"],
            "Ishåckilag spelar Håckimatch på håckiplan med ishåckins regler.",
        )
        self.assertEqual(
            res["compoundsOff"],
            "Ishåckilag spelar Håckimatch på håckiplan med ishåckins regler.",
        )
        self.assertEqual(res["nonMatchWord"], "Vilken chock i tredje perioden!")

    def test_32_vits_sweet_spot_compression(self) -> None:
        """Verify VITS sweet-spot compression caps noiseScale at 0.86 when expressiveness is 1.20 and stays bounded across the slider range."""
        script = """
import { calculatePiperProsodyParams } from './src/utils/domain.ts';

const inputs = [0.3, 0.5, 0.6, 0.72, 0.82, 0.9, 1.0, 1.1, 1.2, 1.5];
const sweep = inputs.map((expressiveness) => ({
  expressiveness,
  ...calculatePiperProsodyParams({ expressiveness }),
}));

console.log(JSON.stringify({
  at120: calculatePiperProsodyParams({ expressiveness: 1.2 }),
  at082: calculatePiperProsodyParams({ expressiveness: 0.82 }),
  at072: calculatePiperProsodyParams({ expressiveness: 0.72 }),
  at030: calculatePiperProsodyParams({ expressiveness: 0.3 }),
  sweep,
}));
"""
        res = run_ts_script(script)

        self.assertEqual(res["at120"]["noiseScale"], 0.86)
        self.assertEqual(res["at120"]["noiseW"], 0.847)
        self.assertLessEqual(res["at120"]["noiseW"], 0.86)
        self.assertEqual(res["at082"]["noiseScale"], 0.82)
        self.assertEqual(res["at072"]["noiseScale"], 0.72)
        self.assertEqual(res["at072"]["noiseW"], 0.784)
        self.assertEqual(res["at030"]["noiseScale"], 0.5)
        self.assertEqual(res["at030"]["noiseW"], 0.685)

        prev_ns = 0.0
        prev_nw = 0.0
        for row in res["sweep"]:
            self.assertGreaterEqual(row["noiseScale"], 0.50, row)
            self.assertLessEqual(row["noiseScale"], 0.86, row)
            self.assertGreaterEqual(row["noiseW"], 0.65, row)
            self.assertLessEqual(row["noiseW"], 0.86, row)
            self.assertGreaterEqual(row["noiseScale"], prev_ns, row)
            self.assertGreaterEqual(row["noiseW"], prev_nw, row)
            prev_ns = row["noiseScale"]
            prev_nw = row["noiseW"]

    def test_33_nst_compensation_vs_alma_and_lisa(self) -> None:
        """Verify NST-specific lengthScale (0.84), sentenceSilence (0.65), and highpassHz (145 Hz) compensation vs Alma/Lisa (1.0, 1.0, 125 Hz)."""
        script = """
import {
  calculatePiperProsodyParams,
  computeTtsDspChainConfig,
} from './src/utils/domain.ts';

console.log(JSON.stringify({
  prosodyDefault: {
    nst: calculatePiperProsodyParams({ voiceId: 'sv_SE-nst-medium' }),
    alma: calculatePiperProsodyParams({ voiceId: 'sv_SE-alma-medium' }),
    lisa: calculatePiperProsodyParams({ voiceId: 'sv_SE-lisa-medium' }),
    omitted: calculatePiperProsodyParams({}),
  },
  prosodyScaled: {
    nst: calculatePiperProsodyParams({
      voiceId: 'sv_SE-nst-medium',
      rate: 1.25,
      sentenceSilenceSec: 1.0,
      expressiveness: 0.72,
    }),
    alma: calculatePiperProsodyParams({
      voiceId: 'sv_SE-alma-medium',
      rate: 1.25,
      sentenceSilenceSec: 1.0,
      expressiveness: 0.72,
    }),
    lisa: calculatePiperProsodyParams({
      voiceId: 'sv_SE-lisa-medium',
      rate: 1.25,
      sentenceSilenceSec: 1.0,
      expressiveness: 0.72,
    }),
  },
  prosodyNstBounds: {
    fastShort: calculatePiperProsodyParams({
      voiceId: 'sv_SE-nst-medium',
      rate: 2.0,
      sentenceSilenceSec: 0.1,
    }),
    slowLong: calculatePiperProsodyParams({
      voiceId: 'sv_SE-nst-medium',
      rate: 0.5,
      sentenceSilenceSec: 1.5,
    }),
  },
  dsp: {
    arenaNst: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-nst-medium'),
    arenaAlma: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-alma-medium'),
    arenaLisa: computeTtsDspChainConfig('arena_pa', 0.22, 'sv_SE-lisa-medium'),
    boothNst: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-nst-medium'),
    boothAlma: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-alma-medium'),
    boothLisa: computeTtsDspChainConfig('booth', 0.22, 'sv_SE-lisa-medium'),
  },
}));
"""
        res = run_ts_script(script)

        pd = res["prosodyDefault"]
        self.assertEqual(pd["nst"], {"lengthScale": 0.84, "sentenceSilence": 0.293, "noiseScale": 0.72, "noiseW": 0.784})
        for key in ("alma", "lisa", "omitted"):
            self.assertEqual(pd[key], {"lengthScale": 1.0, "sentenceSilence": 0.45, "noiseScale": 0.72, "noiseW": 0.784})

        ps = res["prosodyScaled"]
        self.assertEqual(ps["nst"], {"lengthScale": 0.672, "sentenceSilence": 0.65, "noiseScale": 0.72, "noiseW": 0.784})
        self.assertEqual(ps["alma"], {"lengthScale": 0.8, "sentenceSilence": 1.0, "noiseScale": 0.72, "noiseW": 0.784})
        self.assertEqual(ps["lisa"], {"lengthScale": 0.8, "sentenceSilence": 1.0, "noiseScale": 0.72, "noiseW": 0.784})

        nb = res["prosodyNstBounds"]
        self.assertEqual(nb["fastShort"]["lengthScale"], 0.45)
        self.assertEqual(nb["fastShort"]["sentenceSilence"], 0.1)
        self.assertEqual(nb["slowLong"]["lengthScale"], 1.68)
        self.assertEqual(nb["slowLong"]["sentenceSilence"], 0.95)

        dsp = res["dsp"]
        self.assertEqual(dsp["arenaNst"]["highpassHz"], 145)
        self.assertEqual(dsp["arenaNst"]["reverbHighpassHz"], 280)
        self.assertEqual(dsp["arenaNst"]["reverbLowpassHz"], 2600)
        self.assertEqual(dsp["arenaNst"]["wetMix"], 0.099)
        self.assertEqual(dsp["arenaNst"]["dryMix"], 0.96)
        self.assertEqual(dsp["arenaAlma"]["highpassHz"], 125)
        self.assertEqual(dsp["arenaLisa"]["highpassHz"], 125)
        self.assertEqual(dsp["boothNst"]["highpassHz"], 145)
        self.assertEqual(dsp["boothAlma"]["highpassHz"], 125)
        self.assertEqual(dsp["boothLisa"]["highpassHz"], 125)

    def test_34_spotify_target_mode_sanitize(self) -> None:
        """Verify isValidSpotifyTargetMode and backwards-compatible sanitizeSettings via sanitizeMatchConfig."""
        script = """
import {
  isValidSpotifyTargetMode,
  sanitizeMatchConfig,
} from './src/utils/domain.ts';

const legacy = sanitizeMatchConfig({ settings: { masterVolume: 0.7 } });
const invalid = sanitizeMatchConfig({
  settings: {
    spotifyTargetMode: 'bluetooth',
    spotifyPreferredDeviceId: 123,
    spotifyPreferredDeviceName: null,
  },
});
const validTrimmed = sanitizeMatchConfig({
  settings: {
    spotifyTargetMode: ' connect ',
    spotifyPreferredDeviceId: ' dev-arena-01 ',
    spotifyPreferredDeviceName: ' Arena Booth PC ',
  },
});

console.log(JSON.stringify({
  validModes: {
    auto: isValidSpotifyTargetMode('auto'),
    sdk: isValidSpotifyTargetMode('sdk'),
    connect: isValidSpotifyTargetMode('connect'),
    upper: isValidSpotifyTargetMode('CONNECT'),
    empty: isValidSpotifyTargetMode(''),
    bad: isValidSpotifyTargetMode('bluetooth'),
    num: isValidSpotifyTargetMode(123),
    nil: isValidSpotifyTargetMode(null),
  },
  legacy: {
    mode: legacy.settings.spotifyTargetMode,
    id: legacy.settings.spotifyPreferredDeviceId,
    name: legacy.settings.spotifyPreferredDeviceName,
  },
  invalid: {
    mode: invalid.settings.spotifyTargetMode,
    id: invalid.settings.spotifyPreferredDeviceId,
    name: invalid.settings.spotifyPreferredDeviceName,
  },
  validTrimmed: {
    mode: validTrimmed.settings.spotifyTargetMode,
    id: validTrimmed.settings.spotifyPreferredDeviceId,
    name: validTrimmed.settings.spotifyPreferredDeviceName,
  },
}));
"""
        res = run_ts_script(script)

        vm = res["validModes"]
        self.assertTrue(vm["auto"])
        self.assertTrue(vm["sdk"])
        self.assertTrue(vm["connect"])
        for bad_key in ("upper", "empty", "bad", "num", "nil"):
            self.assertFalse(vm[bad_key], bad_key)

        self.assertEqual(res["legacy"], {"mode": "auto", "id": "", "name": ""})
        self.assertEqual(res["invalid"], {"mode": "auto", "id": "", "name": ""})
        self.assertEqual(
            res["validTrimmed"],
            {"mode": "connect", "id": "dev-arena-01", "name": "Arena Booth PC"},
        )

    def test_35_auto_duck_on_script_sanitize(self) -> None:
        """Verify backwards-compatible autoDuckOnScript sanitization in sanitizeSettings and sanitizeMatchProfile."""
        script = """
import {
  sanitizeMatchConfig,
  sanitizeMatchProfile,
} from './src/utils/domain.ts';

const legacyCfg = sanitizeMatchConfig({ settings: { masterVolume: 0.8 } });
const invalidCfg = sanitizeMatchConfig({ settings: { autoDuckOnScript: 'yes' } });
const trueCfg = sanitizeMatchConfig({ settings: { autoDuckOnScript: true } });
const falseCfg = sanitizeMatchConfig({ settings: { autoDuckOnScript: false } });

const legacyProf = sanitizeMatchProfile({ id: 'p1', name: 'Legacy', settings: {} }, 0);
const invalidProf = sanitizeMatchProfile({ id: 'p2', name: 'Invalid', settings: { autoDuckOnScript: 1 } }, 1);
const trueProf = sanitizeMatchProfile({ id: 'p3', name: 'True', settings: { autoDuckOnScript: true } }, 2);
const falseProf = sanitizeMatchProfile({ id: 'p4', name: 'False', settings: { autoDuckOnScript: false } }, 3);

console.log(JSON.stringify({
  cfg: {
    legacy: legacyCfg.settings.autoDuckOnScript,
    invalid: invalidCfg.settings.autoDuckOnScript,
    trueVal: trueCfg.settings.autoDuckOnScript,
    falseVal: falseCfg.settings.autoDuckOnScript,
  },
  prof: {
    legacyHasKey: 'autoDuckOnScript' in (legacyProf?.settings ?? {}),
    invalidHasKey: 'autoDuckOnScript' in (invalidProf?.settings ?? {}),
    trueVal: trueProf?.settings.autoDuckOnScript,
    falseVal: falseProf?.settings.autoDuckOnScript,
  },
}));
"""
        res = run_ts_script(script)
        self.assertFalse(res["cfg"]["legacy"])
        self.assertFalse(res["cfg"]["invalid"])
        self.assertIs(res["cfg"]["trueVal"], True)
        self.assertIs(res["cfg"]["falseVal"], False)

        self.assertFalse(res["prof"]["legacyHasKey"])
        self.assertFalse(res["prof"]["invalidHasKey"])
        self.assertIs(res["prof"]["trueVal"], True)
        self.assertIs(res["prof"]["falseVal"], False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
