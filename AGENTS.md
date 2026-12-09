# Agent guide

Ableton Live 12 Remote Scripts (Python) for a Faderfox MX12 and an OXI E16, plus a companion E16 Lua script. See [`README.md`](README.md) for what they do.

- **Coding standards:** follow [`CODING_STANDARDS.md`](CODING_STANDARDS.md) when writing or reviewing code. A review reports its Standards and Spec findings separately.
- **Glossary:** take every name from [`GLOSSARY.md`](GLOSSARY.md) when naming code or writing docs.
- **Task specs:** [`todo.md`](todo.md) holds them, and each task is mirrored as a GitHub issue. That issue is the spec a PR is reviewed against.
- **Decisions:** read [`docs/adr/`](docs/adr/) before changing behaviour that an ADR covers.
- **Tests:** `python3 -m unittest discover tests`, run from the repo root.

## Repository layout

- `remote_scripts/Faderfox_MX12_Mixer/` — MX12 Remote Script (Columns 1–12 global mixer, Pick-up, Mute/Select Rows, Hardware Recall).
- `remote_scripts/OXI_E16_Selected/` — E16 Remote Script (Tagged Parameters, Encoder Sections, Sends A–D, SysEx Labels/Title, Overbridge Voice Track parameters via `overbridge.py`).
- `lua/` — OXI E16 companion Lua scene script (`e16_live.e16script`).
- `tests/` — `unittest` suite for all pure Python modules (`tests/__init__.py` adds `remote_scripts/` to `sys.path`).
- `docs/adr/` — Architecture Decision Records (`0001-mx12-hardware-is-truth.md`, `0002-framework-choice.md`, `0003-overbridge-direct-parameter-mapping.md`).
- `docs/agents/` — Conventions for issue tracking, triage labels and domain docs.
- `.reference/` — Ignored local reference material (third-party examples and vendor API docs). Read-only reference; never copy code from it or commit it.

## Architecture and conventions

- **Pure vs Live split:** Put logic that works on plain data or stubs in a pure module (stdlib + sibling pure modules in the same script folder only, never `Live` or `ableton`) with unit tests, and keep `ableton.v2` wrappers thin (for example `columns.py` + `columns_watcher.py`, `mapping.py` + `surface.py`, `watch_targets.py` + `watch.py`). `overbridge.py` is pure (it finds the Overbridge Host Track and a Voice Track's parameters); `surface.py` calls it from the guarded refresh.
- **Two independent scripts:** Never share a Python package or cross-script calls between `Faderfox_MX12_Mixer` and `OXI_E16_Selected`. Live 12 silently ignores parameter writes made directly from another Control Surface's MIDI callback, so each script only controls its own device. Small utilities (`log_once.py`) are deliberately duplicated in each script folder (`tests/test_e16_config.py` checks that both `log_once.py` copies stay in step).
- **Config validation:** Each script's `config.py` defines `DEFAULT_CONFIG` with literal factory values (never referencing the user-editable module constants). `load_config()` validates each setting independently, falls back per setting (or as a coupled group, such as CC lists that must not collide), logs once per problem via `OnceLogger`, and never raises. Tests execute a copy of edited `config.py` source to verify user-edit behaviour.
- **Test imports:** Put `import tests; assert tests` before importing from `Faderfox_MX12_Mixer` or `OXI_E16_Selected` (with `# noqa: E402` on the package imports) so formatters do not reorder `import tests` below them.
- **Live 12 API quirks:**
  - Compare Live objects with `==`, not `is`: Boost.Python can return distinct wrapper instances for the same underlying Track.
  - Check liveness with `ableton.v2.base.liveobj_valid` (or `obj != None` in pure modules): deleted Live objects compare equal to `None`.
  - Confirmed observable in Live 12 (LOM docs + verified on Live 12.4): `Song.View.selected_track`, `Song.tracks`, `Song.visible_tracks`, `Song.return_tracks`, `Track.devices`, `Track.name`, `Track.mute`, `RackDevice.chains`, `RackDevice.visible_macro_count`, `Chain.devices`, `DeviceParameter.value`, `DeviceParameter.name` (still guarded with `ableton.v2.base.has_event`).
  - Overbridge (verified on Live 12.4 with a Syntakt, see ADR 0003): configured plug-in parameters are named `T<n> <name>` (for example `T1 Filter Frequency`, `T1 Filter Env. Depth`, `T1 LFO1 Depth`); `T1 Amp Mode` is continuous 0.00-1.00 (0.00 AHD, 1.00 ADSR), reading `value_items` on it raises, so `read_mode_name` falls back to `str_for_value`, and its `value` listener fires live. `Song.tracks` does not fire when a track is renamed, and Live has no notification for the Configure list changing. Analogue tracks `T9`–`T12` are confirmed to use the exact same parameter names as `T1`–`T7`. Overbridge VST3 v2.26.10 quirk (`#43`): on initial Set load, Overbridge briefly reports `0.12345677` (`'0.12'`) and then syncs every `T<n> Amp Mode` to `0.00` regardless of Syntakt state or Total Recall until manually toggled, so defaulting Syntakt tracks to AHD is the documented workflow.
- **Two Short-name Tables:** `SHORT_NAMES` is for every encoder and empty by default; `OVERBRIDGE_SHORT_NAMES` applies only to encoders in `MappingPlan.overbridge_encoders`, and `SHORT_NAMES` wins where both match.
- **Lua scripts:** The OXI App requires the `.e16script` extension (plain Lua text). Syntax-check with `luac -p` and keep well under the 4,000-byte minified limit.

## Workflow and pull requests

- **Before starting a task:** Run `git checkout main && git pull --ff-only origin main`, inspect `gh pr list --state open`, and check open blockers on the target issue (`docs/agents/issue-tracker.md`).
- **One branch per task targeting `main`:** Do not stack PRs on unmerged feature branches, and do not merge PRs (the maintainer reviews and squash-merges). If a task depends on an unmerged PR, skip it or wait until that PR lands.
- **Acceptance criteria:** Check off checkboxes on the GitHub issue only for criteria actually verified (unit tests, syntax/compile checks). Leave Live 12 and hardware checks unchecked — on merge, Live-only checks are tracked in `#31` and hardware checks in `#18`.
- **Pre-PR checks:** Run `python3 -m unittest discover tests`, `python3 -m py_compile` on changed Python files, and the public-repo path check from `CODING_STANDARDS.md` (excluding `.git`, `.reference` and `__pycache__`).

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues (`jamesbrittan/ableton-control-scripts`, via `gh`). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five canonical labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.
