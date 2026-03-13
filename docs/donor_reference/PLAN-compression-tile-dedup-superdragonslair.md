# Plan: MSU-1 Video Compression & Inter-Frame Tile Deduplication

## Problem

The `.msu` file is 471 MB for 35,286 frames (~13.7 KB/frame). Each frame stores 384 tiles × 32 bytes = 12.3 KB of tile data (88% of frame size). Consecutive video frames at 24fps are visually 90%+ similar, yet **0.1% of tiles are byte-identical** between frames.

### Root Cause: Per-Frame Palette Independence

Each frame independently generates its own 32-color palette via `generate_snes_palette()`. Even when two consecutive frames show nearly identical pixel content, different palettes map those pixels to completely different 4-bit indices, producing completely different tile bytes.

**Evidence** (measured on sample chapters):
- Palette byte match between consecutive frames: 30-95% (average ~70%)
- Exact tile reuse between consecutive frames: 0.1%
- XOR delta zero bytes: 14-20% (too low for effective delta encoding)

### Conclusion

Palette stabilization is the essential prerequisite. Without it, tile dedup, delta encoding, and compression are all ineffective. With stable palettes, the same visual content produces the same tile bytes, enabling massive dedup.

## Proposed Approach: Three Phases

### Phase 1: Chapter-Level Palette Stabilization (pipeline only, no ROM changes)

Generate ONE palette per chapter (shared across all frames). This makes identical visual content produce identical tile bytes, enabling Phase 2.

**Pipeline changes (`generate_msu_data.py`):**

1. **New `generate_chapter_palette()`**: Before per-frame conversion, sample N representative frames from the chapter (e.g., frames at 0%, 25%, 50%, 75%, 100%), generate a single 2×16 palette that covers the chapter's full color range.
   - Use PIL median cut on a composite image (concatenated sample frames)
   - Same BGR555 conversion + luminance sort + frequency gap-fill as current per-frame code
   - Write one `.chapter_palette` file per chapter directory

2. **Modify `convert_frame_superfamiconv()`**: Replace `generate_snes_palette()` call with a read of the shared chapter palette. `tile_aware_quantize()` still runs per-frame (assigns each tile to the best sub-palette) but uses the shared palette.

3. **Benefit**: `reduce_tiles()` also becomes deterministic — same palette → same distance metrics → same merge decisions for identical tile content. Background tiles that don't change between frames will produce byte-identical output.

