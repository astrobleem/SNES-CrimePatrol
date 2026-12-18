; Resolve all 130 encounters once during forced blank. Called immediately
; after _isMsu1FilePresent with the data stream at byte 31. A single forward
; read covers the directory, its null entry and the optional CPM1 block.
; Do not seek here or touch the MSU data port during playback.
_loadCampaign:
  php
  rep #$31
  lda.b this.chapterCount
  cmp #162                     ; through training chapter 161
  bcc _badCampaign
  cmp #445                     ; last possible short retry is 320+123
  bcs _badCampaign
  asl a
  asl a
  sta.w cpDirBytes
  clc
  adc #32
  sta.w cpDummy
  sep #$20
  lda.l MSU_DATA
  sta.w cpMarker
  ldx #0
- lda.l MSU_DATA
  sta.w cpDir,x
  inx
  cpx.w cpDirBytes
  bne -
  ; Missing high-numbered failure/retry slots must be zero on warm boot.
- cpx #1776
  beq +
  stz.w cpDir,x
  inx
  bra -
+ rep #$31
  jsr _cpReadWord
  cmp #$00ff
  bne _badCampaign
  jsr _cpReadWord
  bne _badCampaign
  lda.w cpMarker
  and #$ff
  beq _cpLegacy
  cmp #$43
  beq _cpMetadata
_badCampaign:
  plp
  clc
  rts
_cpLegacy:
  jsr _cpReadLengths
  bcc _badCampaign
  jsr _cpResolveCases
  bcc _badCampaign
_goodCampaign:
  plp
  sec
  rts

; New media carries the exact converter output, including custom timebases
; and manually reassigned failure clips. Verify it before following any row.
_cpMetadata:
  lda.w cpDummy
  clc
  adc #2144                    ; null entry + signature + 2134 bytes + sum
  cmp.w cpDir
  bne _badCampaign
  lda.w cpDir&$ffff+2
  bne _badCampaign
  jsr _cpReadWord
  cmp #$5043                   ; CP
  bne _badCampaign
  jsr _cpReadWord
  cmp #$314d                   ; M1
  bne _badCampaign
  stz.w cpSum
  ldx #0
- jsr _cpReadWord
  sta.w cpCampaign,x
  clc
  adc.w cpSum
  sta.w cpSum
  inx
  inx
  cpx #2134
  bne -
  jsr _cpReadWord
  cmp.w cpSum
  bne _badCampaign
  ; The case boundaries are also used as array indices in the game.
  ldx #2080
- lda.w cpCampaign,x
  cmp.l cpData,x
  bne _badCampaign
  inx
  inx
  cpx #2108
  bne -
  bra _goodCampaign

_cpReadWord:
  sep #$20
  lda.l MSU_DATA
  xba
  lda.l MSU_DATA
  xba
  rep #$20
  ora #0                       ; return 16-bit N and Z
  rts

; The original writer places every chapter header next to its frame pointer
; array. Read the first frame's offset from chapter 0 as the end sentinel.
; Walking backwards skips holes without making one seek per chapter.
_cpReadLengths:
  lda.w cpDummy
  clc
  adc #4
  cmp.w cpDir
  bne _cpBadLengths
  lda.w cpDir&$ffff+2
  bne _cpBadLengths
  jsr _cpReadWord
  cmp #$0100                   ; chapter 0, one frame
  bne _cpBadLengths
  jsr _cpReadWord
  bne _cpBadLengths
  jsr _cpReadWord
  sta.w cpNext
  jsr _cpReadWord
  sta.w cpNext&$ffff+2
  ldx.w cpDirBytes
_cpPrevious:
  dex
  dex
  dex
  dex
  lda.w cpDir&$ffff+2,x
  bne _cpLength
  lda.w cpDir,x
  cmp.w cpDummy
  bne _cpLength
  stz.w cpDir,x
  bra _cpLengthDone

_cpBadLengths:
  clc
  rts
_cpLength:
  ; (next - pointer)/4 - 1, with full carry across 64 KiB boundaries.
  lda.w cpNext
  sec
  sbc.w cpDir,x
  sta.w cpDelta
  lda.w cpNext&$ffff+2
  sbc.w cpDir&$ffff+2,x
  bcc _cpBadLengths
  bne +
  ldy.w cpDelta
  beq _cpBadLengths            ; duplicate offsets are not a 65535-frame cut
+ cmp #4
  bcc +
  bne _cpBadLengths
  ldy.w cpDelta
  bne _cpBadLengths
+ lsr a
  ror.w cpDelta
  bcs _cpBadLengths
  lsr a
  ror.w cpDelta
  bcs _cpBadLengths
  lda.w cpDir,x
  sta.w cpNext
  lda.w cpDir&$ffff+2,x
  sta.w cpNext&$ffff+2
  lda.w cpDelta
  dec a
  beq _cpBadLengths
  sta.w cpDir,x
