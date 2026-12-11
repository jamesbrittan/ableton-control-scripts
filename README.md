# Faderfox MX12 + OXI E16 for Ableton Live 12

Vibe coded, not serious work. Expect mistakes.

Two Ableton Live 12 Remote Scripts (plus a companion Lua script for the OXI E16) designed to work alongside an Ableton Push 3 in a fixed 12-Column Live Set:

- **`Faderfox_MX12_Mixer`** gives global mixer control across the first 11 Top-level Tracks and the Main Track, with hardware-truth Pick-up, Mute Row and Select Row LED feedback, Grey 12 Shift-select (pinning the E16), and Hardware Recall.
- **`OXI_E16_Selected`** maps Tagged Parameters on the Selected Track and Main Track, plus Selected Track Sends A–D, with live OLED Labels and Title updates over SysEx and optional encoder push track jumps. When a Syntakt Voice Track is selected it also maps that voice's Overbridge plug-in parameters (see [Overbridge voices](#overbridge-voices-elektron-syntakt)).

See [`GLOSSARY.md`](GLOSSARY.md) for the exact terms used throughout this guide and the codebase.

---

## 1. What it does

### Default OXI E16 layout

| Encoders | Encoder Section | Controls | Notes |
| --- | --- | --- | --- |
| 1–8 | `selected_tagged` | Tagged Parameters on the Selected Track | Expands to all 16 encoders on tracks in `FULL_LAYOUT_TRACKS` (default `FX Bus`); Return Tracks mirror `RETURN_TRACK_MIRROR_TRACK` (default `FX Bus`) while keeping their own Title; Main Track shows Main Track Tagged Parameters across 1–16 (`MAIN_SELECTED_SECTIONS`) |
| 9–12 | `main_tagged` | Main Track encoders in `MAIN_GLOBAL_ENCODERS` (default 1–4) | Mirrors Main Track's Row 1 (encoders 1–4) onto encoders 9–12 on normal tracks; expands to encoders 1–16 on the Main Track; omitted on `FULL_LAYOUT_TRACKS` and mirrored Return Tracks |
| 13–16 | `selected_sends` | Sends A–D of the Selected Track | Blank where a return track does not exist; omitted on the Main Track, `FULL_LAYOUT_TRACKS` and mirrored Return Tracks |

**Encoder pushes (optional direct track jumps):** Pushing any E16 encoder jumps Live's Selected Track regardless of which track is currently focused (and unpins the E16 if it was pinned via MX12 Grey 12):

- **Encoders 1–14:** Jump to Top-level Tracks 1–14 (excluding group children, matching MX12 Column order)
- **Encoder 15:** Jump to `FX Bus`
- **Encoder 16:** Jump to the Main Track

### Default Faderfox MX12 layout

Columns 1–11 always follow the first 11 **Top-level Tracks** in Live's Set order (Group Tracks count as one Column; child tracks inside a group are never Columns, whether folded or unfolded). Column 12 is always the **Main Track**.

| MX12 control | Columns 1–11 | Column 12 (Main Track) | Notes |
| --- | --- | --- | --- |
| Top pots | Send A (CC 1–11) | Unclaimed (CC 12) | Pick-up mode; no feedback sent back to pots |
| Bottom pots | Send B (CC 13–23) | Unclaimed (CC 24) | Pick-up mode; no feedback sent back to pots |
| Faders | Track volume (CC 25–35) | Main volume (CC 36) | Pick-up mode; no feedback sent back to faders |
| Grey buttons (Mute Row) | Toggle track mute (CC 37–47) | Shift / E16 Pin (CC 48) | Columns 1–11: LED on when unmuted, off when muted; Grey 12: hold + press a Green button to select in Live/Push without moving the E16 (LED stays lit while E16 is pinned; E16 Title shows `*Track`) |
| Green buttons (Select Row) | Select track (CC 49–59) | Select Main Track (CC 60) | Radio LEDs; all off when Selected Track is outside Columns 1–12; pressing without Grey 12 brings a pinned E16 back in line |
| Encoder turn | — | Unclaimed (CC 61) | Free for Live's MIDI Map mode |
| Encoder push | — | Hardware Recall (CC 62) | Double press within 0.4 s recalls known Hardware Positions |

CC 12, 24 and 61 are deliberately unclaimed so they remain free for Live's own MIDI Map mode. Set `SHIFT_BUTTON_CC = None` in `Faderfox_MX12_Mixer/config.py` to leave CC 48 unclaimed as well.

---

## 2. Requirements

