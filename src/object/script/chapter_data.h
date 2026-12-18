.include "src/config/config.inc"
.base BSL
.bank 14 slot 0
.org 0
; Keep the original table address for older converters. CPAUTO01 after
; the records tells current converters to keep this ROM unchanged.
.section "Crime Patrol records" force
cpSignature:
  .db "CPDATA01"
cpData:
  .incbin "build/cp-records.bin"
cpLegacy:
  .incbin "build/cp-legacy.bin"
.ends
