#!/usr/bin/env python3
"""Read NMI shadow registers + DMA/IRQ state from FXPAK Pro WRAM to debug dark screen."""
import asyncio
import websockets
import struct
import json

QUSB2SNES_URL = "ws://localhost:23074"

# WRAM shadow register addresses (from sym file)
REGISTERS = {
    "window12Sel":       0x71B6,
    "window1Left":       0x71B7,
    "window2Left":       0x71B8,
    "windowBGLogic":     0x71B9,
    "windowMainscreen":  0x71BA,
    "windowObjSel":      0x71BB,
    "mosaicSetting":     0x71BC,
    "ScreenMode":        0x71BD,
    "MainScreen":        0x71BE,
    "SubScreen":         0x71BF,
    "BGTilesVram12":     0x71C0,
    "BGTilesVram34":     0x71C1,
    "BG1TilemapVram":    0x71C2,
    "BG2TilemapVram":    0x71C3,
    "BG3TilemapVram":    0x71C4,
    "BG4TilemapVram":    0x71C5,
    "colorAdditionSel":  0x71C6,
    "CgadsubConfig":     0x71C7,
    "FixedColourB":      0x71C8,
    "FixedColourG":      0x71C9,
    "FixedColourR":      0x71CA,
    "ScreenBrightness":  0x71ED,
}

# DMA/IRQ/frame state addresses (from sym file)
STATE_WORDS = {
    "FrameCounter":           0x71E6,  # word - should be incrementing
    "interruptFlags":         0x71EE,  # byte - NMITIMEN mirror, bits 4-5 = IRQ enable
    "currentDmaQueueSlot":    0x709A,  # word - DMA queue write pointer
    "yScrollBG1":             0x71AB,  # word - BG1 vertical scroll (224 = offscreen for MSU)
    "yScrollBG2":             0x71AD,  # word - BG2 vertical scroll
    "xScrollBG1":             0x71A7,  # word - BG1 horizontal scroll
    "xScrollBG2":             0x71A9,  # word - BG2 horizontal scroll
}

# OOP object stack - check what objects are alive
OOPSTACK_BASE = 0x6988       # OopStack base (verify in .sym: grep OopStack)
OOPSTACK_ENTRY_SIZE = 16     # each entry is 16 bytes (id, count, pntr, dp, flags, props, cls, pad)
MAX_OOP_OBJS = 48

# QUsb2Snes WRAM base: F50000 for bank $7E:0000
WRAM_BASE = 0xF50000


async def read_block(ws, wram_offset, length):
    """Read a block of WRAM from FXPAK."""
    addr = WRAM_BASE + wram_offset
    await ws.send(f'{{"Opcode":"GetAddress","Space":"SNES","Operands":["{hex(addr)}","{length}"]}}')
    data = await ws.recv()
    if isinstance(data, str):
        raise RuntimeError(f"Read error: {data}")
    return data


