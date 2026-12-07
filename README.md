# Faderfox MX12 + OXI E16 for Ableton Live 12

Vibe coded, not serious work. Expect mistakes.

Two Ableton Live 12 Remote Scripts (plus a companion Lua script for the OXI E16) designed to work alongside an Ableton Push 3 in a fixed 12-Column Live Set:

- **`Faderfox_MX12_Mixer`** gives global mixer control across the first 11 Top-level Tracks and the Main Track, with hardware-truth Pick-up, Mute Row and Select Row LED feedback, and Hardware Recall.
- **`OXI_E16_Selected`** maps Tagged Parameters on the Selected Track and Main Track, plus Selected Track Sends A–D, with live OLED Labels and Title updates over SysEx and a double-press Hardware Recall trigger.

See [`GLOSSARY.md`](GLOSSARY.md) for the exact terms used throughout this guide and the codebase.

---

## 1. What it does

### Default OXI E16 layout

| Encoders | Encoder Section | Controls | Notes |
| --- | --- | --- | --- |
| 1–8 | `selected_tagged` | Tagged Parameters on the Selected Track | Blank when the Selected Track is the Main Track |
| 9–12 | `main_tagged` | Tagged Parameters on the Main Track | Always shown, whatever track is selected |
| 13–16 | `selected_sends` | Sends A–D of the Selected Track | Blank where a return track does not exist (the Main Track has no sends) |
| Encoder 16 push | Hardware Recall trigger | Double-press Hardware Recall on the MX12 | Shows `RECALL?` on first press, then `Recalled <n>` / `No MX12` / `Recall error` |

### Default Faderfox MX12 layout

Columns 1–11 always follow the first 11 **Top-level Tracks** in Live's Set order (Group Tracks count as one Column; child tracks inside a group are never Columns, whether folded or unfolded). Column 12 is always the **Main Track**.

| MX12 control | Columns 1–11 | Column 12 (Main Track) | Notes |
| --- | --- | --- | --- |
| Top pots | Send A (CC 1–11) | Unclaimed (CC 12) | Pick-up mode; no feedback sent back to pots |
| Bottom pots | Send B (CC 13–23) | Unclaimed (CC 24) | Pick-up mode; no feedback sent back to pots |
| Faders | Track volume (CC 25–35) | Main volume (CC 36) | Pick-up mode; no feedback sent back to faders |
| Grey buttons (Mute Row) | Toggle track mute (CC 37–47) | Unclaimed (CC 48) | LED on when unmuted, off when muted |
| Green buttons (Select Row) | Select track (CC 49–59) | Select Main Track (CC 60) | Radio LEDs; all off when Selected Track is outside Columns 1–12 |
| Encoder turn | — | Unclaimed (CC 61) | Free for Live's MIDI Map mode |
| Encoder push | — | Hardware Recall (CC 62) | Double press within 0.4 s recalls known Hardware Positions |

CC 12, 24, 48 and 61 are deliberately unclaimed so they remain free for Live's own MIDI Map mode.

---

## 2. Requirements

