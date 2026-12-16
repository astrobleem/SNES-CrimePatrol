.include "src/config/config.inc"
.base BSL
.bank 14 slot 0
.org 0
; Stable location for the encoder to adapt the window timings to the
; user's media without needing WLA on the conversion machine.
.section "Crime Patrol records" force
cpSignature:
  .db "CPDATA01"
cpData:
  .incbin "build/cp-records.bin"
.ends
