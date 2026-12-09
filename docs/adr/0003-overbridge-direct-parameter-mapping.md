# Overbridge parameters are mapped directly from the plug-in, not through a Rack macro

When a Voice Track is the Selected Track, the E16 script connects its encoders straight to the Overbridge plug-in's own parameters on the Overbridge Host Track (`EncoderElement.connect_to`), using the same Live-native mapping as Tagged Parameters. The point is that the LED rings follow the Live parameter, so a change made on the Syntakt or in the plug-in moves the ring.

## Considered Options

- **A Max for Live "Map 8" device pointed at a Rack macro.** Rejected: an M4L mapping is one-way, so the rings never follow changes made on the Syntakt or in the plug-in.
- **Ask the user to tag Overbridge parameters with `!` inside a Rack.** Rejected: Overbridge's parameters are plug-in parameters, not Rack macros, and Live has no API for a script to add them to a Rack.
- **Map the plug-in's configured parameters directly (chosen).**

## Consequences

- Live only exposes the plug-in parameters the user adds with the plug-in's **Configure** button. The user must set that list up once per Live Set (Live stores it in the Set, not in a plug-in preset), and no script can configure it.
- Live gives no notification when the Configure list changes, so the user reselects the track to pick up changes. The same applies to renaming an unselected track to `Overbridge`.
- Parameters belong to a voice by name: the parameter prefix (the voice name, its first word, or an `OVERBRIDGE_VOICES` override) followed by a separator. Overbridge names parameters `T<n> <name>`, so Voice Tracks are named `ST T<n>`.
- Overbridge keeps both amp envelope modes' parameters exposed, so `Amp Mode` (a continuous 0.00-1.00 parameter: 0.00 AHD, 1.00 ADSR) is read as a mode parameter to hide whichever parameters don't apply, and the encoders re-map when it changes. Because Overbridge VST3 reports `0.00` for every track's `Amp Mode` on initial connect regardless of hardware state or Total Recall (`#43`), defaulting Syntakt tracks to AHD avoids load-time mismatches while still allowing live ADSR switching mid-session.
- Live's `Cmd+M` manual MIDI mappings on the same CCs or parameters block Control Surface bindings, so stale ones must be cleared.
- The Overbridge Short-name Table (`OVERBRIDGE_SHORT_NAMES`) is separate from `SHORT_NAMES`, so readable Syntakt Labels never relabel Rack Tagged Parameters.
- Direct mapping touches only the E16 script's own device, so it respects the rule that the two Remote Scripts never call each other.
