-- OXI E16 companion Lua script for Ableton Live (OXI_E16_Selected).
--
-- Attached to the E16 scene while encoders 1-16 stay plain CC encoders (Live's
-- native CC feedback drives the LED rings). Receives Labels and Title from
-- Live over SysEx on LIVE_PAGE, resets overlays when leaving LIVE_PAGE, and
-- sends a Hello message on startup or page return so Live repaints everything.
--
-- OXI E16 Lua API functions used (v1.1.0 reference):
--   controller.getPage()
--   controller.onSysex(bytes)
--   midi.sendSysex(output, bytes)
--   page.onInit()
--   page.onPageChange(prev, curr)
--   page.resetTitle()
--   page.setTitle(text)
--   slots.reset(index)
--   slots.update(index, text)

local LIVE_PAGE = 1
-- Output 3 = USB1 in the v1.1.0 API reference; verify on hardware (set to 0
-- to broadcast to all outputs if USB1 does not reach Live).
local USB_OUT = 3
local MFR = 0x7D

local SYSEX_START = 0xF0
local SYSEX_END = 0xF7
local CMD_LABEL = 0x01
local CMD_TITLE = 0x03
local CMD_HELLO = 0x04
local NUM_ENCODERS = 16

local HELLO_MSG = { SYSEX_START, MFR, CMD_HELLO, SYSEX_END }

-- Ask Live to resend all 16 Labels and the current Title.
local function send_hello()
    midi.sendSysex(USB_OUT, HELLO_MSG)
end

-- Decode printable 7-bit ASCII bytes (0x20-0x7E) from a SysEx slice.
-- Returns "" when first > last (for example an empty Label message).
local function decode_ascii(bytes, first, last)
    local text = ""
    for i = first, last do
        local byte = bytes[i]
        if byte and byte >= 0x20 and byte <= 0x7E then
            text = text .. string.char(byte)
        end
    end
    return text
end

-- Called once when the E16 loads this scene.
function page.onInit()
    if controller.getPage() == LIVE_PAGE then
        send_hello()
    end
end

-- Called when switching pages. E16 firmware does not clear slot/title
-- overrides automatically, so clean them up when leaving LIVE_PAGE and ask
-- Live for a fresh paint when arriving back on LIVE_PAGE.
function page.onPageChange(prev, curr)
    if prev == LIVE_PAGE and curr ~= LIVE_PAGE then
        for i = 1, NUM_ENCODERS do
            slots.reset(i)
        end
        page.resetTitle()
    elseif curr == LIVE_PAGE then
        send_hello()
    end
end

-- Called when any SysEx packet arrives on the E16.
-- Protocol:
--   01 Label: F0 7D 01 <idx 0-15> <ASCII 0-4 bytes> F7
--   03 Title: F0 7D 03 <ASCII 0-15 bytes> F7
-- Other commands (including 02 Value) are ignored by this script.
function controller.onSysex(bytes)
    local len = #bytes
    if len < 4 or bytes[1] ~= SYSEX_START or bytes[len] ~= SYSEX_END then
        return
    end
    if bytes[2] ~= MFR or controller.getPage() ~= LIVE_PAGE then
        return
    end

    local cmd = bytes[3]
    if cmd == CMD_LABEL and len >= 5 then
        local idx0 = bytes[4]
        if idx0 >= 0 and idx0 < NUM_ENCODERS then
            local label = decode_ascii(bytes, 5, len - 1)
            -- verify: confirm on hardware that "" blanks the OLED slot rather
            -- than showing the default abbr; switch to " " if needed.
            slots.update(idx0 + 1, label)
        end
    elseif cmd == CMD_TITLE then
        local title = decode_ascii(bytes, 4, len - 1)
        page.setTitle(title)
    end
end