async def main():
    print("Connecting to QUsb2Snes...")
    async with websockets.connect(QUSB2SNES_URL) as ws:
        # DeviceList
        await ws.send('{"Opcode":"DeviceList","Space":"SNES","Operands":[]}')
        resp = await ws.recv()
        devices = json.loads(resp)["Results"]
        if not devices:
            print("No device found")
            return
        print(f"Device: {devices[0]}")

        # Attach
        await ws.send(f'{{"Opcode":"Attach","Space":"SNES","Operands":["{devices[0]}"]}}')

        # === 1. NMI Shadow Registers ($71B6 to $71EE) ===
        start_offset = 0x71B6
        length = 0x71EE - 0x71B6 + 1  # include interruptFlags
        data = await read_block(ws, start_offset, length)

        print(f"\n=== NMI Shadow Registers (WRAM $7E{start_offset:04X}-$7E{start_offset+length-1:04X}) ===\n")
        for name, wram_addr in sorted(REGISTERS.items(), key=lambda x: x[1]):
            offset = wram_addr - start_offset
            if offset < len(data):
                val = data[offset]
                flag = ""
                if name == "colorAdditionSel" and val != 0:
                    flag = " *** NONZERO - clip to black!"
                if name == "ScreenBrightness" and val < 0x0F:
                    flag = f" *** NOT FULL (expected $0F)"
                if name == "MainScreen" and val == 0:
                    flag = " *** NO LAYERS ENABLED"
                if name == "windowObjSel" and val != 0:
                    flag = " *** NONZERO"
                if name == "windowMainscreen" and val != 0:
                    flag = " *** NONZERO"
                if name == "window12Sel" and val != 0:
                    flag = " *** NONZERO"
                print(f"  {name:20s} = ${val:02X}{flag}")
            else:
                print(f"  {name:20s} = (out of range)")

        # === 2. Frame counter + interrupt flags + scroll regs ===
        print(f"\n=== DMA/IRQ/Frame State ===\n")
        for name, wram_addr in sorted(STATE_WORDS.items(), key=lambda x: x[1]):
            d = await read_block(ws, wram_addr, 2)
            val = d[0] | (d[1] << 8)
            flag = ""
            if name == "interruptFlags":
                val = d[0]  # byte only
                nmi = "ON" if val & 0x80 else "OFF"
                yirq = "ON" if val & 0x20 else "OFF"
                xirq = "ON" if val & 0x10 else "OFF"
                flag = f"  (NMI={nmi}, Y-IRQ={yirq}, X-IRQ={xirq})"
                if not (val & 0x30):
                    flag += " *** IRQ DISABLED - DMA won't fire!"
                print(f"  {name:24s} = ${val:02X}{flag}")
            elif name == "FrameCounter":
                print(f"  {name:24s} = {val} (${val:04X})")
            elif name == "currentDmaQueueSlot":
                print(f"  {name:24s} = {val} (${val:04X})")
                if val == 0:
                    print(f"  {'':24s}   (queue empty - no pending DMA)")
            else:
                print(f"  {name:24s} = {val} (${val:04X}){flag}")

        # Read frame counter again to see if it's advancing
        import time
        time.sleep(0.25)
        d = await read_block(ws, 0x71E6, 2)
        fc2 = d[0] | (d[1] << 8)
        d_first = await read_block(ws, 0x71E6, 2)
        # Already read above, compare
        print(f"\n  FrameCounter (250ms later) = {fc2}")

        # === 3. Scan OOP stack for alive objects ===
        print(f"\n=== Live OOP Objects (non-zero ID) ===\n")
        oop_data = await read_block(ws, OOPSTACK_BASE, OOPSTACK_ENTRY_SIZE * MAX_OOP_OBJS)
        alive_count = 0
        for i in range(MAX_OOP_OBJS):
            off = i * OOPSTACK_ENTRY_SIZE
            obj_id = oop_data[off] | (oop_data[off + 1] << 8)
            if obj_id != 0:
                obj_flags = oop_data[off + 8] | (oop_data[off + 9] << 8)
                obj_props = oop_data[off + 10] | (oop_data[off + 11] << 8)
                obj_cls = oop_data[off + 12] | (oop_data[off + 13] << 8)
                dp = oop_data[off + 6] | (oop_data[off + 7] << 8)
                print(f"  slot {i:2d}: id=${obj_id:04X} flags=${obj_flags:04X} props=${obj_props:04X} cls=${obj_cls:04X} dp=${dp:04X}")
                alive_count += 1
        print(f"\n  Total alive: {alive_count}/{MAX_OOP_OBJS}")

        # === 4. Check MSU-1 hardware registers directly ===
        print(f"\n=== MSU-1 Hardware Registers ===\n")
        try:
            await ws.send(f'{{"Opcode":"GetAddress","Space":"SNES","Operands":["0x2000","8"]}}')
            msu_data = await ws.recv()
            if isinstance(msu_data, bytes) and len(msu_data) >= 8:
                status = msu_data[0]
                print(f"  MSU_STATUS ($2000) = ${status:02X}")
                print(f"    Bit 0 (Revision):    {status & 0x01}")
                print(f"    Bit 2 (Audio Repeat): {'ON' if status & 0x04 else 'OFF'}")
                print(f"    Bit 3 (Audio Play):   {'PLAYING' if status & 0x08 else 'STOPPED'}")
                print(f"    Bit 4 (Audio Error):  {'ERROR' if status & 0x10 else 'OK'}")
                print(f"    Bit 5 (Audio Busy):   {'BUSY' if status & 0x20 else 'READY'}")
                print(f"    Bit 6 (Data Busy):    {'BUSY' if status & 0x40 else 'READY'}")
                print(f"    Bit 7 (Data Busy 2):  {'BUSY' if status & 0x80 else 'READY'}")
            else:
                print(f"  (Could not read MSU-1 registers: {msu_data})")
        except Exception as e:
            print(f"  (MSU-1 register read failed: {e})")

        # === 5. Read Msu1 object's DP state ===
        # Find the Msu1 singleton by scanning OOP stack for id=$09
        msu1_dp = None
        for i in range(MAX_OOP_OBJS):
            off = i * OOPSTACK_ENTRY_SIZE
            obj_id = oop_data[off + 1]  # id is at byte offset 1
            if obj_id == 0x09:  # OBJID.Msu1
                msu1_dp = oop_data[off + 8] | (oop_data[off + 9] << 8)  # dp at offset 8
                print(f"\n=== Msu1 Object State (slot {i}, DP=${msu1_dp:04X}) ===\n")
                break

        if msu1_dp is not None:
            # Read ~100 bytes from Msu1 DP to cover full msu1Struct
            # Layout: iteratorStruct(28 bytes) + msu1Struct fields
            dp_data = await read_block(ws, msu1_dp, 100)

            # msu1Struct starts at offset 28 (after iteratorStruct)
            ms = 28  # msu1Struct base within DP

            def rd8(off): return dp_data[off] if off < len(dp_data) else 0
            def rd16(off): return (dp_data[off] | (dp_data[off+1] << 8)) if off+1 < len(dp_data) else 0
            def rd32(off): return (dp_data[off] | (dp_data[off+1]<<8) | (dp_data[off+2]<<16) | (dp_data[off+3]<<24)) if off+3 < len(dp_data) else 0

            # msu1Struct field offsets (from the .struct definition)
            print(f"  bpp               = {rd8(ms+8)}")
            print(f"  fps               = {rd8(ms+9)}")
            print(f"  frameCount        = {rd16(ms+10)}")
            print(f"  chapterCount      = {rd16(ms+12)}")
            print(f"  currentFrame      = {rd16(ms+14)}")
            print(f"  currentFramePtr   = ${rd32(ms+16):08X}")
            print(f"  currentChapter    = {rd16(ms+20)}")
            print(f"  currentChapterPtr = ${rd32(ms+22):08X}")
            print(f"  currentTrack      = {rd16(ms+26)}")
            print(f"  nextChapter       = {rd16(ms+28)}")
            print(f"  nextChapterSched  = {rd8(ms+30)}")
            print(f"  videoPlaying      = {rd8(ms+31)}")
            print(f"  paletteLength     = {rd16(ms+32)}")
            print(f"  tilemapLength     = {rd16(ms+34)}")
            print(f"  tilesLength       = {rd16(ms+36)}")
            # framebuffer fields (hash pointers = 4 bytes each)
            print(f"  fb1.obj           = ${rd32(ms+38):08X}")
            print(f"  fb1.tiles         = ${rd16(ms+42):04X}")
            print(f"  fb1.tilemap       = ${rd16(ms+44):04X}")
            print(f"  fb1.palette       = ${rd16(ms+46):04X}")
            print(f"  fb2.obj           = ${rd32(ms+48):08X}")
            print(f"  fb2.tiles         = ${rd16(ms+52):04X}")
            print(f"  fb2.tilemap       = ${rd16(ms+54):04X}")
            print(f"  fb2.palette       = ${rd16(ms+56):04X}")
            print(f"  fb.cur.tiles      = ${rd16(ms+58):04X}")
            print(f"  fb.cur.tilemap    = ${rd16(ms+60):04X}")
            print(f"  fb.cur.palette    = ${rd16(ms+62):04X}")
            print(f"  fb.cur.pointer    = ${rd16(ms+64):04X}")
            print(f"  currentFB         = ${rd32(ms+66):08X}")
            print(f"  currentStart      = ${rd16(ms+70):04X}")
            print(f"  currentLength     = ${rd16(ms+72):04X}")
            print(f"  frameCycle        = {rd8(ms+74)}")
            print(f"  frameBusy         = {rd8(ms+75)}")
            print(f"  frameWait         = {rd8(ms+76)}")
            print(f"  tileTransRemain   = ${rd16(ms+77):04X}")
            print(f"  tileTransOffset   = ${rd16(ms+79):04X}")
            print(f"  videoMask         = ${rd32(ms+81):08X}")
            print(f"  videoMode         = {rd8(ms+85)}")
            print(f"  videoSkipFrame    = {rd16(ms+86)}")
        else:
            print(f"\n  (Msu1 object not found in OOP stack)")

if __name__ == "__main__":
    asyncio.run(main())
