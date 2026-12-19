; Runtime foreground objects use the baked room palette. A patch is a
; short sequence of column/plane streams encoded as count/value runs.
;
; Selector (first table byte) -> object class and frame:
;   1..31    gate;  frame = lift >> 1 (8 frames, 0 closed .. 7 open)
;   32..63   plate; frame = world_plate_state (0 raised, 1 pressed)
;   96..127  spike;  frame = 0 retracted, 1 moving, 2 fully raised
;   128..191 loose; frame 0 intact, 1..6 falling, 7 hole, 8/9 rattle.
;            A board that falls into the linked room below shares this
;            selector, so its receiving-room patch animates the same plank.
;   254      exit;   frame = world_exit_lift (0 closed .. 4 open)
;   255      sword; frame = world_sword
;
; Frames are streamed run-by-run straight into VRAM: one column is Height
; bytes, two planes of Width columns each. EDD is remapped only for the
; asset reads, so no scratch buffer is needed.
; The loose-floor state machine and its frame contract live in
; world_loose.inc; it also supplies world_decay_loose/world_trigger_loose/
; world_loose_broken and must be assembled before this file's frame map.
    .include "world_loose.inc"

world_invalidate_patches:
    lxi h,world_patch_shown
    mvi b,world_patch_count
    mvi a,255
world_invalidate_patch:
    mov m,a
    inx h
    dcr b
    jnz world_invalidate_patch
    ret

world_draw_objects:
    call world_room_index
    lxi h,world_patch_index
    call world_index
    mvi a,world_tables_edd
    out 10h
    mov c,m
    inx h
    mov a,m
    sub c
    jz world_patches_done
    mov b,a
    mov a,c
    lxi h,world_patch_shown
    call world_index
    xchg
    mov l,c
    mvi h,0
    dad h
    dad h
    push b
    lxi b,world_patch_table
    dad b
    pop b
world_patch_entry:
    push b
    push d
    push h
    call world_draw_patch_entry
    pop h
    pop d
    pop b
    dcr b
    jz world_patches_done
    inx d
    inx h
    inx h
    inx h
    inx h
    mvi a,world_tables_edd
    out 10h
    jmp world_patch_entry
world_patches_done:
    xra a
    out 10h
    ret

; HL -> table row. Store the selected frame in the shown cache and skip
; straight to that frame. B = frame index on entry to the stream code.
world_draw_patch_entry:
    mov a,m                 ; selector
    inx h
    push h                  ; -> bank byte
    push d                  ; -> shown cache
    call world_patch_frame  ; A = frame
    mov b,a
    pop d
    pop h
    ldax d
    cmp b
    rz
    mov a,b
    stax d
    sta world_patch_current
    mov a,m                 ; EDD bank
    sta world_patch_bank
    mov c,a
    inx h
    mov e,m
    inx h
    mov h,m
    mov l,e                 ; HL = asset address
    mov a,c
    out 10h
world_patch_asset:
    shld world_patch_base
    mov a,m
    sta world_patch_version
    inx h
    mov a,m                 ; kind: gate frames append one coverage plane
    sta world_patch_kind
    inx h
    mov a,m
    ori 80h
    sta world_patch_first
    sta world_patch_col
    inx h
    mov a,m
    sta world_patch_row
    inx h
    mov a,m
    mov c,a
    lda world_patch_first
    add c
    sta world_patch_end
    mov a,c
    add a
    sta world_patch_width
    inx h
    mov a,m
    sta world_patch_height
    inx h
    inx h                   ; skip frame count
    mov a,b
    ora a
    jz world_patch_stream
    mov c,b                 ; whole frames to skip
world_patch_skip_frame:
    call world_patch_frame_header
    lda world_patch_width
    mov e,a
    lda world_patch_kind
    cpi 1
    mov a,e
    jnz world_patch_skip_width
    rrc                     ; add the unpaired mask columns
    add e
world_patch_skip_width:
    mov b,a
world_patch_skip_col:
    lda world_patch_height
    mov d,a
world_patch_skip_run:
    mov a,d
    sub m
    mov d,a
    inx h
    inx h
    jnz world_patch_skip_run
    dcr b
    jnz world_patch_skip_col
    dcr c
    jnz world_patch_skip_frame

; HL -> selected frame. Write 2*Width column streams bottom-to-top.
world_patch_stream:
    call world_patch_frame_header
    lda world_patch_width
    sta world_patch_pages
    lda world_patch_first
    sta world_patch_col
