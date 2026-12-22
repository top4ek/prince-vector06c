; Horizontal room seam entry for the walking/running body.
;
; lane_step flags the fixed 8-pixel lane boundary before the facing foot
; has left the current room's floor: facing right the anchor is 8 pixels
; ahead of the foot, facing left 6 pixels behind it.  When the current
; room still supports the target anchor, stay on that floor and cross
; only when the room transition actually wraps.  Otherwise keep the
; normal seam transition; an unsupported destination still falls through
; world_motion_support.
;
; Only the near strip can still support the foot. A rightward step
; wrapping to low X (or leftward to high X) belongs to the neighbor.
; All lane displacements are shorter than half the screen.
world_bleed_floor:
    mov c,a
    xra d
    mov a,c
    jm world_probe_floor
    ret                     ; XRA cleared carry

; Entered with A = target anchor and carry set from lane_step; D is
; already saved on the caller's stack.
world_step_boundary:
    push psw
    call world_bleed_floor
    pop b
    jnc world_step_boundary_cross
    ; Staying in the room's bleed still uses the edge column's passage:
    ; a closed gate or barrier there must block the step.
    push b
    mov a,b
    cpi walk_tile_left
    jc world_step_boundary_left
    cpi walk_tile_right
    jc world_step_boundary_pop
    mvi a,walk_tile_right - 1
    jmp world_step_boundary_passage
world_step_boundary_left:
    mvi a,walk_tile_left
world_step_boundary_passage:
    call world_probe_passage
    jnc world_step_boundary_blocked
world_step_boundary_pop:
    pop b
    mov a,b
    sui walk_anchor
    sta placement_dx
    xra a
    sta world_foot_tested
    call world_motion_support
    pop d
    stc
    ret
world_step_boundary_blocked:
    pop b
    jmp world_step_fail
world_step_boundary_cross:
    mov a,b
    jmp world_step_cross

; A = wrapped seam X, D = signed delta. Check destination terrain before
; committing the room pointer. Moving right from the 8-pixel bleed has
; no local tile under the anchor; the destination probe still guards it.
world_step_cross:
    mov c,a
    mov a,d
    ora a
    mov a,c
    jm world_step_cross_check
    push psw
    call world_anchor_x
    cpi walk_tile_left
    jc world_step_cross_bleed
    cpi walk_tile_right
    jnc world_step_cross_bleed
    call world_probe_passage
    pop b
    jnc world_step_fail
    mov a,b
    jmp world_step_cross_check
world_step_cross_bleed:
    pop b
    mov a,b
world_step_cross_check:
    call world_cross_dispatch
    pop d
    ret
