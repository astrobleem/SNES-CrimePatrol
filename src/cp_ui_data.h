.include "src/config/config.inc"

.ramsection "Crime Patrol OBJ state" bank 0 slot 1
  cp.ui.scoreCache dw
  cp.ui.hudVisible db
  cp.ui.reticleFlags db
.ends

.base BSL
.bank 0 slot 0
