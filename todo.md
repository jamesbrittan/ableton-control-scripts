# Implementation tasks

Each task is written to be picked up on its own. Before starting any task, read:

- [`GLOSSARY.md`](GLOSSARY.md): the glossary. Use these terms in code, comments and docs (for example `hardware_position`, `tagged_parameter`, `encoder_section`, never `snap` for recall).
- [`docs/adr/0001-mx12-hardware-is-truth.md`](docs/adr/0001-mx12-hardware-is-truth.md): why the MX12 script handles fader values itself and sends no fader feedback.
- [`CODING_STANDARDS.md`](CODING_STANDARDS.md): the rules every task follows and every review checks. Where this file says *verify*, the API detail is unconfirmed.

## Settled facts used below

| Fact | Value |
|---|---|
| MX12 script folder | `remote_scripts/Faderfox_MX12_Mixer/` |
| E16 script folder | `remote_scripts/OXI_E16_Selected/` |
| MX12 MIDI channel | 2 (setup 2 on the device) |
| MX12 CCs (factory numbering) | top pots 1–12, bottom pots 13–24, faders 25–36, grey buttons 37–48, green buttons 49–60, encoder turn 61, encoder push 62 |
| MX12 button rows | grey = Mute Row (top), green = Select Row (bottom). *Assumed. Confirmed in T17.* |
| E16 MIDI channel / CCs | channel 1, encoders 1–16 on CC 1–16, absolute 0–127 |
| E16 recall trigger | encoder 16 push sends CC 100 on channel 1, value 127 on press |
| SysEx manufacturer ID | `0x7D` (non-commercial) |
| E16 label width / Title width | 4 / 15 characters |

### SysEx protocol

| Cmd | Direction | Bytes | Notes |
|---|---|---|---|
| `01` Label | Live → E16 | `F0 7D 01 <idx 0–15> <ASCII 0–4 bytes> F7` | zero ASCII bytes = blank label |
| `02` Value | Live → E16 | `F0 7D 02 <idx 0–15> <msb> <lsb> F7` | 14-bit value 0–16383; only sent when `SEND_SYSEX_VALUES = True` |
| `03` Title | Live → E16 | `F0 7D 03 <ASCII 0–15 bytes> F7` | |
| `04` Hello | E16 → Live | `F0 7D 04 F7` | asks Live to resend everything |
| `05` Recall press | E16 → Live | `F0 7D 05 F7` | fallback Lua only; treated exactly like the CC 100 press |

All text bytes must be in the range 0x20–0x7E.

### Tag syntax (Tagged Parameters)

- A Rack macro is tagged when its name starts with `TAG_PREFIX` (default `!`).
- **Numbered tag:** the prefix, then 1–2 digits, then whitespace or the end of the name. For example `!5 Cutoff` is encoder 5 with name `Cutoff`, and `!12` is encoder 12 with an empty name.
- **Anything else after the prefix is unnumbered.** `!HPF` is unnumbered with name `HPF`. `!3D Width` is unnumbered with name `3D Width`, because the digit is not followed by whitespace.
- **Where tags are found:**
  - Rack devices are those where `device.can_have_chains` is true.
  - A Rack's macros are `device.parameters[1:]`, because index 0 is Device On.
  - Macros beyond `visible_macro_count` are ignored when that property exists. *Verify* it exists in Live 12.
  - Nested Racks are included.
- **Walk order:**
  1. the track's devices in order;
  2. for each Rack, its own macros in order;
  3. then each chain in order, recursing into that chain's devices.

### Default E16 Encoder Sections (1-based encoder numbers)

| Encoders | Source | Notes |
|---|---|---|
| 1–8 | `selected_tagged`: Tagged Parameters on the Selected Track | blank when the Selected Track is the Main Track |
| 9–12 | `main_tagged`: Tagged Parameters on the Main Track | always, whatever is selected |
| 13–16 | `selected_sends`: Sends A–D of the Selected Track | blank where the send does not exist (the Main Track has none) |

---

## T0: Spike: minimal Remote Script loads in Live 12

**Description:** Find out which framework base class gives a clean, minimal script in Live 12. The plan is `ableton.v3` for the base class and control elements only, with our own small components and no v3 `Specification`, mixer, session ring or device components. If v3 won't run without a `ControlSurfaceSpecification` and the boilerplate fights hand-written components, fall back to `ableton.v2.control_surface.ControlSurface`. `.reference/PC12/` is a working v2 example, kept for reference only; never copy code from it into the repo, because it has no licence.

Put together a throwaway "hello" script that:
- loads in Live;
- logs a line to `Log.txt` on start and on disconnect;
- creates one CC encoder element;
- connects it to the selected track's volume with Live-native feedback (`connect_to(parameter)` / `release_parameter()`);
- sends a raw SysEx message (`_send_midi`);
- receives a SysEx message;
- receives a CC *without* Live mapping it, so the script sees the raw value. The MX12 needs this.

**Acceptance criteria**
- [ ] A short note in `docs/adr/0002-framework-choice.md` saying which base class was chosen and why. Name the exact import paths and method names that worked for each capability above.
- [ ] The note gives the timer/scheduling facility to use for delayed callbacks (for example v3/v2 `task` or `schedule_message`) and how SysEx input is received (a `handle_sysex` override or a SysEx element).
- [ ] The spike code is deleted or kept out of `remote_scripts/`.

**Depends on:** nothing. **Blocks:** T6, T10.

---