world_patch_col_loop:
    lda world_patch_height
    sta world_patch_left
world_patch_run_loop:
    mov a,m                 ; run length
    inx h
    sta world_patch_run
    mov a,m                 ; run value
    inx h
    sta world_patch_value
    xchg                   ; retain the EDD source while HL addresses VRAM
    xra a
    out 10h                 ; VRAM visible
    lda world_patch_left
    mov b,a
    lda world_patch_height
    sub b
    mov b,a
    lda world_patch_row
    add b
    mov l,a
    lda world_patch_col
    mov h,a
    lda world_patch_run
    mov b,a
    lda world_patch_value
world_patch_fill:
    mov m,a
    inr l
    dcr b
    jnz world_patch_fill
    lda world_patch_bank
    out 10h                 ; EDD visible again
    xchg
    lda world_patch_run
    mov b,a
    lda world_patch_left
    sub b
    sta world_patch_left
    jnz world_patch_run_loop
    lda world_patch_col
    inr a
    mov c,a
    lda world_patch_end
    cmp c
    mov a,c
    jnz world_patch_store_page
    lda world_patch_first
    ori 20h
world_patch_store_page:
    sta world_patch_col
    lda world_patch_pages
    dcr a
    sta world_patch_pages
    jnz world_patch_col_loop
    lda world_patch_kind
    cpi 1
    cz world_patch_gate_mask
    xra a
    out 10h                 ; leave VRAM addressable for the actor blits
    lda world_patch_version
    ani 80h
    rz
    lda world_patch_version
    ani 7fh
    mov e,a
    mvi d,0
    mvi a,world_tables_edd
    out 10h
    lxi h,world_overlap_table
    dad d
    mov e,m
    inx h
    mov d,m
    lhld world_patch_base
    dad d
    lda world_patch_bank
    out 10h                 ; map the asset bank holding the trailer
    mov a,m                 ; neighbour selector
    inx h                   ; -> per-P-frame correction offsets
    push h
    call world_patch_frame  ; A = neighbour frame
    mov c,a
    pop h
    lda world_patch_current
    add a
    mov e,a
    mvi d,0
    dad d
    mov e,m
    inx h
    mov d,m
    lhld world_patch_base
    dad d                   ; HL = correction asset in the same bank
    mov b,c                 ; B = neighbour frame
    call world_patch_asset
    ret

; Version 1 stores a shared rectangle. Version 2 prefixes each frame
; with its own VRAM row and height so falling objects stream short spans.
world_patch_frame_header:
    lda world_patch_version
    cpi 2
    rnz
    mov a,m
    sta world_patch_row
    inx h
    mov a,m
    sta world_patch_height
    inx h
    ret

; A = selector. Return A = frame index.
world_patch_frame:
    cpi 255
    jz world_patch_sword
    cpi 254
    jz world_patch_exit
    cpi 128
    jnc world_patch_loose
    cpi 96
    jnc world_patch_spike
    cpi 32
    jnc world_patch_plate
    dcr a                   ; gate number -> state pair
    add a
    lxi h,world_gate_state
    call world_index
    mov a,m                 ; lift 0..15
    ora a
    rar
    ret
world_patch_exit:
    lda world_exit_open
    ora a
    rz                      ; closed exit always uses frame 0
    lda world_exit_lift
    ret
world_patch_plate:
    sui 32
    lxi h,world_plate_state
    call world_index
    mov a,m
    ret
world_patch_spike:
    sui 96
    lxi h,world_spike_state
    call world_index
    mov a,m
    cpi 3
    rnz                    ; states 0/1/2 already match frame indices
    mvi a,1                ; retraction uses the intermediate frame
    ret
world_patch_loose:
    sui 128
    lxi h,world_loose_state
    call world_index
    mov a,m
    ora a
    rz                      ; state 0: intact frame
    cpi world_loose_hole_state
    jz world_patch_loose_gone
    mov b,a                 ; keep the full state for the rattle parity
    ani 0f0h
    cpi world_loose_fall_base
    mov a,b
    jz world_patch_loose_fall
    ani 1                   ; alternate the two rattle frames
    adi world_loose_rattle_frame
    ret
world_patch_loose_fall:
    ani 0fh                 ; falling state low nibble = frame index
    ret

world_patch_sword:
    lda world_sword
    ret
world_patch_loose_gone:
    mvi a,7
    ret

