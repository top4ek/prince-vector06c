; Raw drive A disk: five 1 KiB sectors per side, sides interleaved.
; DE retains the position: D = cylinder * 2 + side, E = sector (1..5).
fdd_begin:
    add a
    mov d,a
    mvi e,1
    mvi a,3ch
    out 1ch
    mvi a,08h
    out 1bh
    call fdd_idle
    ani 90h
    jnz fdd_error
    mov a,d
    ora a
    rz
    rrc
    jmp fdd_seek

; Read one sector at HL, leaving HL just beyond the data.
fdd_read:
    mov a,e
    out 19h
    mvi a,80h
    out 1bh
    lxi b,1024
fdd_byte:
    in 1bh
    rrc
    rrc
    jc fdd_data
    ani 80h
    jnz fdd_byte
    jmp fdd_error
fdd_data:
    in 18h
    mov m,a
    inx h
    dcx b
    mov a,b
    ora c
    jnz fdd_byte
    call fdd_idle
    ani 9ch
    jnz fdd_error
    ret

fdd_next:
    inr e
    mov a,e
    cpi 6
    rc
    mvi e,1
    inr d
    mov a,d
    ani 1
    mvi a,38h
    jnz fdd_side
    mvi a,3ch
fdd_side:
    out 1ch
    mov a,d
    rrc
    rc
fdd_seek:
    out 18h
    mvi a,18h
    out 1bh
    call fdd_idle
    ani 90h
    jnz fdd_error
    ret

fdd_idle:
    in 1bh
    rrc
    jc fdd_idle
    rlc
    ret
fdd_error:
    xra a
    out 10h
    mvi a,07h
fdd_error_screen:
    out 0ch
    jmp fdd_error_screen
