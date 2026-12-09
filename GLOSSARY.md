# Faderfox MX12 + OXI E16 for Ableton Live

Two hardware controllers working alongside a Push 3 in a fixed 12-column Live Set: the MX12 is a global mixer for the Columns, the E16 gives deep control of whatever track is selected.

## Language

### Live Set layout

**Column**:
One of the 12 fixed mixer positions on the MX12. Columns 1–11 are the first 11 Top-level Tracks in order; Column 12 is the Main Track.
_Avoid_: Channel, strip, slot

**Top-level Track**:
A track that is not inside a group (a Group Track or an ungrouped track). Children of groups are never Columns, whether the group is folded or not.
_Avoid_: Visible track, `song.tracks[n]`

**Main Track**:
Live's master output track (`song.master_track`). Has no sends and no mute.
_Avoid_: Master (except when quoting the Live API)

**Selected Track**:
The track currently selected in Live, by any means (mouse, Push 3, MX12). Can be any track, including returns, group children and tracks outside the Columns.
_Avoid_: Current track, focused track

### MX12

**Select Row**:
The MX12's bottom button row; each button selects its Column's track. Its LEDs light only the button whose Column holds the Selected Track; all are off if the Selected Track is not in a Column.

**Mute Row**:
The MX12's top button row; each button toggles mute for Columns 1–11.

**Hardware Position**:
The last value an MX12 fader or pot physically sent. The physical controls are treated as the truth; a Hardware Position is unknown until the control has moved (or been reported by an MX12 snapshot) since Live started.
_Avoid_: Fader value, current value

**Hardware Recall**:
The deliberate action of forcing every known Hardware Position onto Live, skipping automated parameters. Triggered by a double press on the MX12 encoder push.
_Avoid_: Snap (the MX12 manual uses "snap" for its own takeover mode), sync, reset

**Pick-up**:
The rule that an MX12 control which disagrees with Live does nothing until it is moved past Live's value.
_Avoid_: Takeover, snap

### E16

**Tagged Parameter**:
A Rack macro (in any Rack on a track, including nested Racks) whose name starts with the tag prefix (default `!`), optionally followed by the encoder number it belongs on, as in `!5 Cutoff`. Only Tagged Parameters appear on the E16's macro encoders; untagged macros are left to Push.
_Avoid_: Macro (on its own), focus device

**Overbridge Host Track**:
The track that hosts Elektron's Overbridge plug-in for a Syntakt, named `Overbridge` by default. Live only lists the plug-in parameters the user has added with the plug-in's Configure button.
_Avoid_: Plug-in track

**Voice Track**:
A track whose name starts with the voice track prefix (default `ST `, including the space), such as `ST T1` (the number is Overbridge's own track number). While it is selected, the Overbridge Host Track's configured parameters whose names start with the voice's parameter prefix fill any free Selected Track encoders.
_Avoid_: Syntakt track, ST track

**Voice name**:
The part of a Voice Track's name after the voice track prefix, ignoring Live's `#` track-number prefix: `T1 Kick` for `ST T1 Kick`.

**Parameter prefix**:
The text an Overbridge parameter's name must start with to belong to a voice, such as `T1` for `T1 Filter Frequency`. It is the voice name, then its first word, unless `OVERBRIDGE_VOICES` maps the voice name to another prefix. What remains of the parameter name after the prefix is its `tag_name`.

**Mode parameter**:
An Overbridge parameter (such as `T1 Amp Mode`) whose current setting decides which of a voice's other parameters to hide, as set in `OVERBRIDGE_MODES`. It is never put on an encoder itself.

**Encoder Section**:
A group of E16 encoders that share one source. By default: encoders 1–8 show the Selected Track's Tagged Parameters, 9–12 show the Main Track's Tagged Parameters (whatever is selected), and 13–16 show the Selected Track's Sends A–D. A Tagged Parameter only lands in the section for its own track.
_Avoid_: Row, bank, page

**Label**:
The 4-character name shown on the E16 OLED for one encoder. For a Tagged Parameter it is made from the macro name with the prefix and encoder number removed.
_Avoid_: Name, slot text

**Title**:
The E16 OLED header line (up to 15 characters).

**Short-name Table**:
A user-editable mapping from full parameter names to hand-picked Labels, which takes priority over automatic abbreviation. `SHORT_NAMES` applies to every encoder; `OVERBRIDGE_SHORT_NAMES` is a second table used only for Overbridge parameters, and `SHORT_NAMES` wins where both name the same parameter.