## T1: Repository scaffolding

**Description:** Create the repo skeleton.

**Acceptance criteria**
- [ ] `git init`, with the default branch `main`.
- [ ] `.gitignore` covers `__pycache__/`, `*.pyc`, `.DS_Store`, `.reference/`, `*.log` and common editor folders (`.vscode/`, `.idea/`).
- [ ] `LICENSE` is MIT, with "Copyright (c) 2026 The contributors" (no personal name).
- [ ] The folders `remote_scripts/Faderfox_MX12_Mixer/`, `remote_scripts/OXI_E16_Selected/`, `lua/` and `tests/` exist. Each script folder has `__init__.py` with `create_instance(c_instance)`, plus an empty `config.py`.
- [ ] `README.md` placeholder with a title and a one-paragraph summary (filled in by T16).
- [ ] `tests/` can import pure modules from both script folders, for example through a `tests/__init__.py` that adds `remote_scripts/` to `sys.path`. `python3 -m unittest discover tests` runs (zero tests is fine).
- [ ] `grep -rnE '/(Users|home)/[A-Za-z]' . --exclude-dir=.git --exclude-dir=.reference` returns nothing.

**Depends on:** nothing.

---

## T2: Pure: tag parsing and Encoder Section layout

**Files:** `remote_scripts/OXI_E16_Selected/tags.py` (pure) and `tests/test_tags.py`.

**Description:** Two pure functions, working on simple data rather than Live objects.

1. `parse_tag(name, prefix) -> Tag | None`
   - Returns `None` when the name is not tagged.
   - Otherwise returns `Tag(number: int | None, name: str)` following the tag syntax above.
   - Leading and trailing whitespace in the remaining name is stripped.
2. `assign_sections(sections, selected_candidates, main_candidates, selected_is_main) -> (assignments, warnings)`
   - **Inputs:**
     - `sections` uses the config shape from T10.
     - Each candidate is `(key, Tag)` in walk order, where `key` is any hashable value standing in for the parameter.
   - **Output:** `assignments` maps encoder number (1–16) to `key`.
   - **Rules:**
     1. A numbered tag claims its encoder if that encoder is in a section whose source matches the tag's track (`selected_tagged` for the Selected Track, `main_tagged` for the Main Track) and the encoder isn't already claimed. Otherwise add a warning and drop the tag.
     2. Unnumbered tags then fill the lowest free encoder in their track's tagged section(s), in walk order. Any left over add an "overflow" warning.
     3. Numbered tags are placed before unnumbered tags, so a later numbered tag can't be displaced by an earlier unnumbered one.
     4. When `selected_is_main` is true, `selected_candidates` are ignored. Main Track tags appear only in `main_tagged` sections.
     5. Encoders in `selected_sends` sections are never assigned here.

**Acceptance criteria**
- [ ] Tests for `parse_tag`:
  - `"!5 Cutoff"` → (5, "Cutoff")
  - `"!HPF"` → (None, "HPF")
  - `"!3D Width"` → (None, "3D Width")
  - `"!12"` → (12, "")
  - `"Cutoff"` → None
  - `"! Drive"` → (None, "Drive")
  - a custom prefix such as `"E16"` works
- [ ] Tests for `assign_sections` cover:
  - numbered placement;
  - a numbered tag outside its track's section (warning);
  - two tags claiming the same encoder (first in walk order wins, plus a warning);
  - unnumbered fill order;
  - overflow (warning);
  - the Main Track selected (encoders 1–8 empty);
  - no candidates.
- [ ] No imports outside the standard library.

**Depends on:** T1.

---

## T3: Pure: Labels and Title text

**Files:** `remote_scripts/OXI_E16_Selected/labels.py` (pure) and `tests/test_labels.py`.

**Description:**
- **`to_ascii(text)`:**
  1. NFKD-normalise (`unicodedata`);
  2. drop combining marks and non-ASCII;
  3. replace control characters with spaces;
  4. collapse repeated whitespace.
  - The result only contains bytes 0x20–0x7E.
- **`make_label(name, short_names) -> str`** (at most 4 characters), applying these steps in order:
  1. `to_ascii`, then strip.
  2. If the result is empty, return `""`.
  3. If the Short-name Table has a case-insensitive exact match, return the table value (ASCII-cleaned and cut to 4).
  4. If the name is 4 characters or fewer, return it unchanged (`HPF` → `HPF`).
  5. Otherwise abbreviate:
     - Split into words on space, `_` and `-`.
     - Four or more words: take the first letter of each of the first 4 words.
     - Fewer words: share the 4 characters between them (1 word gets 4; 2 words get 2+2; 3 words get 2+1+1). A word shorter than its share passes its spare characters to the other words (`"A-Reverb"` → `"ARvr"`, `"Filter Q"` → `"FltQ"`).
     - Within a word, take the first character, then the following consonants (not a, e, i, o or u, either case). Digits count as consonants.
     - If a word runs out of consonants, top up with its remaining letters, then (for names with no letters) any other characters.
     - The chosen characters keep their original order and case within the word (`"Drive"` → `"Driv"`, `"Audio"` → `"Audi"`).
- **`dedupe_labels(labels: dict[int, str]) -> dict[int, str]`:** where non-empty labels clash (case-sensitive), the lowest-numbered encoder keeps its label. Each later clash gets a number suffix `2`, `3` … `10` …: appended if the label is shorter than 4 (`"EQ"` → `"EQ2"`), otherwise replacing its last character(s) (`"Filt"` → `"Fil2"`, `"Fi10"`). A label that didn't clash is never changed, so generated labels skip any label already in use.
- **`make_title(track_name, is_main) -> str`:** `"Main"` when `is_main`, otherwise `to_ascii(track_name)` cut to 15 characters.

