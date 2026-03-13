-- Crime Patrol cp_click probe.
-- Uses endFrame callbacks and WRAM inspection to avoid hardcoded exec addresses.

local ADDR_OOP_STACK      = 0x7E6988
local ADDR_INPUT_PRESS    = 0x7E71FA
local ADDR_INPUT_TRIGGER  = 0x7E71FC
local ADDR_INPUT_OLD      = 0x7E7200
local ADDR_POINTER_PIXELX = 0x7E720D
local ADDR_POINTER_PIXELY = 0x7E720F
local ADDR_POINTER_NORMX  = 0x7E7211
local ADDR_POINTER_NORMY  = 0x7E7213

local OOP_ENTRY_SIZE = 0x10
local OBJID_CP_CLICK = 0x1C
local JOY_A = 0x0080

local function rb(addr)
  return emu.read(addr, emu.memType.snesMemory)
end

local function rw(addr)
  return rb(addr) + rb(addr + 1) * 256
end

local function wb(addr, value)
  emu.write(addr, value & 0xFF, emu.memType.snesMemory)
end

local function ww(addr, value)
  wb(addr, value)
  wb(addr + 1, math.floor(value / 256))
end

local function findCpClickDp()
  for slot = 0, 7 do
    local base = ADDR_OOP_STACK + slot * OOP_ENTRY_SIZE
    if rb(base) ~= 0 and rb(base + 1) == OBJID_CP_CLICK then
      return rw(base + 8)
    end
  end
  return nil
end

local eventDp = nil
local injected = false

emu.addEventCallback(function()
  local frame = emu.getState()["ppu.frameCount"]
  eventDp = eventDp or findCpClickDp()

  if frame >= 2 and eventDp and not injected then
    -- Force the hidden pointer inside the visible test box.
    ww(ADDR_POINTER_PIXELX, 204)
    ww(ADDR_POINTER_PIXELY, 57)
    ww(ADDR_POINTER_NORMX, 80)
    ww(ADDR_POINTER_NORMY, 30)
    ww(ADDR_INPUT_PRESS, JOY_A)
    ww(ADDR_INPUT_TRIGGER, JOY_A)
    ww(ADDR_INPUT_OLD, 0)
    injected = true
  end

  if frame >= 6 then
    if not eventDp then
      print("FAIL: cp_click object not found")
    else
      local hasTriggered = rb(eventDp + 0x3C)
      local normX = rw(ADDR_POINTER_NORMX)
      local normY = rw(ADDR_POINTER_NORMY)
      if hasTriggered == 1 and normX == 80 and normY == 30 then
        print("PASS: cp_click triggered")
      else
        print(string.format(
          "FAIL: hasTriggered=%02X norm=(%d,%d)",
          hasTriggered, normX, normY
        ))
      end
    end
    emu.stop()
  end
end, emu.eventType.endFrame)

for _ = 1, 10 do
  emu.frameadvance()
end