_cpLengthDone:
  cpx #0
  bne _cpPrevious
  lda.w cpDir
  cmp #1
  bne _cpBadLengths
  ; These are always six range chapters, independent of the movie sources.
  ldx #624                    ; 4 * (chapter 32 + encounter 124)
- lda.w cpDir,x
  cmp #60
  bne _cpBadLengths
  inx
  inx
  inx
  inx
  cpx #648
  bne -
  sec
  rts

; cpData is the range template. Older converters could also write an exact
; table into this location. Honor that table for nonstandard legacy edits.
_cpResolveCases:
  ldx #2132
- lda.l cpData,x
  sta.w cpCampaign,x
  dex
  dex
  bpl -
  ldx #22
- lda.w cpCampaign&$ffff+2108,x
  bne _cpCasesDone
  dex
  dex
  bpl -
  stz.w cpCaseOffset
_cpCase:
  ldx.w cpCaseOffset
  lda.w cpCampaign&$ffff+2080,x
  asl a
  asl a
  sta.w cpFirst4
  tay
  lda.w cpCampaign&$ffff+2082,x
  dec a
  asl a
  asl a
  sta.w cpLast4
  ; Generated range chapters are always 60 frames, with no short retries.
- lda.w cpDir&$ffff+128,y
  cmp #60
  bne _cpMovieCase
  lda.w cpDir&$ffff+1280,y
  bne _cpMovieCase
  cpy.w cpLast4
  beq _cpNextCase
  iny
  iny
  iny
  iny
  bra -
_cpMovieCase:
  jsr _cpFindClock
  bcc _cpNoClock
  jsr _cpCopyWindows
  ldx.w cpCaseOffset
  lda #1
  sta.w cpCampaign&$ffff+2108,x
_cpNextCase:
  inc.w cpCaseOffset
  inc.w cpCaseOffset
  lda.w cpCaseOffset
  cmp #24
  bcc _cpCase
_cpCasesDone:
  sec
  rts
_cpNoClock:
  clc
  rts

; Match each mission independently. The non-final chapter lengths give the
; exact stop times. Retry cuts start 48 frames before a hit, so their length
; also distinguishes source rates with identical rounded stop times. Only
; the last chapter of a case can include extra footage after its hit window.
_cpFindClock:
  lda.l cpLegacy
  sta.w cpProfilesLeft
  lda.w cpFirst4
_cpTryClock:
  sta.w cpProfile
  tax
  ldy.w cpFirst4
_cpCompare:
  lda.l cpLegacy+250,x         ; first frame relative to this cut
  cmp #49
  bcc _cpShortLead
  sec
  sbc #48
  clc
  adc.w cpDir&$ffff+1280,y           ; retry length + first - 48 = normal length
  bcs _cpDifferent
  cmp.w cpDir&$ffff+128,y
  bne _cpDifferent
  lda.w cpDir&$ffff+1280,y
  beq _cpDifferent
  bra _cpCompareStop
_cpShortLead:
  lda.w cpDir&$ffff+1280,y
  bne _cpDifferent
_cpCompareStop:
  lda.w cpDir&$ffff+128,y
  cmp.l cpLegacy+252,x         ; exclusive stop frame
  bcc _cpDifferent
  beq +
  cpy.w cpLast4
  bne _cpDifferent
+ cpy.w cpLast4
  beq _cpMatched
  iny
  iny
  iny
  iny
  inx
  inx
  inx
  inx
  bra _cpCompare
_cpDifferent:
  dec.w cpProfilesLeft
  beq _cpNoClock
  lda.w cpProfile
  clc
  adc #496                     ; 124 (start, stop) pairs per profile
  bra _cpTryClock
_cpMatched:
  sec
  rts

_cpCopyWindows:
  ldx.w cpProfile
  lda.w cpFirst4
  asl a
  asl a
  tay
_cpCopyRow:
  lda.l cpLegacy+250,x
  sta.w cpCampaign,y
  lda.l cpLegacy+252,x
  dec a
  sta.w cpCampaign&$ffff+2,y
  phx
  tya
  lsr a
  lsr a
  tax
  lda.w cpDir&$ffff+1280,x
  beq +
    txa
    lsr a
    lsr a
    clc
    adc #320
    sta.w cpCampaign&$ffff+10,y
+ txa
  lsr a
  tax
  ; Repeated paths share the first death chapter. Leave the default
  ; retry screen (11) for any failure movie absent from this conversion.
  lda.l cpLegacy+2,x
  asl a
  asl a
  tax
  lda.w cpDir,x
  beq +
    txa
    lsr a
    lsr a
    sta.w cpCampaign&$ffff+14,y
+ plx
  tya
  lsr a
  lsr a
  cmp.w cpLast4
  beq +
  tya
  clc
  adc #16
  tay
  inx
  inx
  inx
  inx
  bra _cpCopyRow
+ rts
