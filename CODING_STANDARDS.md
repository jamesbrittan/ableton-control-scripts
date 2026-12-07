# Coding standards

These standards apply to everyone writing or reviewing code in this repo, people and agents alike. Reviews check every change on two separate **axes**:

- **Standards:** does the code follow this file?
- **Spec:** does the code do what its issue (a task in [`todo.md`](todo.md)) asks?

The two are reported separately, so a change can pass one and fail the other.

The **rules** below are firm: breaking one is a defect. The **smells** further down are judgement calls. A rule always takes precedence over a smell. Leave out anything a tool already enforces.

## Rules

### Environment

- **Target Ableton Live 12 on macOS and Live's bundled Python 3.11.** Write Python 3.11 syntax as it is (`int | None`, `match`), with no compatibility imports such as `from __future__ import annotations`.
- **One Remote Script per controller**, each in its own folder under `remote_scripts/`, each going in its own Control Surface slot in Live. Python packages are not shared between the two scripts. The one sanctioned way for one script to call the other is the documented `hardware_recall()` entry point.
- **Use only the standard library.** Tests use `unittest` and run from the repo root with `python3 -m unittest discover tests`.

### Structure

- **Keep pure logic separate from Live.** Any logic that can work on plain data goes in a *pure* module. A pure module imports only the standard library and other pure modules in the same script folder (never `Live` or `ableton`), and has unit tests.
- **User-editable values live in each script's `config.py`**, with each setting explained inline. Validate config when the script starts. If it's invalid, log a clear message and fall back to the defaults.

### Running inside Live

- **Nothing may raise an exception into Live.** A missing track, device, return track or parameter is a normal state. Handle it by blanking the control and carrying on.
- **Log unexpected problems to `Log.txt`** with a `[<ScriptName>]` prefix. Log each repeated message once per session.
- **Listeners only read state and send MIDI.** Live refuses changes to the Set made from inside a listener ("Changes cannot be triggered by notifications"), so schedule any such change for later.
- **Check framework details against a source.** Check `ableton.v3` / `ableton.v2` details against the decompiled Live 12 sources at https://github.com/gluon/AbletonLive12_MIDIRemoteScripts. Check Live Object Model names against https://docs.cycling74.com/apiref/lom/. Where a detail can't be confirmed, mark it *verify* in a comment and handle the fallback.
- **Follow [`docs/adr/`](docs/adr/).** A change that goes against an ADR needs a new ADR that replaces it.

### Naming and language

- **Name things with the glossary.** Identifiers, comments and docs use the terms defined in [`GLOSSARY.md`](GLOSSARY.md) (for example `hardware_position`, `tagged_parameter`, `encoder_section`). Keep each glossary term for its own meaning only. For example, `label` means only the 4-character E16 OLED text, so the raw text after a tag is `tag_name`, and text naming a track in a warning is `track_description`.
- **Write comments for a maintainer who is new to Python and to Live's API.** Explain the *why* of framework-specific code. Add a one-line comment for any non-obvious Python idiom, such as a generator that relies on lazy evaluation, a regex flag, or `next(iterator, default)`.
- **Use UK English** in comments and docs.

### Lua (`lua/`)

- **Keep each script under 4,000 bytes after the OXI App minifies it.**
- **List the OXI Lua API functions the script uses** in a comment block at the top, so they can be checked against the OXI App's bundled examples.

### Public repo

- **The repo is public.** Use `~/` and relative paths in docs and code, with no personal names, usernames or machine-specific data. Before every PR, check that `grep -rnE '/(Users|home)/[A-Za-z]' . --exclude-dir=.git --exclude-dir=.reference` prints nothing. (The pattern is written so it doesn't match itself.)
- **Keep third-party code out of the repo**, including the Faderfox script in `.reference/`. Use it only as reference.

### Pull requests

- **Implement one task from [`todo.md`](todo.md) per PR**, with `Closes #<issue>` in the description, and the tests passing.
- **Squash-merge**, so `main` has one commit per task.

## Smells (judgement calls)

These are labelled heuristics, adapted from Fowler's *Refactoring* (chapter 3). Report them as "possible Feature Envy", not as defects. Each one gives what to look for, then how to fix it.

- **Mysterious Name:** a name that doesn't say what it does or holds. Rename it. If no honest name comes to mind, the design is unclear.
- **Duplicated Code:** the same logic appearing in more than one place in the change. Pull it out into one shared function and call that from each place.
- **Feature Envy:** a function that works more with another object's data than its own. Move it onto that data.
- **Data Clumps:** the same few values always travelling together, including results that a helper fills in through its arguments. Group them into one type, or return them.
- **Primitive Obsession:** a string or number standing in for a domain concept, such as section sources written as bare strings. Define it once as named constants or a small type.
- **Repeated Switches:** the same `if`/`match` chain on the same value appearing in several places. Use one lookup table that every place shares, or polymorphism.
- **Shotgun Surgery:** one change that needs edits scattered across many files. Gather the parts that change together into one module.
- **Divergent Change:** one module that gets edited for several unrelated reasons. Split it so each module changes for one reason.
- **Speculative Generality:** abstraction, parameters or hooks that no task needs yet. Remove them until a real need appears.
- **Message Chains:** long `a.b().c().d()` chains that the caller depends on. Hide the chain behind one method on the first object.
- **Middle Man:** a function or class that mostly just passes calls on. Remove it and call the real target directly.
- **Refused Bequest:** a subclass that ignores or overrides most of what it inherits. Use composition instead.