- **Ableton Live 12** (Suite or Standard) on **macOS**
- **Faderfox MX12**
- **OXI E16** running **firmware 1.0.1 or later** with Lua scripting support, plus the **OXI App** for loading the scene and Lua script
- **Ableton Push 3** (optional — works alongside both scripts automatically through Live's normal track selection)

---

## 3. Install

1. Clone this repository:

   ```bash
   git clone https://github.com/jamesbrittan/ableton-control-scripts.git
   cd ableton-control-scripts
   ```

2. Create Live's User Library `Remote Scripts` folder if it does not already exist, then either **symlink** the two script folders (recommended if you plan to pull updates or edit `config.py` in the repo) or **copy** them.

   **Option A — Symlink (for development):**

   ```bash
   mkdir -p ~/Music/Ableton/User\ Library/Remote\ Scripts
   ln -s "$(pwd)/remote_scripts/Faderfox_MX12_Mixer" ~/Music/Ableton/User\ Library/Remote\ Scripts/Faderfox_MX12_Mixer
   ln -s "$(pwd)/remote_scripts/OXI_E16_Selected" ~/Music/Ableton/User\ Library/Remote\ Scripts/OXI_E16_Selected
   ```

   **Option B — Copy:**

   ```bash
   mkdir -p ~/Music/Ableton/User\ Library/Remote\ Scripts
   cp -R remote_scripts/Faderfox_MX12_Mixer ~/Music/Ableton/User\ Library/Remote\ Scripts/
   cp -R remote_scripts/OXI_E16_Selected ~/Music/Ableton/User\ Library/Remote\ Scripts/
   ```

3. **Restart Ableton Live.** (Live scans `Remote Scripts` on startup.)
4. If you previously used Faderfox's Universal Remote Script for the MX12, **remove it from its Control Surface slot** so it does not compete with `Faderfox_MX12_Mixer`.

---

## 4. Live settings

Open **Settings → Link, Tempo & MIDI** in Live 12.

### Control Surface slots

Assign one Control Surface slot per controller:

| Control Surface | Input | Output |
| --- | --- | --- |
| `Faderfox_MX12_Mixer` | Faderfox MX12 port | Faderfox MX12 port |
| `OXI_E16_Selected` | OXI E16 **USB1** port | OXI E16 **USB1** port |
| Push 3 (if used) | Keeps its own slot | Keeps its own slot |

### MIDI Ports

In the **MIDI Ports** table further down the same settings page, set both devices' inputs and outputs as follows:

| Port | Track | Sync | Remote |
| --- | --- | --- | --- |
| MX12 Input & Output | **Off** | Off | **On** |
| E16 USB1 Input & Output | **Off** | Off | **On** |

- **Remote On** lets the Remote Scripts receive controller MIDI and send LED / SysEx feedback.
- **Track Off** prevents mixer and encoder CCs from being recorded into MIDI clips or forwarded to instruments.

---

## 5. MX12 setup 2

Configure **setup 2** on the Faderfox MX12 on **MIDI channel 2** as follows:

| Control group | Channel | CC numbers | Mode | Values / LED mode |
| --- | --- | --- | --- | --- |
| Top pots 1–12 | 2 | 1–12 (1–11 used; 12 free) | **jump** | 0–127 |
| Bottom pots 1–12 | 2 | 13–24 (13–23 used; 24 free) | **jump** | 0–127 |
| Faders 1–12 | 2 | 25–36 | **jump** | 0–127 |
| Grey buttons 1–12 (Mute Row) | 2 | 37–48 (37–47 used; 48 free) | Momentary (`btn`) | 127 on press, 0 on release; LED mode **EHt** |
| Green buttons 1–12 (Select Row) | 2 | 49–60 | Momentary (`btn`) | 127 on press, 0 on release; LED mode **EHt** |
| Encoder turn | 2 | 61 (unclaimed) | Any | Free for Live MIDI Map |
| Encoder push | 2 | 62 | Momentary (`btn`) | 127 on press, 0 on release |

### Why faders and pots must be in jump mode

Faderfox's own quick-start guide recommends putting faders and pots in *snap* mode. **Do not use snap mode with this script.** Put them in **jump** mode instead: the script tracks every physical **Hardware Position** itself, applies its own software **Pick-up**, and deliberately sends no value feedback back to the faders or pots. See [`docs/adr/0001-mx12-hardware-is-truth.md`](docs/adr/0001-mx12-hardware-is-truth.md) for the full reasoning.

### Hardware Recall and the startup snapshot

- Because Live cannot read physical fader positions on startup, each fader and pot starts with an *unknown* Hardware Position until it moves or is reported.
- **Press `shift + green 12` on the MX12 once after starting Live** to send a snapshot that tells the script where all your physical faders and pots are sitting.
- Whenever you want Live to jump back to match your physical MX12 controls, **double-press the MX12 encoder push (CC 62)** or **double-press encoder 16 on the E16** within `0.4` seconds. Hardware Recall pushes every known Hardware Position onto Live while skipping unknown controls and any automated parameters (so automation is never silently overridden).

---

## 6. E16 scene setup in the OXI App

Set up a scene for Ableton Live in the **OXI App**:

1. On **Page 1**, configure encoders **1–16** as:
   - Type: **CC Abs**
   - MIDI channel: **1**
   - CC numbers: **1–16** (encoder 1 → CC 1, …, encoder 16 → CC 16)
   - Range: **0–127**
2. Configure **encoder 16 push** as a momentary CC sending **CC 100** on **channel 1** (value `127` on press, `0` on release).
3. Attach [`lua/e16_live.lua`](lua/e16_live.lua) to the scene. This script keeps encoders 1–16 as plain CC encoders (so Live's native CC feedback drives the LED rings), updates the OLED Labels and Title from incoming SysEx on Page 1, resets overlays when leaving Page 1, and sends a `04` Hello message on scene load or return to Page 1 so Live repaints everything.

### When to use the fallback Lua script instead

If testing on your E16 (see [Things to check on your hardware](#10-things-to-check-on-your-hardware)) shows that an E16 scene cannot mix plain CC encoders with a label-only Lua script, or that encoder 16's push cannot send CC 100 independently of its turn CC, use the fallback script-encoder Lua script instead (tracked in issue `#16` / T15) and set `SEND_SYSEX_VALUES = True` in `remote_scripts/OXI_E16_Selected/config.py`. With `SEND_SYSEX_VALUES = True`, `OXI_E16_Selected` also sends 14-bit `02` Value SysEx messages (`0–16383`) on refresh and parameter changes, and accepts incoming `05` Recall press SysEx messages identically to CC 100.

---

## 7. Tagging macros

`OXI_E16_Selected` only maps Rack macros whose name starts with `TAG_PREFIX` (default `!`). Untagged macros are ignored so they stay cleanly available on Push 3.

### Tag syntax

- **Unnumbered tag:** `!` followed by the macro name — for example `!HPF`, `!Drive`, or `!3D Width` (unnumbered because the digit `3` is not followed by a space).
- **Numbered tag:** `!` followed by 1 or 2 digits, then whitespace (or the end of the name) — for example `!5 Filter Cutoff` pins the macro to encoder 5 with name `Filter Cutoff`, and `!12` pins it to encoder 12 with an empty name.
- **Placement order:** Numbered tags are placed first (provided the encoder number belongs to that track's Encoder Section and is not already taken). Unnumbered tags then fill the lowest free encoders in walk order: track devices left to right, each Rack's visible macros in order, then nested Rack chains recursively.
- **Section rules:** A Tagged Parameter on the Selected Track can only land in `selected_tagged` (default encoders 1–8), and a Tagged Parameter on the Main Track can only land in `main_tagged` (default encoders 9–12). Selecting the Main Track leaves encoders 1–8 and 13–16 blank, keeps 9–12 mapped, and sets the OLED Title to `Main`.

### Examples

| Where in Live | Macro / return track name | Lands on | OLED Label |
| --- | --- | --- | --- |
| Selected Track Rack | `!HPF` | Encoder 1 (first free in 1–8) | `HPF` |
| Selected Track Rack | `!Filter` | Encoder 2 | `Fltr` |
| Selected Track Rack | `!Filter` (second clash) | Encoder 3 | `Flt2` |
| Selected Track Rack | `!5 Filter Cutoff` | Encoder 5 (pinned) | `FlCt` (or `Cut` via `SHORT_NAMES`) |
| Main Track Rack | `!Glue` | Encoder 9 (first free in 9–12) | `Glue` |
| Return Track A | `A-Reverb` | Encoder 13 (`selected_sends`) | `ARvr` |
| Return Track B | `B-Delay` | Encoder 14 (`selected_sends`) | `BDly` |

### How Labels and the Short-name Table work

1. Each name is normalised to printable 7-bit ASCII (accented characters such as `é` become `e`).
2. If the name matches an entry in `SHORT_NAMES` in `remote_scripts/OXI_E16_Selected/config.py` (case-insensitively), that hand-picked 4-character Label is used straight away.
3. Otherwise, names of 4 characters or fewer are kept as-is, and longer names are automatically shortened to 4 characters by keeping the first letter and consonants of each word (splitting on spaces, underscores and hyphens).
4. If two encoders end up with the same Label, the lowest-numbered encoder keeps it and later clashes get a numeric suffix (`2`, `3`, …) without colliding with any existing Label.

Example `SHORT_NAMES` entry in `remote_scripts/OXI_E16_Selected/config.py`:

```python
SHORT_NAMES: dict[str, str] = {
    "Filter Cutoff": "Cut",
    "Dry/Wet": "Mix",
}
```

---

## 8. Configuration

Each script keeps its user-editable settings at the top of its own `config.py`. Both scripts validate every setting on startup: if a value is invalid, the script logs one clear warning to `Log.txt` and falls back to the factory default for that setting (or coupled CC group) while keeping your other valid settings.

### `remote_scripts/Faderfox_MX12_Mixer/config.py`

| Setting | Default | Description |
| --- | --- | --- |
| `MIDI_CHANNEL` | `2` | MIDI channel (1–16) as shown on the MX12 |
| `NUM_TRACK_COLUMNS` | `11` | Number of Top-level Track Columns (Column 12 is always the Main Track) |
| `FADER_CCS` | `tuple(range(25, 37))` (CC 25–36) | Fader CCs for Columns 1–11 volume and Column 12 Main volume |
| `SEND_A_CCS` | `tuple(range(1, 12))` (CC 1–11) | Top pot CCs for Columns 1–11 Send A (CC 12 unclaimed) |
| `SEND_B_CCS` | `tuple(range(13, 24))` (CC 13–23) | Bottom pot CCs for Columns 1–11 Send B (CC 24 unclaimed) |
| `MUTE_BUTTON_CCS` | `tuple(range(37, 48))` (CC 37–47) | Mute Row button CCs for Columns 1–11 (CC 48 unclaimed) |
| `SELECT_BUTTON_CCS` | `tuple(range(49, 61))` (CC 49–60) | Select Row button CCs for Columns 1–11 and Column 12 Main Track |
| `RECALL_PUSH_CC` | `62` | Encoder push CC for double-press Hardware Recall (CC 61 unclaimed) |
| `PICKUP_MODE` | `"pickup"` | `"pickup"` (wait to cross Live's value) or `"jump"` (apply straight away) |
| `LED_ON` | `127` | CC value sent to light an MX12 button LED |
| `LED_OFF` | `0` | CC value sent to turn off an MX12 button LED |
| `DOUBLE_PRESS_SECONDS` | `0.4` | Maximum gap in seconds (> 0, ≤ 5) between two recall presses |

### `remote_scripts/OXI_E16_Selected/config.py`

| Setting | Default | Description |
| --- | --- | --- |
| `MIDI_CHANNEL` | `1` | MIDI channel (1–16) as shown on the E16 |
| `ENCODER_CCS` | `tuple(range(1, 17))` (CC 1–16) | Absolute CC numbers for E16 encoders 1–16 |
| `SECTIONS` | `selected_tagged` (1–8), `main_tagged` (9–12), `selected_sends` (13–16) | Encoder Section layout; each encoder 1–16 may appear in at most one section |
| `TAG_PREFIX` | `"!"` | Prefix marking a Rack macro as a Tagged Parameter |
| `SHORT_NAMES` | `{}` | Short-name Table mapping full parameter names to hand-picked 4-character Labels |
| `RECALL_TRIGGER_CC` | `100` | Momentary CC for encoder 16 push Hardware Recall (must not clash with `ENCODER_CCS`) |
| `DOUBLE_PRESS_SECONDS` | `0.4` | Maximum gap in seconds (> 0, ≤ 5) for a double press and `RECALL?` prompt |
| `SEND_SYSEX_VALUES` | `False` | Keep `False` with `lua/e16_live.lua`; set `True` only with the fallback script-encoder Lua |
| `SYSEX_MANUFACTURER_ID` | `0x7D` | 7-bit SysEx manufacturer ID (`0x00–0x7F`) shared with the E16 Lua script |
| `MX12_SCRIPT_PACKAGE` | `"Faderfox_MX12_Mixer"` | Folder (Python package) name of the MX12 Remote Script called on Hardware Recall |

---

## 9. Troubleshooting

### Watching Live's log

Live 12 writes Remote Script logs and Python tracebacks to `~/Library/Preferences/Ableton/Live 12.<version>/Log.txt`. Follow both scripts in Terminal with:

```bash
tail -f ~/Library/Preferences/Ableton/Live\ 12.*/Log.txt | grep -E "OXI_E16_Selected|Faderfox_MX12_Mixer"
```

If you have several Live 12 point-release folders under `~/Library/Preferences/Ableton/`, replace `Live\ 12.*` with your current version folder (for example `Live\ 12.4.7`) so `tail` only watches the active log.

### What a clean start looks like

```text
RemoteScriptMessage: [Faderfox_MX12_Mixer] Started.
RemoteScriptMessage: [OXI_E16_Selected] Started.
```

A successful Hardware Recall logs a single summary line, for example:

```text
RemoteScriptMessage: [Faderfox_MX12_Mixer] Hardware Recall: 20 applied, 3 unknown, 1 automated
```

### Common problems

| Symptom | Likely cause and fix |
| --- | --- |
| Script does not appear in Live's Control Surface list | Folder name is wrong, symlink points to a missing path, or `config.py` / a script file has a Python syntax error. Check unfiltered `Log.txt` for `Traceback` or `SyntaxError` lines and restart Live. |
| No LED feedback on the MX12 | Output port is not set on the Control Surface slot, **Remote** is off in MIDI Ports, or the MX12 buttons are not set to LED mode **EHt**. |
| Blank or stuck E16 OLED Labels / Title | `lua/e16_live.lua` is not attached to the scene, the E16 is not on Page 1, the wrong E16 USB port is selected in Live (should be USB1), `USB_OUT` in `lua/e16_live.lua` does not reach Live, or `SYSEX_MANUFACTURER_ID` differs between `config.py` and `MFR` in the Lua script. |
| `No MX12` shown on the E16 after double-pressing recall | `Faderfox_MX12_Mixer` is not loaded in a Control Surface slot, or `MX12_SCRIPT_PACKAGE` in E16 `config.py` does not match its folder name. |
| Rack macro renames do not update Labels automatically | Check whether Live 12 fired `DeviceParameter.name` listeners in `Log.txt`; if Live does not expose rename listeners on your version, switching tracks or leaving and returning to Page 1 on the E16 forces a full refresh. |

### Reloading a script without restarting Live

To reset a script's state or reconnect its MIDI listeners without restarting Live, open **Settings → Link, Tempo & MIDI**, set that script's Control Surface slot to **None**, and then select the script again (check `Log.txt` for `Disconnected.` followed by `Started.`). Because Live's embedded Python keeps imported modules cached in `sys.modules`, restart Live after editing `config.py` or a script `.py` file so your changes take effect.

---

## 10. Things to check on your hardware

Before trusting the setup on stage or in a session, verify these hardware and Live 12 assumptions (tracked in issue `#18` / T17) and record any adjustments needed:

- [ ] Is the MX12's grey button row the top row (Mute Row) and the green row the bottom row (Select Row)? If not, swap `MUTE_BUTTON_CCS` and `SELECT_BUTTON_CCS` in `remote_scripts/Faderfox_MX12_Mixer/config.py`.
- [ ] Does the MX12 snapshot (`shift + green 12`) include the faders, and in jump mode with no fader feedback, does it send the physical positions? (Check with a MIDI monitor.)
- [ ] Can one E16 scene mix plain CC encoders with the label-only `lua/e16_live.lua` script? If not, switch to the fallback script (T15) with `SEND_SYSEX_VALUES = True`.
- [ ] Can encoder 16's push send its own CC (CC 100) while its turn sends CC 16? If not, use the fallback script's `05` SysEx push action.
- [ ] Does incoming CC from Live move the E16 LED rings in normal mode? (Expected: yes.)
- [ ] Confirm the E16 USB port names on macOS, which port Live should use, and whether `USB_OUT = 3` in `lua/e16_live.lua` is actually USB1 (set `USB_OUT = 0` to broadcast if needed).
- [ ] Check the Lua minified byte limit (4,000 or 8,000 bytes) shown by the OXI App counter.
- [ ] Confirm `slots.update(i, "")` blanks an E16 OLED Label rather than showing its default abbreviation (switch to `" "` in `lua/e16_live.lua` if needed).
- [ ] Confirm `DeviceParameter.name` fires listeners in Live 12 when a Rack macro is renamed.
- [ ] Run a full session check: select tracks from the mouse, Push 3 and MX12 Select Row and confirm the E16 follows every time; run a Hardware Recall from both controllers; confirm `Log.txt` is free of tracebacks.

---

## 11. Development

### Running the tests

Pure logic modules import only the Python standard library (never `Live` or `ableton`) so they run directly outside Live with Python 3.11+:

```bash
python3 -m unittest discover tests
```

To syntax-check the companion Lua script (if `luac` is installed):

```bash
luac -p lua/e16_live.lua
```

### Project layout

| Path | Contents |
| --- | --- |
| `remote_scripts/Faderfox_MX12_Mixer/` | MX12 Remote Script (Columns 1–12, Pick-up, Mute/Select Rows, Hardware Recall) |
| `remote_scripts/OXI_E16_Selected/` | E16 Remote Script (Tagged Parameters, Encoder Sections, Sends A–D, SysEx Labels/Title, recall trigger) |
| `lua/e16_live.lua` | Companion OXI E16 Lua scene script (Labels, Title, page cleanup, `04` Hello) |
| `tests/` | `unittest` suite for all pure Python modules |
| [`GLOSSARY.md`](GLOSSARY.md) | Canonical domain terminology used across code and docs |
| [`CODING_STANDARDS.md`](CODING_STANDARDS.md) | Coding rules and review heuristics |
| [`docs/adr/`](docs/adr/) | Architecture Decision Records ([`0001-mx12-hardware-is-truth.md`](docs/adr/0001-mx12-hardware-is-truth.md), [`0002-framework-choice.md`](docs/adr/0002-framework-choice.md)) |

---

## 12. Licence

Released under the **MIT Licence** — see [`LICENSE`](LICENSE).

Faderfox and OXI are trademarks of their respective owners. This project is independent and is not affiliated with or endorsed by Faderfox, OXI Instruments or Ableton.
