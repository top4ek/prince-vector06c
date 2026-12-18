; HL = gate frame coverage stream, after the two VRAM planes.
world_patch_gate_mask:
    lda world_patch_first
    adi (world_mask / 256 - 80h) & 255
    mov d,a
world_patch_mask_col:
    lda world_patch_row
    mov e,a
    lda world_patch_height
    mov c,a
world_patch_mask_run:
    mov b,m
    inx h
    sub b
    mov c,a
    mov a,m
    inx h
world_patch_mask_fill:
    stax d
    inr e
    dcr b
    jnz world_patch_mask_fill
    mov a,c
    ora a
    jnz world_patch_mask_run
    inr d
    mov a,d
    sui (world_mask / 256 - 80h) & 255
    mov b,a
    lda world_patch_end
    cmp b
    jnz world_patch_mask_col
    ret