**Expected impact:**
- Per-frame quality: slight decrease (palette can't adapt to per-frame color shifts like fire flicker)
- Tile reuse: expected 50-90% between consecutive frames (was 0.1%)
- .msu size: unchanged (still full frames), but sets up Phase 2
- Visual consistency: improved (no palette flicker between frames)

**Verification**: Re-run tile reuse measurement after implementation. Target: >60% average reuse.

**Quality mitigation**: If chapter-level palettes show visible banding on scenes with large color shifts (fire, lighting changes), fall back to **keyframe palettes** — update the palette every N frames (e.g., every 24 = 1 second). Tile dedup then only works within each keyframe interval.

### Phase 2: Inter-Frame Tile Deduplication (pipeline + .msu format + ROM)

With stable palettes from Phase 1, skip uploading tiles that already exist in VRAM from a previous frame.

**Key constraint — double buffering**: The ROM uses BG1/BG2 framebuffer toggle. Frame N renders to the same VRAM buffer as frame N-2. Tile dedup must compare against the frame that last wrote to the *same buffer* (2 frames back), not the immediately preceding frame.

#### New .msu Delta Frame Format

```
KEYFRAME (every N frames or at chapter start):
  header (6 bytes):  frameID, lengthHeader (same encoding as today)
  tilemap:           1536 bytes (full)
  tiles:             up to 384 × 32 = 12288 bytes (full)
  palette:           64 bytes

DELTA FRAME:
  header (6 bytes):  frameID, lengthHeader (reuse existing bit packing)
                     - tilemap_words field: same as now
                     - tile_count field: NEW tile count (not total)
                     - palette_words field: 0 if palette unchanged, else 32
  change_bitfield:   48 bytes (384 bits, 1 = tile slot has new data)
  new_tiles:         new_tile_count × 32 bytes (contiguous, in VRAM slot order)
  tilemap:           1536 bytes (always full — tile *indices* can change
                     even when tile *content* doesn't, due to reduce_tiles remapping)
  palette:           0 or 64 bytes (flagged in header)
```

Frame type (keyframe vs delta) can be signaled by a reserved bit in `lengthHeader` (bits 30-31 are currently unused).

#### Pipeline Changes (`msu1blockwriter.py`)

1. When writing frames for a chapter, maintain the "previous same-buffer frame" tile data
2. For each frame: compare tiles against the same-buffer predecessor
3. Generate change_bitfield: set bit for each tile slot that differs
4. Write only the changed tiles to the stream
5. First frame of each chapter is always a keyframe

#### ROM Changes (`src/object/msu1/msu1.65816`)

Modify `_uploadFirstChunk` / `_uploadSecondChunk`:

1. **Read frame header**: Check frame type bit in lengthHeader
2. **Keyframe path**: Same as current code (full DMA)
3. **Delta path**:
   a. Read 48-byte change_bitfield into WRAM
   b. Read new tile data from MSU_DATA into WRAM tile buffer (sequential)
   c. DMA tilemap to VRAM (same as now)
   d. **Scatter-DMA tiles**: Walk the change_bitfield, for each contiguous run of set bits:
      - Calculate VRAM destination: `tile_base + first_changed_slot × 32`
      - Calculate WRAM source: accumulated offset in buffer
      - Queue DMA command: WRAM → VRAM, length = `run_length × 32`
   e. DMA palette if present (or skip if flagged unchanged)

**DMA overhead**: Each contiguous run needs one DMA command setup (~20 CPU cycles). Typical frame has 5-15 contiguous runs of changed tiles (moving character creates localized blob). Total overhead: 100-300 cycles — negligible.

**WRAM requirement**: 12 KB tile buffer for worst case (all tiles changed). This is within available WRAM.

**Expected impact:**
- Average tile reuse 70%: 12.3 KB → 3.7 KB tiles + 48 bytes bitfield = 3.75 KB
- Frame size: 3.75 KB tiles + 1.5 KB tilemap + 64 palette + 6 header + 48 bitfield ≈ 5.4 KB
- **.msu size: 471 MB → ~190 MB (60% reduction)**
- Scenes with minimal motion (dialogue, static backgrounds): up to 80-90% tile reuse
- Fast action scenes: 30-50% tile reuse

### Phase 3: Tilemap & Palette Compression (optional, diminishing returns)

After Phase 2, the remaining data is dominated by tilemaps (1.5 KB/frame, now ~28% of frame size).

**Tilemap RLE**: Many adjacent tilemap entries reference the same tile (flat-color regions). Run-length encoding on 16-bit tilemap words.
- Expected: 1536 → 600-900 bytes (~40-50% reduction)
- ROM: decompress RLE to WRAM buffer, then DMA to VRAM
- Additional .msu reduction: ~20 MB

**Palette skip**: Already handled in Phase 2 (0 bytes when unchanged). Most consecutive frames share palettes with chapter-level palette from Phase 1.

**Tile data LZ**: LZ77 or LZSS on remaining tile bytes. Diminishing returns and adds complexity to 65816 decompressor. Defer unless .msu size is still a concern.

## Summary

| Phase | Change | .msu Size | Reduction |
|-------|--------|-----------|-----------|
| Current | Per-frame palette, full frames | 471 MB | — |
| Phase 1 | Chapter-level palette | 471 MB | 0% (enables Phase 2) |
| Phase 2 | Delta frames + tile dedup | ~190 MB | ~60% |
| Phase 3 | Tilemap RLE + palette skip | ~170 MB | ~64% |

## Files Modified

| Phase | File | Change |
|-------|------|--------|
| 1 | `tools/generate_msu_data.py` | `generate_chapter_palette()`, use shared palette in conversion |
| 2 | `tools/msu1blockwriter.py` | Delta frame format, tile diff computation |
| 2 | `src/object/msu1/msu1.65816` | Delta frame decoder, scatter-DMA, WRAM tile buffer |
| 2 | `src/object/msu1/msu1.h` | New frame type constants, WRAM buffer allocation |
| 3 | `tools/msu1blockwriter.py` | Tilemap RLE encoder |
| 3 | `src/object/msu1/msu1.65816` | RLE tilemap decompressor |

## Risks

1. **Chapter-level palette quality**: Some chapters have significant color shifts (fire scenes, lighting transitions). May need keyframe palettes (update every N frames) as fallback.
2. **ROM CPU budget**: Scatter-DMA setup and bitfield parsing add CPU work during vblank. Measured estimate: <500 cycles per frame — safe with current vblank budget.
3. **reduce_tiles() determinism**: Even with shared palettes, the greedy merge algorithm's tie-breaking could produce different merge decisions for near-identical tiles. May need to seed the merge with the previous frame's tile set.
4. **Double-buffer frame alignment**: If a chapter has an odd number of frames, the last frame's dedup reference is wrong. Handle by making the first frame of each buffer pair a keyframe.

## Recommended Execution Order

1. Implement Phase 1 (palette stabilization) — pipeline-only, no ROM risk
2. Measure tile reuse with new palettes — validate >60% target
3. If target met: implement Phase 2 (delta frames) — requires ROM + pipeline + format changes
4. Phase 3 only if .msu size is still a concern after Phase 2