**Acceptance criteria**
- [ ] Tests for `make_label`:
  - `"Cutoff"` → `"Ctff"`
  - `"Filter Cutoff"` → `"FlCt"`
  - `"Filter Res"` → `"FlRs"`
  - `"HPF"` → `"HPF"`
  - `"Dry/Wet"` → 4 characters, no crash
  - `"Café Drive"` → ASCII only
  - an empty string → `""`
  - a Short-name Table hit
  - 5 or more words
- [ ] Test for `dedupe_labels`: two `"Filt"` labels become `"Filt"` and `"Fil2"`.
- [ ] Test for `make_title`: the Title is cut to 15 characters, and the Main Track gives `"Main"`.

**Depends on:** T1.

---

## T4: Pure: SysEx encoding and decoding

**Files:** `remote_scripts/OXI_E16_Selected/sysex.py` (pure) and `tests/test_sysex.py`.

**Description:**
- **Encoders:** `encode_label(idx0, text)`, `encode_value(idx0, value14)` and `encode_title(text)`, each returning `tuple[int, ...]` following the SysEx protocol table.
- **Decoder:** `decode(midi_bytes) -> Message | None`, which recognises `04` Hello and `05` Recall press and returns `None` for anything else, including other manufacturers and input that isn't a sequence (such as `None`).
- **Frame check:** `is_valid_frame(midi_bytes) -> bool`: starts `F0`, ends `F7`, and every byte between is 0x00–0x7F. T12 uses it on every outgoing message.
- **Validation:**
  - Text is cleaned with `labels.to_ascii`, stripped of surrounding spaces, and cut (4 for labels, 15 for titles) with no trailing space. Blank or whitespace-only text encodes as zero text bytes.
  - `value14` (int or float) is clamped to 0–16383, rounded half up, and split as `msb = v >> 7` and `lsb = v & 0x7F`. Bools, NaN and non-numbers raise `ValueError`.
  - `idx0` must be 0–15, otherwise `ValueError`. That is a programming error, not a runtime state.
- The manufacturer ID comes from a parameter that defaults to `0x7D`. A value outside 0x00–0x7F raises `ValueError` in every function, including `decode`.

**Acceptance criteria**
- [ ] A round-trip of the value bytes is tested.
- [ ] No byte outside 0x00–0x7F appears between F0 and F7.
- [ ] An empty or whitespace-only label encodes as `F0 7D 01 idx F7`.
- [ ] Float values round half up (`100.7` → 101), not truncate.
- [ ] `is_valid_frame` accepts every encoder output and rejects malformed frames.
- [ ] `decode` ignores messages that are too short or have the wrong ID.

**Depends on:** T1, T3.

---

## T5: Pure: Pick-up and double-press detection

**Files:**
- `remote_scripts/Faderfox_MX12_Mixer/pickup.py` (pure)
- `remote_scripts/Faderfox_MX12_Mixer/double_press.py` (pure, imported by both scripts; see note)
- `tests/test_pickup.py` and `tests/test_double_press.py`

**Description:**
- **`PickupControl`**: holds the state for one MX12 fader or pot.
  - **State:**
    - `hardware_position: int | None` (0–127);
    - `engaged: bool`;
    - `mode` (`"pickup"` or `"jump"`).
  - **`on_hardware_value(v, live_value_7bit) -> bool`** (should the value be applied to Live?):
    - Always record `hardware_position = v`.
    - In `jump` mode, apply.
    - In `pickup` mode, apply if any of these is true:
      - already engaged;
      - `abs(v - live) <= 1`;
      - the movement from the previous `hardware_position` to `v` crosses or touches `live`.
    - When it applies, set `engaged = True`.
  - **`on_live_changed_externally()`** sets `engaged = False`. The script calls it when the parameter changes from somewhere other than this control.
  - **`on_recalled()`** sets `engaged = True`.
- **`DoublePressDetector(window_seconds, clock=time.monotonic)`**:
  - `press() -> "first" | "double"`.
  - A second press within the window returns `"double"` and resets the detector.
  - A press after the window expires counts as a new `"first"`.

> Note: Remote Script folders are separate packages. The E16 script imports `double_press` from the MX12 package lazily. If that import fails, it falls back to a private copy. **Simpler alternative (preferred):** keep `double_press.py` duplicated in both packages, with a comment saying the files must stay identical, and a test that asserts the two files are byte-identical.

**Acceptance criteria**
- [ ] Pick-up tests cover:
  - no engagement far from Live's value;
  - engaging when the movement crosses Live's value in either direction;
  - engaging within ±1;
  - jump mode;
  - disengaging after an external change;
  - the first value after start (previous position unknown) engages only within ±1.
- [ ] Double-press tests use an injected fake clock: double inside the window, two firsts outside it, and three quick presses giving double then first.
- [ ] If the duplicated-file approach is used, a test asserts both copies of `double_press.py` are identical.

**Depends on:** T1.

---

## T6: MX12: Columns and track tracking

**Files:** `remote_scripts/Faderfox_MX12_Mixer/columns.py` (pure), `columns_watcher.py` (Live listeners), `log_once.py` (pure) and `config.py`.