- **Ableton Live 12** (Suite or Standard) on **macOS**
- **Faderfox MX12**
- **OXI E16** running **firmware 1.0.1 or later** with Lua scripting support, plus the **OXI App** for loading the scene and `.e16script` Lua script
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
| `Faderfox_MX12_Mixer` | `Faderfox MX12` | `Faderfox MX12` |
| `OXI_E16_Selected` | `OXI E16 (Port 1)` | `OXI E16 (Port 1)` |
| Push 3 (if used) | Keeps its own slot | Keeps its own slot |

### MIDI Ports

In the **MIDI Ports** table further down the same settings page, set both devices' inputs and outputs as follows:

| Port | Track | Sync | Remote |
| --- | --- | --- | --- |
| `Faderfox MX12` Input & Output | **Off** | Off | **On** |
| `OXI E16 (Port 1)` Input & Output | **Off** | Off | **On** |

- **Remote On** lets the Remote Scripts receive controller MIDI and send LED / SysEx feedback.
- **Track Off** prevents mixer and encoder CCs from being recorded into MIDI clips or forwarded to instruments.

---

## 5. MX12 setup 2

Select **Setup 2** on the Faderfox MX12 and configure it on **MIDI channel 2** as follows:

| Control group | Channel | CC numbers | Mode | Values / LED mode |
| --- | --- | --- | --- | --- |
| Top pots 1–12 | 2 | 1–12 (1–11 used; 12 free) | **jump** (`JUmp`) | 0–127 |
| Bottom pots 1–12 | 2 | 13–24 (13–23 used; 24 free) | **jump** (`JUmp`) | 0–127 |
| Faders 1–12 | 2 | 25–36 | **jump** (`JUmp`) | 0–127 |
| Grey buttons 1–12 (Mute Row + Shift) | 2 | 37–48 (37–47 Mute; 48 Shift / E16 Pin) | Momentary (`btn`) | 127 on press, 0 on release; LED mode **EHt** |
| Green buttons 1–12 (Select Row) | 2 | 49–60 | Momentary (`btn`) | 127 on press, 0 on release; LED mode **EHt** |
| Encoder turn | 2 | 61 (unclaimed) | Any | Free for Live MIDI Map |
| Encoder push | 2 | 62 | Momentary (`btn`) | 127 on press, 0 on release |

### Setting button rows to `btn` + `EHt` on the MX12

1. **Enter Edit Mode:** Hold **Shift** (red) + press **Blue** (yellow Edit LED blinks).
2. **Grey row (Mute Row):** Hold **Blue** + press **grey button 1** (`b01c`):
   - Press **Green 4**, turn the encoder to **`btn`**, then **hold Green 4** until the running bars appear to copy `btn` to all 12 grey buttons.
   - Press **Green 2**, turn the encoder to **`EHt`**, then **hold Green 2** until the running bars appear to copy `EHt` to all 12 grey buttons.
3. **Green row (Select Row):** Hold **Blue** + press **green button 1** (`b01d`), then repeat the same **Green 4 → `btn`** and **Green 2 → `EHt`** row-copy steps.
4. **Exit & save:** Hold **Shift** + press **Blue** (Edit LED stops blinking; changes save automatically to Setup 2).

### Why faders and pots must be in jump mode

Faderfox's own quick-start guide recommends putting faders and pots in *snap* mode. **Do not use snap mode with this script.** Put them in **jump** mode instead: the script tracks every physical **Hardware Position** itself, applies its own software **Pick-up**, and deliberately sends no value feedback back to the faders or pots. See [`docs/adr/0001-mx12-hardware-is-truth.md`](docs/adr/0001-mx12-hardware-is-truth.md) for the full reasoning.

### Hardware Recall and the startup snapshot

- Because Live cannot read physical fader positions on startup, each fader and pot starts with an *unknown* Hardware Position until it moves or is reported.
- **Press `shift + green 12` on the MX12 once after starting Live** to send a snapshot that tells the script where all your physical faders and pots are sitting.
- Whenever you want Live to jump back to match your physical MX12 controls, **double-press the MX12 encoder push (CC 62)** within `0.4` seconds. Hardware Recall pushes every known Hardware Position onto Live while skipping unknown controls and any automated parameters (so automation is never silently overridden).

---

## 6. E16 scene setup in the OXI App

Set up a scene for Ableton Live in the **OXI App**:

