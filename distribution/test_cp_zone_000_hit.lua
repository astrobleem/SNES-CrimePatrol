-- Crime Patrol live-scene hit test.
-- Verifies that the Rookie Electronics Store chapter transitions into
-- cp_rookie_hit when the hidden pointer is injected into the extracted
-- hotspot and A is pressed.

local ADDR_OOP_STACK      = 0x7E6988
local ADDR_INPUT_PRESS    = 0x7E71FA
local ADDR_INPUT_TRIGGER  = 0x7E71FC
local ADDR_INPUT_OLD      = 0x7E7200
local ADDR_POINTER_PIXELX = 0x7E720D
local ADDR_POINTER_PIXELY = 0x7E720F
local ADDR_POINTER_NORMX  = 0x7E7211
local ADDR_POINTER_NORMY  = 0x7E7213

local OOP_ENTRY_SIZE = 0x10
local OOP_SLOT_COUNT = 36
local OBJID_CP_CLICK = 0x1C
local JOY_A = 0x0080
local MAX_FRAMES = 180
local CHAPTER_ZONE_000 = 0x004B
local CHAPTER_ROOKIE_HIT = 0x004C
local CHAPTER_ROOKIE_FAIL = 0x004D

-- ROM addresses from the current CrimePatrol.sym.
-- Refresh these after rebuilds if the test stops finding the hooks.
local ADDR_CHECK_MOUSE = 0xC045DD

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
  for slot = 0, OOP_SLOT_COUNT - 1 do
    local base = ADDR_OOP_STACK + slot * OOP_ENTRY_SIZE
    if rb(base) ~= 0 and rb(base + 1) == OBJID_CP_CLICK then
      return rw(base + 8)
    end
  end
  return nil
end

local shouldInject = false
local injected = false
local hitSeen = false

emu.addMemoryCallback(function()
  if not shouldInject then
    return
  end

  -- Force the hidden pointer inside the extracted hotspot and press A.
  ww(ADDR_POINTER_PIXELX, 204)
  ww(ADDR_POINTER_PIXELY, 57)
  ww(ADDR_POINTER_NORMX, 80)
  ww(ADDR_POINTER_NORMY, 30)
  ww(ADDR_INPUT_PRESS, JOY_A)
  ww(ADDR_INPUT_TRIGGER, JOY_A)
  ww(ADDR_INPUT_OLD, 0)

  shouldInject = false
  injected = true
end, emu.callbackType.exec, ADDR_CHECK_MOUSE)

emu.addEventCallback(function()
  local ppuFrame = emu.getState()["ppu.frameCount"]
  local currentFrame = rw(0x7E7260)
  local currentChapter = rw(0x7E7262)
  local eventDp = findCpClickDp()

  if currentChapter == CHAPTER_ZONE_000 and eventDp and currentFrame >= 2 and not injected then
    shouldInject = true
  end

  if currentChapter == CHAPTER_ROOKIE_HIT then
    hitSeen = true
    print("PASS: cp_zone_000 transitioned to cp_rookie_hit FMV chapter")
    emu.stop()
    return
  end

  if currentChapter == CHAPTER_ROOKIE_FAIL then
    print("FAIL: cp_zone_000 transitioned to cp_rookie_fail")
    emu.stop()
    return
  end

  if ppuFrame >= MAX_FRAMES and not hitSeen then
    if not injected then
      print("FAIL: never injected live cp_click input")
    else
      print(string.format(
        "FAIL: timeout after injection, currentChapter=%04X currentFrame=%d norm=(%d,%d)",
        currentChapter,
        currentFrame,
        rw(ADDR_POINTER_NORMX),
        rw(ADDR_POINTER_NORMY)
      ))
    end
    emu.stop()
  end
end, emu.eventType.endFrame)

for _ = 1, MAX_FRAMES + 10 do
  emu.frameadvance()
end