**Description:**
- **Columns 1–11** are the first 11 Top-level Tracks: `[t for t in song.tracks if not t.is_grouped][:11]`. **Column 12** is `song.master_track`.
- `Columns` (pure) holds the current mapping. `ColumnsWatcher` (`@listens` on `song.tracks` and `song.visible_tracks`, per docs/adr/0002) schedules `Columns.update()` on the next tick, so callbacks never run inside a Live notification and a burst of notifications costs one update. Rebuilds cover adds, deletes, reorders and grouping changes; *verify* that regrouping fires the `tracks` listener.
- An unreadable or deleted track is skipped, never raised into Live.
- Fewer than 11 Top-level Tracks leaves the missing Columns as `None`.
- Folding or unfolding groups must not change the Columns.
- Anything that depends on the Columns (T7–T9) gets a callback after a rebuild. A failing callback is logged once (`log_once.OnceLogger`, `[Faderfox_MX12_Mixer]` prefix) and the others still run.
- `load_config()` falls back per setting: an invalid value uses its default and returns an error message for the surface to log. The CC mappings fall back together, so a partial fallback can't create clashes. It never raises.

**`config.py`**, documented inline, holds:
- `MIDI_CHANNEL = 2` (1–16 as shown on the device; converted to 0–15 in code);
- `NUM_TRACK_COLUMNS = 11`;
- `FADER_CCS` (25–36, Columns 1–12);
- `SEND_A_CCS` (1–11, Columns 1–11);
- `SEND_B_CCS` (13–23);
- `MUTE_BUTTON_CCS` (37–47);
- `SELECT_BUTTON_CCS` (49–60, Columns 1–12);
- `RECALL_PUSH_CC = 62`;
- `PICKUP_MODE = "pickup"`;
- `LED_ON = 127` and `LED_OFF = 0`;
- `DOUBLE_PRESS_SECONDS = 0.4`.

CC 12, 24, 48 and 61 are deliberately unclaimed so they stay available for Live's own MIDI Map mode; say so in a comment.

**Acceptance criteria**
- [ ] Reordering, adding, deleting or grouping tracks in Live updates the Columns without errors in `Log.txt`.
- [ ] A Set with 5 Top-level Tracks works, and Columns 6–11 are ignored silently.
- [ ] Folding or unfolding a group doesn't change which track fader 2 controls.

**Depends on:** T0, T1.

---

## T7: MX12: Faders and pots with Hardware Positions and Pick-up

**Files:** `remote_scripts/Faderfox_MX12_Mixer/surface.py` and `remote_scripts/Faderfox_MX12_Mixer/mixer_controls.py`.

**Description:**
- **Targets** (looked up again after each Columns rebuild):
  - faders 1–11: `track.mixer_device.volume`;
  - fader 12: `master_track.mixer_device.volume`;
  - top pots 1–11: `track.mixer_device.sends[0]`;
  - bottom pots 1–11: `track.mixer_device.sends[1]`.
  - A missing send (fewer returns than needed) means that control does nothing.
- **Do not use Live's native parameter mapping for these controls** (see the ADR). Receive the raw CC (the T0 method). For each control, run its `PickupControl` (T5), and when it applies, set the parameter:
  `param.value = param.min + (v / 127) * (param.max - param.min)`
- **Converting Live's value to 7-bit** for pick-up comparison:
  `round((param.value - param.min) / (param.max - param.min) * 127)`
- **Changes from elsewhere:** listen to each target parameter's `value`. When it changes and the change wasn't made by this script (use a re-entrancy flag set around our own writes), call `on_live_changed_externally()`.
- **Never send CC values back to faders or pots.**
- **Columns rebuilt:** keep each control's `hardware_position`, because the physical fader hasn't moved. Reset `engaged = False`, because the target may be a different track.
- **Parameters with automation:**
  - Normal moves follow Live's usual behaviour: writing to an automated parameter overrides it.
  - Only Hardware Recall (T9) skips automated parameters.

**Acceptance criteria**
- [ ] Each fader moves its Column's volume. Fader 12 moves Main volume.
- [ ] After the volume is changed with the mouse, moving the fader does nothing until it crosses Live's value, and then follows. `PICKUP_MODE = "jump"` applies straight away.
- [ ] No MIDI is sent to fader or pot CCs (check with a MIDI monitor).
- [ ] A Set with no return tracks gives no errors when the pots move.
- [ ] Reordering tracks keeps Hardware Positions, and the next move is subject to pick-up.
- [ ] `PICKUP_MODE` is validated against the allowed modes before any `PickupControl` is created; an invalid value logs one clear message and falls back to `"pickup"`.

**Depends on:** T5, T6.

---

## T8: MX12: Mute Row and Select Row with LED feedback

**Files:** `remote_scripts/Faderfox_MX12_Mixer/buttons.py`.

**Description:**
- **Buttons are momentary.** Act on value > 0 and ignore the release (value 0).
- **Mute Row** (buttons 1–11):
  - A press toggles `track.mute` for that Column.
  - LED: send `LED_ON` when unmuted and `LED_OFF` when muted, on the button's own CC and channel.
  - Listen to each Column track's `mute`.
- **Select Row** (buttons 1–12):
  - A press sets `song.view.selected_track` to the Column's track, or to `song.master_track` for button 12.
  - This must go through the normal Live API so that Push 3 and the E16 script follow through Live's own selection listener. No direct call to the E16 script.
  - LEDs are radio-style: only the button for the Column holding the Selected Track is lit. All are off when the Selected Track isn't in a Column (a return, a group child or a track beyond Column 11).
  - Listen to `song.view.selected_track`.
