; Loose floors (Apple II MOVER.S BREAKLOOSE / SHAKEM + animfloor).
;
; One state byte per board in world_loose_state, encoded so the high
; nibble names the phase and the low nibble counts the animation steps.
; All steps advance once per committed pose, the same cadence as the
; object patches.
;
;   00h      intact and weight-bearing
;   03h..06h rattled by a landing on the same story; still solid
;   10h      contact jolt latched; the first visible step is 11h
;   11h..16h contact jolt; still solid
;   21h..26h the board has left the surface: no support, no passage
;   0ffh     hole; the board is gone and rubble rests on the lower lip
;
; Apple II: SHAKEM wiggles every loose board on the landing story
; (state $80..$84) and animfloor stops the wiggle without detaching;
; stepping or landing on the board itself runs BREAKLOOSE, whose floor
; stays solid while the cracked board animates and disappears only when
; it becomes space. Here the jolt is the crack and the first falling
; step is the detach, so support is removed exactly when the patch
; starts showing the board below the walkway.
;
; The matching patch frames live in world_patches.inc (world_patch_loose)
; and the artwork in level1._loose_patch (0 intact, 1..6 falling,
; 7 hole with rubble on the real support, 8/9 rattle).

; Share the step counter's end value without shortening contact or fall.
world_loose_steps = 6
world_loose_rattle_state = world_loose_steps - 4 + 1  ; MOVER.S wiggletime
world_loose_jolt_base = 010h       ; after ani 0f0h; first step 011h
world_loose_fall_base = 020h       ; after ani 0f0h; first step 021h
world_loose_fall_state = 021h      ; first visible falling step
world_loose_hole_state = 0ffh
world_loose_hole_frame = 7
world_loose_rattle_frame = 8

; The exit door uses the same one-step-per-pose cadence. world_exit_open
; stays the boolean passage flag; world_exit_lift is the visible frame.
world_exit_frames = 5
world_exit_last = world_exit_frames - 1

; ---------------------------------------------------------------------------
; A = tile index occupied by the Prince (world_hazard_fall). Latch the
; jolt unless the board is already cracking or gone. A board that was
; only rattling is still a board in place: direct contact takes it over.

world_trigger_loose:
    lda world_last_hazard_tile
    call world_loose_slot
    rnc
    mov a,m
    ora a
    jz world_loose_contact
    cpi world_loose_hole_state
    rz
    ani 0f0h
    cpi world_loose_jolt_base
    rz
    cpi world_loose_fall_base
    rz
world_loose_contact:
    mvi m,world_loose_jolt_base
    ret

; A = tile index, carry iff the board no longer holds the Prince.
; Preserve B and DE: world_probe_tile and the walk probe call this while
; holding a tile index in B. A rattling or cracking board is still floor.
world_loose_broken:
    push b
    push d
    call world_loose_slot
    jnc world_loose_supported
    mov a,m
    ora a
    jz world_loose_supported
    cpi world_loose_hole_state
    jz world_loose_gone
    ani 0f0h
    cpi world_loose_fall_base
    jz world_loose_gone
world_loose_supported:
    pop d
    pop b
    ora a                   ; clear carry
    ret
world_loose_gone:
    pop d
    pop b
    stc
    ret

; ---------------------------------------------------------------------------
; One pose of loose-floor animation. Draw the patches afterwards, inside
; the same tick, so a state change and its picture share one pose: the
; pose that removes support is the pose that shows the board leaving.
; world_tick must not call world_draw_objects before this.

world_decay_loose:
    lxi h,world_loose_state
    mvi b,world_loose_count
world_loose_step:
    mov a,m
    ora a
    jz world_loose_step_next
    cpi world_loose_hole_state
    jz world_loose_step_next
    ani 0fh
    cpi world_loose_steps
    jnc world_loose_step_end
    inr m                   ; low nibble 0..3 -> next step
    jmp world_loose_step_next
world_loose_step_end:
    mov a,m
    ani 0f0h
    cpi world_loose_jolt_base
    jz world_loose_step_drop
    cpi world_loose_fall_base
    jz world_loose_step_hole
    mvi m,0                 ; rattle over, board sits back down
    jmp world_loose_step_next
world_loose_step_drop:
    mvi m,world_loose_fall_state
    jmp world_loose_step_next
world_loose_step_hole:
    mvi m,world_loose_hole_state
world_loose_step_next:
    inx h
    dcr b
    jnz world_loose_step
    call world_exit_lift_step
    jmp world_draw_objects

; ---------------------------------------------------------------------------
; Raise the exit door while it is open; a closed exit snaps back to the
; shut frame immediately, even after a restart that clears world_exit_open.

world_exit_lift_step:
    lda world_exit_open
    ora a
    jz world_exit_lift_reset
    lda world_exit_lift
    cpi world_exit_last
    rnc
    inr a
    sta world_exit_lift
    ret
world_exit_lift_reset:
    xra a
    sta world_exit_lift
    ret

; ---------------------------------------------------------------------------
; Rattle every intact loose board on the current story of the current
; room. Apple II jarbelow/jarabove shake the whole CharBlockY row; the
; board that was actually touched is already cracking and is skipped
; here. Registers only, no extra state.

world_loose_shake_row:
    call world_room_index
    inr a
    mov b,a                 ; B = current room
    lda world_row
    add a
    mov c,a
    add a
    add a
    add c
    mov c,a                 ; C = world_row * 10
    lxi h,world_loose_tiles
    lxi d,world_loose_state
world_loose_shake_scan:
    mov a,m                 ; room of this board
    ora a
    rz
    inx h                   ; -> block
    cmp b
    jnz world_loose_shake_next
    mov a,m
    sub c
    jc world_loose_shake_next
    cpi 10
    jnc world_loose_shake_next
    ldax d
    ora a
    jnz world_loose_shake_next
    mvi a,world_loose_rattle_state
    stax d
world_loose_shake_next:
    inx h                   ; -> next room
    inx d
    jmp world_loose_shake_scan

; Landing hook. world_motion.inc calls this instead of
; world_hazard_current on every landing, so a landing on solid floor
; rattles the row and a landing on a board also starts its collapse.
world_loose_landed:
    call world_hazard_current
    jmp world_loose_shake_row

; Visible exit-door frame, advanced by world_exit_lift_step.
world_exit_lift: .db 0
