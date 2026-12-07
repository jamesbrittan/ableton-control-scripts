# The MX12's physical faders and pots are the truth

The point of using faders and pots instead of endless encoders is that their physical position shows the real setting without looking at a screen. So the MX12 script treats each control's last physically sent value (its Hardware Position) as the truth. Live is brought back into line with the hardware on demand (Hardware Recall), rather than the hardware being told about Live.

## Considered Options

- **Live's built-in mapping with the MX12 in "snap" mode** (Faderfox's own recommendation). Rejected: in snap mode the MX12 sends nothing until the control catches Live's value, and with built-in mapping Live consumes the MIDI before the script sees it. The script could never know where a fader physically is, so Hardware Recall would be impossible.
- **Built-in mapping with Live's Takeover Mode.** Rejected for the same reason: the script never sees the values.

## Consequences

- The MX12 setup must put faders and pots in **jump** mode, which contradicts Faderfox's quick start guide.
- The script handles fader and pot MIDI itself and implements its own Pick-up. Live's global Takeover Mode setting does not apply to the MX12.
- Faders and pots are deliberately sent **no** value feedback. This keeps the MX12's internal values equal to the physical positions, so its shift + green 12 snapshot reports the real positions after Live starts. Button LEDs (Mute Row and Select Row) still get feedback.
- A Hardware Position is unknown until the control moves (or is reported by a snapshot) after Live starts. Unknown positions are skipped by Hardware Recall, as are parameters with automation, so a recall never silently disables automation.