- **Empty Columns** (no track): the press does nothing and the LED is off.
- **When to send all LEDs:** at script start, after a Columns rebuild, and on Set load.

**Acceptance criteria**
- [ ] Muting with the mouse or Push updates the MX12 LED.
- [ ] Pressing Select button 3 selects Column 3 in Live, Push follows, and only LED 3 lights.
- [ ] Selecting a return track turns all 12 select LEDs off.
- [ ] Button 12 selects the Main Track and lights LED 12.

**Depends on:** T6.

---

## T9: MX12: Hardware Recall

**Files:**
- `remote_scripts/Faderfox_MX12_Mixer/recall.py`
- `remote_scripts/Faderfox_MX12_Mixer/__init__.py` (public function)

**Description:**
- **The script method `hardware_recall() -> RecallResult(applied, skipped_unknown, skipped_automated)`:** for every fader and pot control:
  - skip it if `hardware_position is None`;
  - skip it if the target is missing;
  - skip it if `param.automation_state != 0` (*verify* the values: 0 = none);
  - otherwise set the parameter from `hardware_position` and call `on_recalled()`.
- Log one summary line, for example `[Faderfox_MX12_Mixer] Hardware Recall: 20 applied, 3 unknown, 1 automated`.
- **Package-level function:** `__init__.py` exposes `def hardware_recall()`. It calls the active instance through a module-level reference that is set in the surface's constructor and cleared in `disconnect()`. It returns `None` when no instance is active.
- This is the cross-script entry point used by the E16 script (T13). Document it in a docstring as a public API, and don't rename it.
- **MX12 encoder push** (`RECALL_PUSH_CC`): a double press within `DOUBLE_PRESS_SECONDS` triggers `hardware_recall()` directly. A single press does nothing.

**Acceptance criteria**
- [ ] Move faders, change volumes with the mouse, then double-press the MX12 encoder: Live jumps to the fader positions.
- [ ] Controls not moved since Live started are left alone.
- [ ] Automated volumes are left alone, and their automation isn't disabled.
- [ ] Calling `hardware_recall()` from another package (`importlib.import_module("Faderfox_MX12_Mixer").hardware_recall()`) works while the script is loaded and returns `None` after it is removed from its slot.
- [ ] `DOUBLE_PRESS_SECONDS` is validated (a number of seconds above 0 and at most 5) before the `DoublePressDetector` is created; an invalid value logs one clear message and falls back to `0.4`.

**Depends on:** T5, T7.

---

## T10: E16: script skeleton, encoders and section mapping

**Files:** `remote_scripts/OXI_E16_Selected/surface.py`, `config.py`, `mapping.py` (pure) and `log_once.py` (pure; a copy of the MX12 one with the script name changed, kept in step by a test).

**Description:**

**`config.py`**, documented inline, holds:
- `MIDI_CHANNEL = 1`;
- `ENCODER_CCS` (1–16);
- `SECTIONS = [{"source": "selected_tagged", "encoders": range(1, 9)}, {"source": "main_tagged", "encoders": range(9, 13)}, {"source": "selected_sends", "encoders": range(13, 17)}]`;
- `TAG_PREFIX = "!"`;
- `SHORT_NAMES = {}`, with a commented example;
- `RECALL_TRIGGER_CC = 100`;
- `DOUBLE_PRESS_SECONDS = 0.4`;
- `SEND_SYSEX_VALUES = False`;
- `SYSEX_MANUFACTURER_ID = 0x7D`;
- `MX12_SCRIPT_PACKAGE = "Faderfox_MX12_Mixer"`.

Validate the config at start: each encoder appears in at most one section, and the sources are known. An invalid setting falls back to its factory default on its own (the dataclass holds literal factory values, never the user-edited constants) and is logged once; `ENCODER_CCS` and `RECALL_TRIGGER_CC` fall back together. `DOUBLE_PRESS_SECONDS` must be above 0 and at most 5. `load_config()` never raises.

**Mapping:**
- Create 16 absolute CC encoder elements. They use Live-native mapping (`connect_to`), so Live handles value feedback to the E16 rings by itself.
- On refresh:
  1. Gather the tagged candidates (walk order from the "Tag syntax" section above) for the Selected Track and the Main Track.
  2. Call `assign_sections` (T2).
  3. Connect each assigned encoder to its parameter.
  4. Connect `selected_sends` encoders to `selected_track.mixer_device.sends[i]` where that send exists.
  5. Release every other encoder and send CC value 0 on it, so its ring reads zero.
- Log `assign_sections` warnings (once each).

**Acceptance criteria**
- [ ] A track with macros `!HPF`, `!LPF` and `!5 Drive` shows HPF on encoder 1, LPF on 2 and Drive on 5. Turning them moves the macros, and moving the macros in Live moves the rings.
- [ ] A Main Track Rack with `!Glue` controls encoder 9 whatever track is selected.
- [ ] Selecting the Main Track blanks encoders 1–8 and 13–16 and keeps 9–12.
- [ ] A track with no devices, or with no tagged macros, gives blank rings and no `Log.txt` errors.
- [ ] Sends A–D follow the Selected Track. A Set with 2 return tracks leaves encoders 15–16 blank.

**Depends on:** T0, T2.

---

## T11: E16: refresh triggers and structure listeners