1. On **Page 1**, configure encoders **1–16** (turn) as:
   - Type: **CC Abs**
   - MIDI channel: **1**
   - CC numbers: **1–16** (encoder 1 → CC 1, …, encoder 16 → CC 16)
   - Range: **0–127**
2. *(Optional, for encoder push track jumps)* On **Page 1**, configure each encoder's **Push Action** as:
   - Type: **CC**
   - MIDI channel: **1** (Same as Page)
   - CC numbers: **17–32** (encoder 1 push → CC 17, …, encoder 16 push → CC 32)
   - Mode: **Press Only** (`P.Val = 127`) or **Press & Release** (`127` / `0`)
3. Attach [`lua/e16_live.e16script`](lua/e16_live.e16script) to the scene (the OXI App requires the `.e16script` extension). This script keeps encoders 1–16 as plain CC encoders (so Live's native CC feedback drives the LED rings), updates the OLED Labels and Title from incoming SysEx on Page 1, resets overlays when leaving Page 1, and sends a `04` Hello message on scene load or return to Page 1 so Live repaints everything.

---

## 7. Tagging macros

`OXI_E16_Selected` only maps Rack macros whose name starts with `TAG_PREFIX` (default `!`). Untagged macros are ignored so they stay cleanly available on Push 3.

### Tag syntax

- **Unnumbered tag:** `!` followed by the macro name — for example `!HPF`, `!Drive`, or `!3D Width` (unnumbered because the digit `3` is not followed by a space).
- **Numbered tag:** `!` followed by 1 or 2 digits, then whitespace (or the end of the name) — for example `!5 Filter Cutoff` pins the macro to encoder 5 with name `Filter Cutoff`, and `!12` pins it to encoder 12 with an empty name.
- **Placement order:** Numbered tags are placed first (provided the encoder number belongs to that track's Encoder Section and is not already taken). Unnumbered tags then fill the lowest free encoders in walk order: track devices left to right, each Rack's visible macros in order, then nested Rack chains recursively.
- **Section rules:** Selecting the Main Track maps up to 16 Main Track Tagged Parameters across all 16 encoders (`MAIN_SELECTED_SECTIONS`, numbered `!1`–`!16` or unnumbered in walk order), with the OLED Title set to `Main`. On any normal track, Tagged Parameters on the Selected Track land in `selected_tagged` (default encoders 1–8) and encoders 9–12 (`main_tagged`) mirror the Main Track encoders listed in `MAIN_GLOBAL_ENCODERS` (default `(1, 2, 3, 4)` — Main Track's Row 1, whether pinned with `!1`–`!4` or unnumbered). Selecting a track named in `FULL_LAYOUT_TRACKS` (default `("FX Bus",)`, matched case-insensitively and ignoring Live's optional `#` / track-number prefix) likewise gives all 16 encoders to that track's own Tagged Parameters (no Main Track macros or Sends A–D), keeping the track's own name as the OLED Title. Selecting any Return Track (aux send track) mirrors `RETURN_TRACK_MIRROR_TRACK` (default `"FX Bus"`) onto the E16 so you see the exact same 16 controls while keeping the Return Track's own name as the OLED Title.

### Examples

| Where in Live | Macro / return track name | Lands on | OLED Label |
| --- | --- | --- | --- |
| Selected Track Rack | `!HPF` | Encoder 1 (first free in 1–8) | `HPF` |
| Selected Track Rack | `!Filter` | Encoder 2 | `Fltr` |
| Selected Track Rack | `!Filter` (second clash) | Encoder 3 | `Flt2` |
| Selected Track Rack | `!5 Filter Cutoff` | Encoder 5 (pinned) | `FlCt` (or `Cut` via `SHORT_NAMES`) |
| Main Track Rack | `!1 LPF` (or 1st `!LPF`) | Encoder 1 on Main; mirrored to Encoder 9 on normal tracks | `LPF` |
| Return Track A | `A-Reverb` | Encoder 13 (`selected_sends`) | `ARvr` |
| Return Track B | `B-Delay` | Encoder 14 (`selected_sends`) | `BDly` |

### Overbridge voices (Elektron Syntakt)

When the Overbridge plug-in is hosted on one track and each Syntakt voice has its own track, the E16 can control the plug-in from the voice tracks, with the same LED-ring feedback as Tagged Parameters.

1. Name the track hosting the plug-in `Overbridge` (the Overbridge Host Track).
2. Name each voice's track `ST T1`, `ST T2` and so on, matching Overbridge's own track numbers (`ST T9` for the first analogue track, as the plug-in names those `T9 …`). The prefix `ST ` (including the space) marks a Voice Track. Anything after the number is ignored, so `ST T1 Kick` also works. Live's `#` track-number prefix (`# Overbridge`, `# ST T1 Kick`, or its expanded track number) is ignored on both host and voice tracks.
3. On the Overbridge plug-in, press **Configure** (the wrench) and click the parameters you want. Live only exposes configured parameters, in no order you can rely on, so you can add them in any order: the script orders them by name (`OVERBRIDGE_PARAMETER_ORDER`). Live stores this list in the Live Set, not in a plug-in preset (Overbridge's own presets don't carry it), so save the Set, or keep a template Set with the configured Overbridge track (Live's *Save Live Set As Template*). Live has no way for a script to configure the list.
4. A parameter belongs to a voice when its name starts with the voice's parameter prefix followed by a space, colon, dash, underscore or dot (`T1 Cutoff`, `T1: Reso`). By default the parameter prefix is the voice name, or its first word if the full voice name matches nothing (`ST T1 Kick` tries `T1 Kick`, then `T1`). Overbridge names parameters by its own track number (`T1 Filter Frequency`), which is why the track name carries the number. To use other track names instead, map each voice name to its parameter prefix with `OVERBRIDGE_VOICES`, for example `{"Kick": "T1"}` for a track called `ST Kick`. For readable Labels, `OVERBRIDGE_SHORT_NAMES` in `config.py` holds a Short-name Table for Overbridge parameters only (`Freq`, `Res`, `Fdep`, `Fdec`, `Attk`, `Dec`, `Hold`, `Sust`, `Rel`, `LFO`), so it never relabels Rack Tagged Parameters or other plug-ins. Edit or clear it freely; your own `SHORT_NAMES` entries win if both name the same parameter.
5. Select `ST T1`: its parameters fill the free encoders in 1–8 after any Rack Tagged Parameters.
6. **Amp envelope mode (AHD or ADSR):** expose `T1 Amp Mode` as well. Overbridge keeps the parameters of both modes exposed, so the script reads the mode and hides the ones that don't apply (by default `Amp Hold Time` in ADSR mode, and `Amp Sustain Level` and `Amp Release Time` in AHD mode), re-mapping the encoders when you change the mode. `Amp Mode` itself is never put on an encoder. Edit `OVERBRIDGE_MODES` to change what each mode hides. If the script can't read the mode, it shows every parameter and logs why. **Recommended default — AHD:** Overbridge VST3 reports `0.00` (AHD) for every track's `Amp Mode` on initial Set load regardless of Syntakt state or Total Recall until the switch is touched (`#43`). Defaulting Syntakt tracks to AHD keeps the E16 accurate on load and fits all 8 controls (`Freq`, `Res`, `Fdep`, `Fdec`, `Attk`, `Dec`, `Hold`, `LFO`); flipping any track to ADSR mid-session still swaps to `Sust` and `Rel` live.

If nothing matches, `Log.txt` lists the parameter names Live can see. If a voice exposes more parameters than there are free encoders (for example in ADSR mode with the default order), the extra ones are left off and `Log.txt` says so. Reselect the track after changing the Configure list or after renaming an unselected track to `Overbridge`, because Live gives no notification for either. If Labels appear on the E16 but some encoders do not respond, check Live's `Cmd+M` MIDI Mappings list for stale manual mappings on those CCs or parameters.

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
| `MUTE_BUTTON_CCS` | `tuple(range(37, 48))` (CC 37–47) | Mute Row button CCs for Columns 1–11 |
| `SHIFT_BUTTON_CC` | `48` | Grey 12 CC used as momentary Shift modifier for Select Row (pins E16 while selecting in Live/Push); set `None` to leave CC 48 unclaimed |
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
| `ENCODER_PUSH_CCS` | `tuple(range(17, 33))` (CC 17–32) | Push Action CC numbers for E16 encoders 1–16 (must not overlap `ENCODER_CCS`; set `()` to disable encoder push jumps) |
| `ENCODER_PUSH_TARGETS` | `{1: 1, …, 14: 14, 15: "FX Bus", 16: "main"}` | Direct track-jump target per encoder push: positive int for Top-level Track `N`, `"main"` for Main Track, or a track name (case-insensitive, ignoring `#`/number prefix) |
| `SECTIONS` | `selected_tagged` (1–8), `main_tagged` (9–12), `selected_sends` (13–16) | Encoder Section layout on normal tracks; each encoder 1–16 may appear in at most one section |
| `MAIN_SELECTED_SECTIONS` | `main_tagged` (1–16) | Encoder Section layout used when the Main Track itself is selected |
| `MAIN_GLOBAL_ENCODERS` | `(1, 2, 3, 4)` | Main Track encoder slots (1–16, from `MAIN_SELECTED_SECTIONS`) mirrored onto normal tracks' `main_tagged` section (encoders 9–12) |
| `FULL_LAYOUT_TRACKS` | `("FX Bus",)` | Track names (case-insensitive, ignoring `#` / track-number prefix) that use all 16 encoders for their own Tagged Parameters |
| `RETURN_TRACK_MIRROR_TRACK` | `"FX Bus"` | Track whose controls are mirrored onto the E16 whenever any Return Track (aux send track) is selected, keeping the Return Track's own Title (`""` disables) |
| `TAG_PREFIX` | `"!"` | Prefix marking a Rack macro as a Tagged Parameter |
| `SHORT_NAMES` | `{}` | Short-name Table mapping full parameter names to hand-picked 4-character Labels, for every encoder |
| `OVERBRIDGE_SHORT_NAMES` | Syntakt names (`Freq`, `Res`, `Fdep`, `Fdec`, `Attk`, `Dec`, `Hold`, `Sust`, `Rel`, `LFO`) | Short-name Table used only for Overbridge parameters; `SHORT_NAMES` entries take priority |
| `OVERBRIDGE_HOST_TRACK_NAME` | `"Overbridge"` | Name of the Overbridge Host Track (case-insensitive) |
| `OVERBRIDGE_VOICE_TRACK_PREFIX` | `"ST "` | Track-name prefix marking a Voice Track (the space matters) |
| `OVERBRIDGE_VOICES` | `{}` | Optional map from a voice name to the prefix its Overbridge parameters use |
| `OVERBRIDGE_PARAMETER_ORDER` | Filter Frequency, Resonance, Filter Env. Depth, Filter Decay Time, Amp Attack, Decay, Hold, Sustain Level, Release Time, LFO1 Depth | Order a voice's parameters take encoders (names without the voice prefix); unlisted ones follow in Live's order |
| `OVERBRIDGE_MODES` | `Amp Mode`: `0.00` (AHD) hides `Amp Sustain Level` and `Amp Release Time`, `1.00` (ADSR) hides `Amp Hold Time` | Mode parameter (name without the voice prefix) → mode setting → parameters hidden in that mode |
| `SEND_SYSEX_VALUES` | `False` | Keep `False` with `lua/e16_live.e16script`; set `True` only if a custom Lua script reads 14-bit SysEx values |
| `SYSEX_MANUFACTURER_ID` | `0x7D` | 7-bit SysEx manufacturer ID (`0x00–0x7F`) shared with the E16 Lua script |

---

## 9. Troubleshooting

### Watching Live's log

Live 12 writes Remote Script logs and Python tracebacks to `~/Library/Preferences/Ableton/Live 12.<version>/Log.txt`. Follow both scripts in Terminal with:

```bash
tail -f ~/Library/Preferences/Ableton/Live\ 12.*/Log.txt | grep -E "OXI_E16_Selected|Faderfox_MX12_Mixer"
```

If you have several Live 12 point-release folders under `~/Library/Preferences/Ableton/`, replace `Live\ 12.*` with your current version folder (for example `Live\ 12.4.16`) so `tail` only watches the active log.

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
| MX12 does not respond at all | MX12 is on Setup 1 (MIDI channel 1) instead of **Setup 2 (MIDI channel 2)**, or faders have not crossed Live's current volume yet (sweep past Live's value or send a `shift + green 12` snapshot). |
| MX12 Mute needs two presses, or Select LED only flashes while held | MX12 button rows are still in Toggle (`togL`) or Internal LED (`Std`) mode. Set both rows to Momentary (`btn`) and External LED (`EHt`) in MX12 Edit Mode, and ensure `Faderfox MX12` Output has **Remote On** in Live. |
| Blank or stuck E16 OLED Labels / Title | `lua/e16_live.e16script` is not attached to the scene, the E16 is not on Page 1, the wrong E16 USB port is selected in Live (should be `OXI E16 (Port 1)`), or `SYSEX_MANUFACTURER_ID` differs between `config.py` and `MFR` in the Lua script. |

### Reloading a script without restarting Live

To reset a script's state or reconnect its MIDI listeners without restarting Live, open **Settings → Link, Tempo & MIDI**, set that script's Control Surface slot to **None**, and then select the script again (check `Log.txt` for `Disconnected.` followed by `Started.`). Because Live's embedded Python keeps imported modules cached in `sys.modules`, restart Live after editing `config.py` or a script `.py` file so your changes take effect.

---

## 10. Verified hardware notes

Confirmed on Ableton Live 12.4 (macOS) with a Faderfox MX12 and an OXI E16 (tracked in issue `#18` / T17):

- **MX12 button rows:** Grey row is the top row (Mute Row, CC 37–47; Grey 12 Shift / E16 Pin, CC 48), green row is the bottom row (Select Row, CC 49–60); both require `btn` + `EHt` in MX12 Setup 2.
- **MX12 snapshot & recall:** `shift + green 12` populates all 34 Hardware Positions; double-pressing the MX12 encoder push (CC 62) recalls them reliably.
- **E16 plain CC + Lua labels:** One E16 scene cleanly mixes plain CC encoders (Live-native CC LED ring feedback) with the label-only [`lua/e16_live.e16script`](lua/e16_live.e16script) script, with no minifier warning in the OXI App.
- **E16 USB ports & blanking:** macOS exposes `OXI E16 (Port 1)` through `Port 3`; Live uses `OXI E16 (Port 1)`, `USB_OUT = 3` in Lua reaches Live cleanly, and `slots.update(i, "")` blanks OLED slots with no default abbreviations.
- **Live 12 rename listeners:** `DeviceParameter.name` fires listeners in Live 12, so renaming a Rack macro updates E16 Labels immediately.
- **Overbridge (Syntakt, tracked in `#39`, `#43`):** with the Overbridge plug-in hosted on an `Overbridge` track and voices on `ST T<n>` tracks, the E16 maps the configured `T<n> …` plug-in parameters in both directions (encoder to Syntakt, and Syntakt to the LED rings); digital and analogue tracks (`T1`–`T7`, `T9`–`T12`) share the same parameter names (including `Filter Env. Depth` and `LFO1 Depth`); `T<n> Amp Mode` is a continuous 0.00–1.00 parameter (0.00 AHD, 1.00 ADSR) whose listener fires live when toggled mid-session, though Overbridge VST3 v2.26.10 reports `0.00` for every track on initial Set load regardless of Syntakt state or Total Recall (so defaulting Syntakt tracks to AHD is recommended); `#` track-number prefixes on track names are handled; and the OLED Labels read `Freq`, `Res`, `Fdep` and so on from `OVERBRIDGE_SHORT_NAMES`.

---

## 11. Development

### Running the tests

Pure logic modules import only the Python standard library (never `Live` or `ableton`) so they run directly outside Live with Python 3.11+:

```bash
python3 -m unittest discover tests
```

To syntax-check the companion Lua script (if `luac` is installed):

```bash
luac -p lua/e16_live.e16script
```

### Project layout

| Path | Contents |
| --- | --- |
| `remote_scripts/Faderfox_MX12_Mixer/` | MX12 Remote Script (Columns 1–12, Pick-up, Mute/Select Rows, Grey 12 Shift / E16 Pin, Hardware Recall) |
| `remote_scripts/OXI_E16_Selected/` | E16 Remote Script (Tagged Parameters, Encoder Sections, Sends A–D, SysEx Labels/Title, Encoder Push track jumps, Overbridge Voice Track parameters) |
| `lua/e16_live.e16script` | Companion OXI E16 Lua scene script (Labels, Title, page cleanup, `04` Hello) |
| `tests/` | `unittest` suite for all pure Python modules |
| [`GLOSSARY.md`](GLOSSARY.md) | Canonical domain terminology used across code and docs |
| [`CODING_STANDARDS.md`](CODING_STANDARDS.md) | Coding rules and review heuristics |
| [`docs/adr/`](docs/adr/) | Architecture Decision Records ([`0001-mx12-hardware-is-truth.md`](docs/adr/0001-mx12-hardware-is-truth.md), [`0002-framework-choice.md`](docs/adr/0002-framework-choice.md), [`0003-overbridge-direct-parameter-mapping.md`](docs/adr/0003-overbridge-direct-parameter-mapping.md)) |
| [`AGENTS.md`](AGENTS.md) | Orientation for contributors and coding agents: conventions, Live 12 API quirks and the PR workflow |

---

## 12. Licence

Released under the **MIT Licence** — see [`LICENSE`](LICENSE).

Faderfox and OXI are trademarks of their respective owners. This project is independent and is not affiliated with or endorsed by Faderfox, OXI Instruments or Ableton.
