; Stage art in composition RAM and read room code and object graphics
; directly into the shared EDD slot. No disk reads during animation.
world_stage_room:
    di
    lhld walk_room
    lxi d,world_rec_sectors
    dad d
    mov b,m
    inx h
    mov c,m
    ; The preload left the drive selected and the controller's track
    ; register valid. Seek directly instead of restoring to track zero.
    mov a,c
    add a
    mov d,a
    mvi e,1
    mvi a,3ch
    out 1ch
    mov a,c
    push b
    call fdd_seek
    pop b
    lxi h,scratch
    call world_read_room_sector
    lhld walk_room
    lxi b,world_rec_overlay
    dad b
    mov a,m
    ora a
    jz world_room_loaded
    mov b,a
    call fdd_next
    mvi a,world_overlay_bank
    out 10h
    lxi h,world_overlay
    call world_read_room_sector
    xra a
    out 10h
world_room_loaded:
    lxi d,scratch
    ret
world_read_room_sector:
    push b
    call fdd_read
    pop b
    dcr b
    rz
    call fdd_next
    jmp world_read_room_sector


world_load_mask:
    ; Room staging disabled interrupts. Save SP in HL and clear the mask
    ; from its end, 32 bytes per iteration, without touching the call stack.
    lxi h,0
    dad sp
    lxi sp,world_mask + world_mask_size
    lxi d,0
    mvi b,(world_mask_size / 32) & 255
world_clear_mask_chunk:
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    push d
    dcr b
    jnz world_clear_mask_chunk
    sphl
    lhld walk_room
    lxi d,9
    dad d
    mov e,m
    inx h
    mov d,m
    lxi h,scratch
    dad d
    lxi d,world_mask
world_decode_mask_col:
    mov c,m
    inx h
world_decode_mask_run:
    mov a,c
    ora a
    jz world_decode_mask_next
    mov e,m
    inx h
    mov b,m
    inx h
    mov a,m
    inx h
world_decode_mask_fill:
    stax d
    inr e
    dcr b
    jnz world_decode_mask_fill
    dcr c
    jmp world_decode_mask_run
world_decode_mask_next:
    inr d
    mov a,d
    cpi (world_mask / 256) + 32
    jnz world_decode_mask_col
    ret