**Files:** `remote_scripts/OXI_E16_Selected/watch.py` and `remote_scripts/OXI_E16_Selected/surface.py`.

**Description:** The E16 must refresh (T10 mapping plus T12 labels and Title) when any of these happens:
- the Selected Track changes;
- the Selected Track's or Main Track's devices change (added, removed or reordered), including inside nested Rack chains (`devices` on tracks and chains, `chains` on Racks);
- a macro on either track is renamed (*verify* whether `DeviceParameter.name` can be listened to in Live 12; if not, find another signal and document it);
- `visible_macro_count` changes (*verify*);
- the Selected Track is renamed (for the Title);
- the number of return tracks changes;
- a Set is loaded or the script starts;
- the E16 sends Hello (T12).

**Implementation:**
- A single watcher that, on each rebuild, removes all its old listeners, walks both tracks and adds new ones.
- Rebuilds are batched: many notifications in one Live tick lead to one refresh, scheduled with the T0 timer facility.
- Listeners only read state and send MIDI.

**Acceptance criteria**
- [ ] Adding a Rack with a tagged macro to the Selected Track updates the E16 without reselecting the track.
- [ ] Renaming a macro to add or remove `!` updates the E16 (or, if the API makes this impossible, the limitation is documented in the README).
- [ ] Deleting a track that is being watched gives no errors.
- [ ] Moving 8 macros at once (for example a Rack variation recall) causes at most one refresh per tick.
- [ ] No listener stays attached to a track or device after it's deselected (check by logging the listener count in a debug build).

**Depends on:** T10.

---

## T12: E16: Labels, Title and Hello over SysEx

**Files:** `remote_scripts/OXI_E16_Selected/display.py` and `remote_scripts/OXI_E16_Selected/surface.py`.

**Description:**
- **On every refresh:**
  1. Build a Label for each of the 16 encoders (T3 `make_label` and `dedupe_labels`):
     - for a tagged encoder, from the tag's name;
     - for a send encoder, from the return track's name (for example "A-Reverb" becomes `ARvr`);
     - for an empty encoder, `""`.
  2. Send all 16 Label messages, then the Title (`make_title`).
- Only send what has changed since the last send, except on Hello, Set load or script start, when everything is resent.
- **When `SEND_SYSEX_VALUES` is true:** also send `02` Value messages, scaled from the parameter's position to 0–16383, on refresh and whenever a mapped parameter's value changes.
- **On incoming `04` Hello:** a full refresh and resend.

**Acceptance criteria**
- [ ] A MIDI monitor shows 16 label messages and 1 title message when the selected track changes, and only changed labels when a macro is renamed.
- [ ] Every outgoing SysEx message passes T4's byte validation.
- [ ] Sending `F0 7D 04 F7` to Live (for example from a MIDI utility) triggers a full resend.
- [ ] No value messages are sent while `SEND_SYSEX_VALUES = False`.

**Depends on:** T4, T11.

---

## T13: E16: Hardware Recall trigger and cross-script call

**Files:** `remote_scripts/OXI_E16_Selected/recall_trigger.py`.

**Description:**
- **Presses:** CC `RECALL_TRIGGER_CC` with value > 0, or an incoming `05` SysEx message, counts as one press. Use `DoublePressDetector` (T5).
- **First press:** send the Title `RECALL?`. If no second press comes within the window, restore the normal Title.
- **Double press:**
  1. Import `MX12_SCRIPT_PACKAGE` with `importlib.import_module` at press time, not at load time, because the load order of the two scripts isn't guaranteed.
  2. Call its `hardware_recall()`.
  3. Show the result in the Title for about 1.5 s, then restore the normal Title:
     - `Recalled <n>` on success;
     - `No MX12` if the import fails or the call returns `None`;
     - `Recall error` (plus a `Log.txt` traceback) if any other exception occurs.
- The CC used for the trigger must not be mapped to any parameter.

**Acceptance criteria**
- [ ] A single press on encoder 16 shows `RECALL?`, which returns to the track name after about 0.4 s.
- [ ] A double press runs Hardware Recall on the MX12 and shows `Recalled <n>`.
- [ ] With the MX12 script removed from its slot, a double press shows `No MX12` and nothing is raised into Live.
- [ ] The same behaviour through `F0 7D 05 F7`.
- [ ] `DOUBLE_PRESS_SECONDS` is validated (a number of seconds above 0 and at most 5) before the `DoublePressDetector` is created; an invalid value logs one clear message and falls back to `0.4`.

**Depends on:** T9, T12.

---

## T14: Lua: main E16 script

**Files:** `lua/e16_live.lua`.

