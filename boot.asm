; The Vector boot ROM copies the first sector's payload to 0100h.
.if STAGE_BYTES
    .org 100h
    di
    lxi sp,8000h
    xra a
    out 10h
    lxi h,180h
    lxi d,48h
    mvi b,STAGE_BYTES
relocate:
    mov a,m
    stax d
    inx h
    inx d
    dcr b
    jnz relocate
    mvi a,1
    jmp 48h
.endif
.if !STAGE_BYTES
    ; Resident between the IRQ vector and 0100h. The program supplies its
    ; sector count; A is its starting cylinder.
    .org 48h
    call fdd_begin
    lxi h,100h
    call fdd_read
    lda 103h
    dcr a
    jz 100h
boot_sector:
    push psw
    call fdd_next
    pop psw
    push psw
    call fdd_read
    pop psw
    dcr a
    jz 100h
    jmp boot_sector
    .include "fdd.inc"
.endif