**Description:** This script is attached to the E16 scene, and the encoders stay plain CC encoders. API reference: OXI E16 Lua docs (https://docs.oxiinstruments.com/oxi-e16-manual/lua-scripting/), plus a local v1.1.0 reference kept outside the repo.
- **Constants at the top:**
  - `LIVE_PAGE = 1`;
  - `USB_OUT = 3`, meaning USB1 according to the v1.1.0 reference. *Verify*; set to 0 (all outputs) if unsure;
  - `MFR = 0x7D`.
- **`controller.onSysex(bytes)`:**
  - Ignore the message unless `bytes[2] == MFR` and the current page (`controller.getPage()`) is `LIVE_PAGE`.
  - Cmd `0x01`: `slots.update(bytes[4] + 1, text)`, where the text is `string.char` of `bytes[5]` to `bytes[#bytes-1]`. An empty label is written as `""`; *verify* this shows blank rather than the default label, and if it doesn't, use `" "`.
  - Cmd `0x03`: `page.setTitle(text)`.
  - Ignore any other command, including `0x02`.
- **Hello:** `page.onInit()` sends Hello (`{0xF0, MFR, 0x04, 0xF7}`) if it starts on `LIVE_PAGE`.
- **`page.onPageChange(prev, curr)`:**
  - Leaving `LIVE_PAGE`: `slots.reset(i)` for i = 1–16, and `page.resetTitle()`.
  - Arriving at `LIVE_PAGE`: send Hello.
- **Size:** keep it small (target under 4,000 bytes after minifying), with comments explaining each API call.
- **Comment block at the top** listing every API function used, so it can be checked against the OXI App's bundled examples.

**Acceptance criteria**
- [ ] Uploads through the OXI App with no minifier warning (⚠).
- [ ] Selecting tracks in Live updates the labels and Title on page 1.
- [ ] Switching to page 2 shows page 2's own labels, not Live's. Switching back repaints Live's labels within a moment.
- [ ] Loading the scene while Live is running shows the correct labels without touching Live.

**Depends on:** T12 (for an end-to-end test; can be written in parallel).

---

## T15: Lua fallback script (script-assigned encoders)

**Files:** `lua/e16_live_script_encoders.lua`.

**Description:** Only needed if T17 finds that a scene can't mix plain CC encoders with a Lua script, or that encoder 16's push can't send its own CC. Everything in T14, plus:
- `--@assign id=1..16 abbr="E1".."E16" l=0 h=127` (16 assignments, dragged onto encoders 1–16 in the OXI App);
- `--@assign id=17 abbr="RCL" p=true` (the push action for encoder 16).
- **`controller.onEncoderTurn(enc)`:** for `enc.id` 1–16, call `midi.sendCC(USB_OUT, 0, enc.id, enc.scaled)` on channel 1, CC = id.
- **`controller.onEncoderPress(enc)`:** for `enc.id == 17`, send `{0xF0, MFR, 0x05, 0xF7}`.
- **Cmd `0x02` (Value):**
  - `controller.set(idx + 1, "v", (msb << 7) | lsb)`.
  - *Verify* that `controller.set` doesn't fire `onEncoderTurn`. If it does, ignore the turn event that follows a set for the same id, so values don't loop back to Live.
- **README note:** with this script, set `SEND_SYSEX_VALUES = True` in the E16 `config.py`.

**Acceptance criteria**
- [ ] With the fallback script and `SEND_SYSEX_VALUES = True`, turning encoders controls Live, and changes in Live move the rings.
- [ ] No feedback loop: one turn sends one CC.
- [ ] A double press of encoder 16 runs Hardware Recall.
- [ ] Under the size limit with no minifier warning.

**Depends on:** T12, T13, T14.

---

## T16: README and setup documentation

**Files:** `README.md`.

**Description:** Written for someone who has never written a Remote Script. Use clear headings, tables with header rows, plain UK English and no images without alt text. Sections:

1. **What it does:** a short summary with the default E16 layout table and the MX12 Column table. Link `GLOSSARY.md` for terms.
2. **Requirements:** Live 12 (Suite or Standard), macOS, an MX12, an E16 on firmware 1.0.1 or later with Lua support, and Push 3 (optional).
3. **Install:** clone the repo, then *symlink* (for development) or *copy* each folder from `remote_scripts/` into `~/Music/Ableton/User Library/Remote Scripts/`. Give the exact `ln -s` commands using `"$(pwd)"` and `~/`. Restart Live. Remove any old Faderfox Universal script from the MX12's slot.
4. **Live settings** (Settings → Link, Tempo & MIDI):
   - one Control Surface slot per device, with input and output both set to that device's port (E16: its USB1 port);
   - in the MIDI Ports list, **Remote** on and **Track** off for both devices' inputs and outputs;
   - Push 3 keeps its own slot.
5. **MX12 setup 2**, a step-by-step table:
   - channel 2;
   - CC numbers per the "Settled facts" table;
   - faders and pots in **jump** mode, with a link to the ADR explaining why this goes against Faderfox's own advice;
   - all buttons momentary (`btn`), sending 127 on press and 0 on release, LED mode **EHt**;
   - encoder push CC 62, momentary.
   - Explain Hardware Recall and the shift + green 12 snapshot ("press once after starting Live to tell the script where your faders are").
6. **E16 scene setup in the OXI App:**
   - page 1, encoders 1–16 on CC Abs, channel 1, CC 1–16, range 0–127;
   - encoder 16 push sends CC 100 on channel 1;
   - attach `lua/e16_live.lua` to the scene;
   - when to use the fallback script instead.
7. **Tagging macros:** the `!` and `!5` syntax, the Encoder Sections, examples, and how Labels are made, with the Short-name Table in config.
8. **Configuration:** where each `config.py` is and what each setting does.
9. **Troubleshooting:**
   - Tail the log with `tail -f ~/Library/Preferences/Ableton/Live\ 12.*/Log.txt`. *Verify* the folder pattern on a current Live 12 install.
   - Use `grep -E "OXI_E16_Selected|Faderfox_MX12_Mixer"` to filter it.
   - What a clean start looks like.
   - Common errors (script not listed, which means a wrong folder name or a syntax error; no LED feedback, which means Track/Remote are set wrong or the LED mode isn't EHt; blank E16 labels, which means the Lua script isn't attached, you're on the wrong page or the USB port is wrong).
   - Reloading a script without restarting Live: deselect and reselect it in its Control Surface slot.
10. **Things to check on your hardware:** the T17 list.
11. **Development:** run the tests with `python3 -m unittest discover tests`; the project layout; the glossary and ADRs.
12. **Licence:** MIT. Faderfox and OXI are trademarks of their owners, and this project is not affiliated with them.

**Acceptance criteria**
- [ ] A new user can go from cloning the repo to working controllers using only the README.
- [ ] No personal paths or names (run the T1 grep).
- [ ] Every config setting mentioned matches the actual `config.py` files.

**Depends on:** T6 to T15 (draft earlier, finalise last).

---

## T17: Hardware verification (manual QA)

**Description:** Check the unconfirmed assumptions on the real devices. Record the results in the README's "Things to check" section, and fix the code or config where an assumption was wrong.

**Checklist**
- [ ] Is the MX12's grey button row the top row (Mute Row) and the green row the bottom row (Select Row)? If not, swap `MUTE_BUTTON_CCS` and `SELECT_BUTTON_CCS` in config.
- [ ] Does the MX12 snapshot (shift + green 12) include the faders, and in jump mode with no fader feedback, does it send the physical positions? (Check with a MIDI monitor.)
- [ ] Can one E16 scene mix plain CC encoders with a label-only Lua script? If not, switch to T15.
- [ ] Can encoder 16's push send its own CC (CC 100) while its turn sends CC 16? If not, use T15's push action.
- [ ] Does incoming CC move the E16 rings in normal mode? (Expected: yes.)
- [ ] The E16 USB port names on macOS, and which one Live should use. Is Lua output 3 actually USB1?
- [ ] The Lua size limit (4,000 or 8,000 bytes) as shown by the OXI App counter.
- [ ] Does `slots.update(i, "")` show a blank label?
- [ ] Does `DeviceParameter.name` fire listeners when a macro is renamed?
- [ ] A full session check: select tracks from the mouse, from Push 3 and from the MX12, and confirm the E16 follows each time. Run a Hardware Recall. Then check `Log.txt` is free of tracebacks.

**Depends on:** T14 (and T9 and T13 for the recall items).

---

## T18 (stretch goal): Show when MX12 faders don't match Live

**Description:** Optionally, briefly flash a Column's Select Row LED when that Column's fader or pots have a known Hardware Position more than a configurable threshold away from Live's value. It must never hide which track is selected; for example, the selected Column's LED stays solid. Off by default (`SHOW_DRIFT = False`).

**Acceptance criteria**
- [ ] When enabled, changing a Column's volume with the mouse makes that Column's LED flash until the fader is picked up or recalled.
- [ ] The selected Column's LED is always solid.
- [ ] When disabled, behaviour is exactly the same as without this task.

**Depends on:** T7 and T8. Not part of version 1.

---

## T19: E16: Overbridge (Syntakt) parameters from Voice Tracks

**Spec of record:** GitHub issue #39 (built in PR #40). Decision: [`docs/adr/0003-overbridge-direct-parameter-mapping.md`](docs/adr/0003-overbridge-direct-parameter-mapping.md). This entry is a summary for orientation, so change the issue first if the behaviour changes.

**Files:** `remote_scripts/OXI_E16_Selected/overbridge.py` (pure), plus changes to `config.py`, `mapping.py`, `tags.py`, `display.py`, `watch_targets.py`, `watch.py`, `surface.py` and the matching tests.

**Description:**
- **Tracks:** the Overbridge Host Track is named `Overbridge` (case-insensitive); a Voice Track's name starts with `ST ` (`ST T1`, `ST T1 Kick`). Live's `#` or track-number prefix is ignored on both.
- **Parameters:** a voice's parameters are the host plug-in's configured parameters whose names start with the parameter prefix (voice name, then its first word, or an `OVERBRIDGE_VOICES` override) plus a separator. They fill free Selected Track encoders after Rack Tagged Parameters, ordered by `OVERBRIDGE_PARAMETER_ORDER`.
- **Modes:** `OVERBRIDGE_MODES` hides the parameters that don't apply to a voice's mode parameter setting (`T1 Amp Mode`: `0.00` AHD hides sustain and release, `1.00` ADSR hides hold). The mode parameter is never mapped.
- **Labels:** `OVERBRIDGE_SHORT_NAMES` (Syntakt names such as `Freq`, `Res`, `Fdep`) applies only to Overbridge encoders. `SHORT_NAMES` stays empty and wins where both match.
- **Refresh:** the watcher re-reads when `Song.tracks`, the host's `name` or `devices`, the Selected Track's name or the mode parameter's `value` change. Overflow and no-match problems are logged once.

**Not in version 1:** configuring the plug-in's parameter list automatically (Live has no API), auto-discovering voices, and re-reading when an unselected track is renamed to `Overbridge`.

**Acceptance criteria:** see issue #39. Live checks are tracked in `#31` and hardware checks in `#18`.

**Depends on:** T10, T11, T12.

---

## Suggested order

T0 and T1 → T2, T3, T4 and T5 (in parallel, pure) → T6 → T7, T8 → T9 → T10 → T11 → T12 → T13 → T14 → T15 (only if needed) → T16 → T17. T18 comes later. T19 (Overbridge) builds on T10–T12 and is independent of the MX12 tasks.
