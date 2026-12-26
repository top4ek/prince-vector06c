; Persistent objects and combat for Apple II LEVEL1. The room number indexes
; state, not the current viewport: a turn through a doorway never resets it.
world_ready = 1
world_draw = 2
world_attack = 3
world_block = 4
world_hurt = 5
world_dead = 6
world_step_forward = 7
world_retreat = 8
world_pickup = 9
world_death_last_frame = 5
world_crouch = 10
world_drink = 11
world_recover = 12
world_standup = 13
world_bump = 14
world_hardbump = 15
world_resheathe = 16
world_fastsheathe = 17
world_strike_frame = 4
; AUTO.S: 12..28 (8..28 off guard). Vector anchors are cell-centred;
; round their separation to the nearest logical unit, 14 per 24 pixels.
world_armed_min = 20
world_unarmed_min = 13
world_contact_max = 48
world_engage_distance = 86

world_reset_combat:
    xra a
    sta world_sword
    sta world_kid_combat
    sta world_kid_frame
    sta world_pickup_edge
    lxi h,0
    shld world_pending_item
    shld world_guard_action   ; action, frame
    shld world_guard_wait     ; wait, seed
    sta world_sheathed
    sta world_keys
    mvi a,3
    sta world_life
    xra a
    lxi h,world_guard_state
    mvi b,48
world_reset_guard_clear:
    mov m,a
    inx h
    dcr b
    jnz world_reset_guard_clear
    lxi h,world_guard_map
world_reset_guard:
    mov a,m                 ; sparse map: room, X, row, facing, hit points
    ora a
    rz
    mov c,a
    inx h
    mov d,m                 ; X
    inx h
    inx h
    inx h
    mov e,m                 ; hit points
    inx h
    push h
    mov a,c
    dcr a
    add a
    mov l,a
    mvi h,0
    lxi b,world_guard_state
    dad b
    mov m,d
    inx h
    mov m,e
    pop h
    jmp world_reset_guard

world_enter_combat_room:
    call world_room_index
    mov b,a
    inr b
    add a
    mov e,a
    mvi d,0
    lxi h,world_guard_state
    dad d
    shld world_guard_slot
    lxi h,world_guard_map
world_enter_guard_scan:
    mov a,m
    ora a
    jz world_enter_guard_absent
    cmp b
    jz world_enter_guard_found
    lxi d,5
    dad d
    jmp world_enter_guard_scan
world_enter_guard_absent:
    xra a
    sta world_guard_row
    sta world_guard_dir
    jmp world_enter_guard_ready
world_enter_guard_found:
    inx h
    inx h
    mov a,m
    sta world_guard_row
    inx h
    mov a,m
    sta world_guard_dir
world_enter_guard_ready:
    xra a
    sta world_guard_action
    sta world_guard_frame
    sta world_guard_wait
    sta world_sheathed
    lda world_kid_combat
    cpi world_dead
    jz world_enter_draw_health
    ; Discard both the action and its blade phase on room entry.
    lxi h,world_kid_combat
    mvi m,0
    inx h
    mvi m,0
world_enter_draw_health:
    lhld world_guard_slot
    inx h
    mov a,m
    ora a
    jz world_enter_empty_room
    mvi a,world_ready
    sta world_guard_action
    jmp world_draw_health
world_enter_empty_room:
    ; Dead guards remain on the floor; rooms without a guard have X=0.
    dcx h
    mov a,m
    ora a
    jz world_draw_health
    mvi a,world_dead
    sta world_guard_action
    mvi a,5
    sta world_guard_frame
    jmp world_draw_health

; Called during composition after clearing the previous strips. The guard
; has its own actor record and physical position, sharing the Prince cache.
world_compose_guard:
    lda world_guard_action
    ora a
    rz
    mov b,a
    lda world_row
    mov c,a
    lda world_guard_row
    sub c
    jz world_compose_guard_at_y
    cpi 255
    rnz                    ; one story above can fall inside the current band
    mvi a,-world_row_stride & 255
world_compose_guard_at_y:
    lxi h,placement_dy
    mov c,m
    mov m,a
    push b
    lda world_guard_frame
    mov c,a
    lda world_guard_dir
    lxi h,world_guard_art
    call world_actor_record
    push h
    lhld world_guard_slot
    mov a,m
    sui walk_anchor
    mov c,a
    pop h
    call place_actor
    pop b
    mov a,c
    sta placement_dy
    ret

; HL points to the walking Prince record unless an interaction overrides it.
world_prince_pose:
    lda world_kid_combat
    ora a
    jnz world_prince_action
    lda walk_direction
    ani 4
    rrc
    rrc
    adi world_action_bank
    out 10h
    ret
world_prince_action:
    mov b,a
    cpi world_crouch
    jnz world_check_recovery
    ; Sequence 26 reuses stoop art: 107,108,109,109,109.
    lda world_kid_frame
    cpi world_dive_first
    jc world_prince_pose_facing
    sui world_dive_first
    cpi 2
    jc world_prince_pose_facing
    mvi a,2
    jmp world_prince_pose_facing
world_check_recovery:
    cpi world_recover
    jnz world_prince_pose_index
    lda world_kid_frame
    cpi 30
    jnc world_recovery_rise
    mvi b,world_crouch
    ora a
    mvi a,1                 ; 108 once, then 109 for 29 ticks
    jz world_prince_pose_facing
    inr a
    jmp world_prince_pose_facing
world_recovery_rise:
    mvi b,world_standup
    sui 32                  ; 110 three times, then 111..119
    jnc world_prince_pose_facing
    xra a
    jmp world_prince_pose_facing
world_prince_pose_index:
    lda world_kid_frame
world_prince_pose_facing:
    mov c,a
    lda walk_direction
    lxi h,world_prince_art
world_actor_record:
    ; B=one-based action, C=frame, A=facing (1 left, 4 right).
    ani 4
    rrc
    mov d,a
    rrc
    adi world_action_bank
    out 10h
    mov a,d
    dcr b
    add b
    add b
    add b
    add b
    mov e,a
    mvi d,0
    dad d
    mov e,m
    inx h
    mov d,m
    xchg
    mov a,c
    add a
    add c                   ; three-byte [x, draw] WORLD actor records
    mov e,a
    mvi d,0
    dad d
    ret

; Only a fresh action edge can reserve an item. Down remains a stance.
world_combat_input:
    lda world_kid_combat
    cpi world_dead
    jz world_lock_input
    cpi world_ready
    jz world_duel_input
    ora a
    jnz world_lock_input
    call world_pickup_pressed
    jz world_check_down
    call world_try_item
    rc
world_check_down:
    lda walk_held
    ani 8
    jnz world_start_crouch
    ret

; The ISR can see Shift after world_tick but before world_finish_hl
; clears movement edges. Drain this latch once per pose, even in air.
world_pickup_edge: .db 0
world_pickup_key: .db 0
world_pickup_pressed:
    lda world_pickup_key
    ora a
    ret

; CTRL.S TryPickup: search underfoot, then one block forward. Keep
; the item state pointer until pose 109 has actually been displayed.
world_pending_item: .dw 0
world_try_item:
    call world_anchor_x
    cpi TILE_ORIGIN
    jc world_no_item
    cpi TILE_ORIGIN + 10*TILE_WIDTH
    jnc world_no_item
    mvi c,TILE_ORIGIN + TILE_WIDTH/2
    sui TILE_ORIGIN
world_item_column:
    sui TILE_WIDTH
    jc world_item_here
    mov b,a
    mov a,c
    adi TILE_WIDTH
    mov c,a
    mov a,b
    jmp world_item_column
world_item_here:
    mov a,c
    push psw
    call world_item_at
    pop b
    mov a,b
    jnc world_item_ahead
    ; Underfoot: CTRL.S backs up a whole block before aligning.
    push h
    push psw
    mvi a,(-TILE_WIDTH) & 255
    call world_fwd_to_screen
    mov c,a
    call world_anchor_x
    add c
    call world_probe_step_floor
    pop b
    pop h
    rnc
    mov a,b
    jmp world_item_position
world_item_ahead:
    mov c,a
    mvi a,TILE_WIDTH
    call world_fwd_to_screen
    add c
    push psw
    call world_item_at
    pop b
    rnc
    lda world_kid_combat
    cpi world_crouch
    jz world_take_item
    mov a,b
world_item_position:
    push h
    mov c,a
    ; Align just outside the item block; crouch advances five pixels.
    mvi a,TILE_WIDTH/2 + 5
    call world_fwd_to_screen
    mov b,a
    mov a,c
    sub b
    push psw
    call world_probe_step_floor
    pop b
    pop h
    rnc
    mov a,b
    sui walk_anchor
    sta placement_dx
    lda world_kid_combat
    cpi world_crouch
    jz world_take_item
    shld world_pending_item
    jmp world_start_crouch

world_take_item:
    mvi m,1
    lxi d,world_sword
    mov a,h
    cmp d
    jnz world_take_flask
    mov a,l
    cmp e
    jnz world_take_flask
    call world_draw_objects
    mvi a,world_pickup
    jmp world_start_kid_action
world_take_flask:
    mvi a,world_drink
    jmp world_start_kid_action

world_duel_input:
    lda world_keys
    ani 8
    jnz world_sheathe
    lda world_keys
    ani 40h
    jnz world_try_block
    lda world_keys
    ani 20h
    mvi a,world_attack
    jnz world_start_kid_action
    lda world_keys
    ani 5
    jz world_lock_input
    mov c,a
    lda walk_direction
    ana c
    jz world_duel_retreat
    call world_combat_distance
    cpi 19
    jc world_lock_input
    mvi b,10
    mvi a,world_step_forward
    jmp world_check_prince_step
world_duel_retreat:
    mvi b,-9 & 255
    mvi a,world_retreat
world_check_prince_step:
    push psw
    lda walk_direction
    call world_direct_step
    lda placement_dx
    adi walk_anchor
    call walkable_step
    pop b
    jnc world_lock_input
    mov a,b
    jmp world_start_kid_action
world_try_block:
    ; Input follows the tick: phase 1 means Ctrl was sampled against 168.
    lda world_guard_action
    cpi world_attack
    jnz world_raise_blade
    lda world_guard_frame
    cpi 1
    jz world_lock_input
world_raise_blade:
    mvi a,world_block
    jmp world_start_kid_action
world_sheathe:
    mvi a,1
    sta world_sheathed
    mvi a,world_fastsheathe
world_begin_sheathe:
    call world_start_kid_action
    mvi a,-9 & 255          ; chx -5; move contact before any interruption
    call world_pose_shift_fwd_ground
    stc
    ret
world_start_kid_action:
    sta world_kid_combat
    xra a
    sta world_kid_frame
world_lock_input:
    stc
    ret

; Tick at the pace of committed actor poses, not keyboard polls or FDD I/O.
world_combat_tick:
    call world_tick_kid
    lda world_guard_action
    ora a
    jz world_disengage
    cpi world_dead
    jz world_guard_dead_tick
    cpi world_ready
    jnz world_tick_guard_action
    lda world_life
    ora a
    rz
    call world_visible_distance
    cpi world_engage_distance
    jnc world_disengage
    call world_face_prince
    lda world_kid_combat
    cpi world_ready
    cz world_face_guard
    lda world_sword
    ora a
    jz world_guard_ai
    lda world_sheathed
    ora a
    jnz world_guard_ai
    lda world_kid_combat
    ora a
    jnz world_guard_ai
    lda world_state
    ora a
    jnz world_guard_ai     ; do not interrupt a jump, fall or running pose
    call world_face_guard
    call walk_idle_pose
    shld cursor
    mvi a,world_draw
    sta world_kid_combat
    xra a
    sta world_kid_frame
world_guard_ai:
    lxi h,world_guard_wait
    inr m
    mov a,m
    cpi 4
    rc
    mvi m,0
    call world_combat_distance
    ; AUTO.S EnGarde, program 0 (both LEVEL1 guards).
    cpi world_armed_min
    jnc world_guard_in_range
    cpi world_unarmed_min
    jc world_guard_close
    lda world_kid_combat
    ora a
    jnz world_guard_close
    jmp world_guard_attack_start
world_guard_in_range:
    cpi world_contact_max + 1
    jnc world_guard_far
    lda world_kid_combat
    ora a
    jz world_guard_attack_start
    cpi world_attack
    jnz world_guard_roll
    lda world_kid_frame
    cpi 2
    rc                       ; do not start a strike into a windup
world_guard_roll:
    call world_guard_random
    cpi 75                   ; strikeprob[0]
    rnc
    jmp world_guard_attack_start
world_guard_far:
    cpi 60                   ; 35 logical units: advance safely
    jnc world_guard_forward
    lda world_kid_combat
    ora a
    jz world_guard_forward
    call world_guard_random
    cpi 255                  ; advprob[0]
    rz
    jmp world_guard_forward
world_guard_close:
    lda walk_direction
    mov b,a
    lda world_guard_dir
    cmp b
    jnz world_guard_forward
    mvi b,-9 & 255
    mvi a,world_retreat
    jmp world_check_guard_step
world_guard_forward:
    mvi b,10
    mvi a,world_step_forward
world_check_guard_step:
    push psw
    lda world_guard_dir
    call world_direct_step
    lhld world_guard_slot
    mov a,m
    call walkable_step
    pop b
    rnc
    mov a,b
    jmp world_start_guard_action
; Full-period byte sequence, advanced only on probabilistic decisions.
world_guard_random:
    lxi h,world_guard_seed
    mov a,m
    add a
    add a
    add m
    inr a
    mov m,a
    ret
world_guard_attack_start:
    mvi a,world_attack
world_start_guard_action:
    sta world_guard_action
    xra a
    sta world_guard_frame
    ret
world_disengage:
    xra a
    sta world_sheathed
    lda world_kid_combat
    cpi world_ready
    rnz
world_start_resheathe:
    mvi a,world_resheathe
    jmp world_begin_sheathe

world_tick_kid:
    lda world_kid_combat
    cpi world_draw
    rc
    cpi world_resheathe
    jnc world_tick_sheathe
    cpi world_block
    jz world_tick_block
    cpi world_dead
    jz world_tick_kid_dead
    cpi world_crouch
    jz world_tick_crouch
    cpi world_recover
    jz world_tick_recover
    cpi world_standup
    jz world_tick_standup
    cpi world_bump
    jz world_tick_bump
    cpi world_hardbump
    jz world_tick_hardbump
    mov b,a
    lxi h,world_kid_frame
    inr m
    cpi world_hurt
    jz world_kid_wounded
    mov a,m
    cpi 17                   ; SEQTABLE drinkpotion: effect between third and fourth 205
    jnz world_tick_kid_strike
    mov a,b
    cpi world_drink
    cz world_flask_heal
    jmp world_end_kid_move
world_tick_kid_strike:
    cpi world_strike_frame
    jnz world_end_kid_move
    mov a,b
    cpi world_attack
    cz world_prince_strikes
world_end_kid_move:
    lda world_kid_combat
    lxi h,world_action_lengths - 1
    call world_index
    lda world_kid_frame
    cmp m
    rc
    lda world_kid_combat
    cpi world_pickup
    jz world_start_resheathe
    cpi world_drink
    jz world_clear_kid_move
    cpi world_hurt
    jnz world_end_kid_step
    lda world_sword
    ora a
    jz world_clear_kid_move
    jmp world_end_kid_ready
world_end_kid_step:
    cpi world_step_forward
    mvi b,10
    jz world_commit_kid_step
    cpi world_retreat
    mvi b,-9 & 255
    jnz world_end_kid_ready
world_commit_kid_step:
    lda walk_direction
    call world_direct_step
    mov a,d
    call apply_walk_delta
world_end_kid_ready:
    mvi a,world_ready
    jmp world_store_kid_move
world_tick_sheathe:
    lxi h,world_kid_frame
    inr m
    cpi world_fastsheathe
    mov a,m
    jz world_tick_fast
    cpi 14                  ; 49: chx -5 -> -4
    rc
    mvi a,2
    jz world_pose_shift_fwd_ground
    mov a,m
    cpi 15                  ; 50: chx -4 -> -6
    mvi a,-3 & 255
    jz world_pose_shift_fwd_ground
    mov a,m
    cpi 18
    rc
    jmp world_clear_kid_move
world_tick_fast:
    cpi 5
    rc
    mvi a,-1 & 255          ; chx -5 -> -6 on return to stand
    call world_pose_shift_fwd_ground
    jmp world_clear_kid_move
world_tick_block:
    lxi h,world_kid_frame
    inr m
    mov a,m
    cpi 2
    rc                       ; 169 -> 150
    jz world_end_kid_ready   ; wasted block
    cpi 3
    jnz world_counter_strike
    ; After contact (161), fresh Shift shows 162, otherwise back away.
    lda world_keys
    ani 20h
    rnz
    call world_end_kid_ready
    jmp world_duel_retreat
world_counter_strike:
    mvi m,2                  ; 162 joins the regular strike at 152
    mvi a,world_attack
    sta world_kid_combat
    ret
world_tick_recover:
    lxi h,world_kid_frame
    inr m
    mov a,m
    cpi 30
    rc
    jnz world_recover_rise_tick
    lda walk_held
    ani 8
    jz world_recover_reach
    ; Hand held Down to the regular crouch without replaying 107/108.
    mvi m,2
    mvi a,world_crouch
    sta world_kid_combat
    call world_defer_erase
    jmp world_update_band
world_recover_rise_tick:
    cpi 42
    jz world_clear_kid_move
    cpi 34                  ; no further displacement until 112
    rc
    cpi 36                  ; chy +1 before both 114 and 115
    jz world_recover_lower
    cpi 37
    jnz world_recover_reach
world_recover_lower:
    call world_defer_erase
    lxi h,world_band_base
    dcr m
world_recover_reach:
    lda world_kid_frame
    sui 32
    jnc world_standup_reach
    xra a
    jmp world_standup_reach
world_tick_crouch:
    lda world_kid_frame
    cpi 2
    jz world_crouch_hold
    cpi world_dive_first - 1
    jz world_crouch_end_step
    cpi world_dive_last
    jz world_crouch_end_step
    inr a
world_low_reach:
    sta world_kid_frame
    lxi h,world_crouch_offsets
    jmp world_script_reach
world_crouch_end_step:
    mvi a,2
    sta world_kid_frame
world_crouch_hold:
    lhld world_pending_item
    mov a,h
    ora l
    jz world_crouch_button
    xchg
    lxi h,0
    shld world_pending_item
    xchg
    jmp world_take_item
world_crouch_button:
    call world_pickup_pressed
    jz world_crouch_down
    call world_try_item
    rc
world_crouch_down:
    lda walk_held
    ani 8
    jz world_standup_start
    lda walk_direction
    cpi 1
    jnz world_crouch_edge_right
    lda world_edge
    ani 1
    jnz world_crouch_crawl
    ret
world_crouch_edge_right:
    lda world_edge
    ani 4
    jz world_crouch_stay
world_crouch_crawl:
    mvi a,3
world_low_step:
    mov b,a
    lda placement_dx
    sta world_pose_base
    mov a,b
    jmp world_low_reach
world_crouch_stay:
    ret
world_begin_reach:
    sta world_kid_combat
    xra a
    sta world_kid_frame
    lda placement_dx
    sta world_pose_base
    xra a
    jmp world_script_reach
world_standup_start:
    mvi a,world_standup
    lxi h,world_standup_offsets
    jmp world_begin_reach
world_tick_standup:
    lda world_kid_frame
    cpi 9
    jz world_wall_action_done
    inr a
    sta world_kid_frame
world_standup_reach:
    lxi h,world_standup_offsets
    jmp world_script_reach
world_tick_bump:
    lda world_kid_frame
    cpi 2
    jz world_wall_action_done
    inr a
    sta world_kid_frame
    ret
world_tick_hardbump:
    lda world_kid_frame
    cpi 13
    jz world_wall_action_done
    inr a
    sta world_kid_frame
    lxi h,world_hardbump_offsets
    jmp world_script_reach
world_wall_action_done:
    xra a
    sta world_kid_combat
    sta world_kid_frame
    ret
world_start_crouch:
    mvi a,world_crouch
    lxi h,world_crouch_offsets
    call world_begin_reach
    stc
    ret
world_clear_kid_move:
    xra a
world_store_kid_move:
    sta world_kid_combat
    xra a
    sta world_kid_frame
    ret

world_guard_dead_tick:
    call world_tick_guard_dead
    jmp world_disengage

world_tick_kid_dead:
    lxi h,world_kid_frame
    jmp world_tick_death
world_tick_guard_dead:
    lxi h,world_guard_frame
world_tick_death:
    mov a,m
    cpi world_death_last_frame
    rnc
    inr m
    ret

world_flask_heal:
    lda world_life
    cpi 3
    rnc
    inr a
    sta world_life
    jmp world_draw_health

; Draw flasks on the actor planes, behind pixels already occupied by an
; actor. Remove a picked-up flask before the next actor commit, which also
; restores any overlapping actor pixels.
world_erase_flasks:
    mvi a,1
    jmp world_update_flasks
world_draw_flasks:
    xra a
world_update_flasks:
    sta world_flask_match + 1
    call world_room_index
    inr a
    mov c,a
world_flask_scan:
    mvi b,0
    lxi h,world_flask_tiles
    lxi d,world_flask_state
world_flask_sprite_next:
    mov a,m
    ora a
    rz
    ; Room zero clears every flask mask during blackout. A still holds
    ; the nonzero tile room, selecting erase without changing pickup state.
    inr c
    dcr c
    jz world_flask_sprite_paint
    cmp c
    jnz world_flask_sprite_skip
    ldax d
world_flask_match:
    cpi 0
    jnz world_flask_sprite_skip
    ora a
    jz world_flask_sprite_paint
    mvi a,2
    stax d
world_flask_sprite_paint:
    push b
    push h
    push d
    push psw
    mov a,b
    add a
    mov e,a
    mvi d,0
    lxi h,world_flask_locations
    dad d
    mov e,m
    inx h
    mov d,m
    lxi h,world_flask_pixels
    mvi b,world_flask_height
    pop psw
    ora a
    jnz world_flask_sprite_erase
world_flask_sprite_draw:
    push b
    ldax d
    mov c,a
    mov a,d
    xri 20h
    mov d,a
    ldax d
    ora c
    cma
    mov c,a
    inx h
    ana m
    mov b,a
    ldax d
    ora b
    stax d
    mov a,d
    xri 20h
    mov d,a
    dcx h
    mov a,m
    ana c
    mov b,a
    ldax d
    ora b
    stax d
    inx h
    inx h
    inr e
    pop b
    dcr b
    jnz world_flask_sprite_draw
    jmp world_flask_sprite_done
world_flask_sprite_erase:
    mov a,m
    inx h
    ora m
    inx h
    cma
    mov c,a
    ldax d
    ana c
    stax d
    mov a,d
    xri 20h
    mov d,a
    ldax d
    ana c
    stax d
    mov a,d
    xri 20h
    mov d,a
    inr e
    dcr b
    jnz world_flask_sprite_erase
world_flask_sprite_done:
    pop d
    pop h
    pop b
world_flask_sprite_skip:
    inx h
    inx h
    inx d
    inr b
    jmp world_flask_sprite_next

world_tick_guard_action:
    mov b,a
    lxi h,world_guard_frame
    inr m
    mov a,m
    mov c,a
    mov a,b
    cpi world_hurt
    jz world_guard_wounded
    cpi world_block          ; guard recoils through 167,155,156,157
    jnz world_guard_swing
    mov a,c
    cpi 4
    rc
    jmp world_end_guard_ready
world_guard_swing:
    cpi world_attack
    jnz world_end_guard_move
    mov a,c
    cpi world_strike_frame - 1
    jc world_end_guard_move
    cpi world_strike_frame + 1
    jnc world_end_guard_move
    call world_guard_strikes
world_end_guard_move:
    lda world_guard_action
    lxi h,world_action_lengths - 1
    call world_index
    lda world_guard_frame
    cmp m
    rc
    lda world_guard_action
    cpi world_step_forward
    jc world_end_guard_ready
    mvi b,10
    jz world_guard_commit
    mvi b,-9 & 255
world_guard_commit:
    lda world_guard_dir
    call world_direct_step
    lhld world_guard_slot
    mov a,m
    add d
    mov m,a
world_end_guard_ready:
    mvi a,world_ready
    jmp world_start_guard_action

world_prince_strikes:
    lda world_guard_action
    ora a
    rz
    cpi world_dead
    rz
    call world_visible_distance
    cpi world_armed_min
    rc
    cpi world_contact_max + 1
    rnc
    lhld world_guard_slot
    inx h
    dcr m
    jz world_kill_guard
    call world_draw_health
    ; The guard tick still runs this update. Its increment must show 172.
    lxi h,0ff00h + world_hurt
    shld world_guard_action
    ret

world_kid_wounded:
    mov c,m
    lda placement_dx
    adi walk_anchor
    call world_wound_step
    jnc world_end_kid_move
    mov a,d
    call apply_walk_delta
    jmp world_end_kid_move

world_guard_wounded:
    ; Floor contact uses the victim's facing, not the attacker's.
    lda walk_direction
    push psw
    lda world_guard_dir
    sta walk_direction
    lhld world_guard_slot
    mov a,m
    call world_wound_step
    jnc world_guard_wound_done
    lhld world_guard_slot
    mov a,m
    add d
    mov m,a
world_guard_wound_done:
    pop psw
    sta walk_direction
    jmp world_end_guard_move

; SEQTABLE.S stabbed: cumulative retreat 0,1,2,10,10 at 24/14 px.
; A = anchor, C = new phase. Carry authorizes D on supported ground.
world_wound_step:
    mov e,a
    mov a,c
    dcr a
    cpi 3
    rnc
    lxi h,world_wound_deltas
    mov c,e
    call world_index
    mov b,m
    lda walk_direction
    call world_direct_step
    mov a,c
    push d
    call walkable_step
    pop d
    ret
world_wound_deltas: .db -2 & 255,-1 & 255,-14 & 255
world_kill_guard:
    call world_draw_health
    mvi a,world_dead
    jmp world_start_guard_action
world_guard_strikes:
    call world_visible_distance
    ; AUTO.S checks blade contact on 153 and 154, before wound range.
    cpi world_contact_max + 1
    rnc
    mov b,a
    lda world_kid_combat
    cpi world_block          ; the tick advanced 169 to 150
    jz world_parried
    lda world_guard_frame
    cpi world_strike_frame
    rnz
    lda world_kid_combat
    cpi world_ready
    jnz world_check_wound
    lda world_keys           ; Ctrl against 153 skips the raise
    ani 40h
    jnz world_parried
world_check_wound:
    mov a,b
    cpi world_unarmed_min
    rc
    lda world_life
    ora a
    rz
    ; MISC.S STABCHAR: a target without a drawn sword is defenseless.
    lda world_sword
    ora a
    jz world_kill_prince
    lda world_kid_combat
    ora a
    jz world_kill_prince
    cpi world_pickup
    jnc world_kill_prince
    mov a,b
    cpi world_armed_min
    jnc world_damage_prince
    ret
world_parried:
    mvi a,world_block
    sta world_kid_combat
    mvi a,2                  ; 161, blades locked
    sta world_kid_frame
    mvi a,world_block
    jmp world_start_guard_action

; Called by combat and terrain hazards. HP is saturating, never wraps.
world_damage_prince:
    lxi h,world_life
    mov a,m
    ora a
    rz
    dcr m
    jz world_kill_prince
    call world_draw_health
    lda world_state
    cpi 4
    mvi a,world_recover
    jz world_start_kid_action
    mvi a,world_hurt
    jmp world_start_kid_action
world_kill_prince:
    xra a
    sta world_life
    call world_draw_health
    lxi d,death_banner
    call draw_banner
    mvi a,world_dead
    jmp world_start_kid_action

; Return an out-of-range distance for a different story, wall or closed gate
; between the anchors. Re-evaluate on contact, not just at attack start.
world_visible_distance:
    lda world_row
    mov b,a
    lda world_guard_row
    cmp b
    jnz world_obstructed
    call world_room_index
    mov c,a
    add a
    add c
    add b
    lxi h,world_sight_rows
    call world_index
    mov a,m
    ora a
    jz world_sight_clear
    lxi h,world_sight_walls
    call world_index
world_sight_wall:
    mov a,m
    call world_sight_crosses
    jnz world_obstructed
    inx h
    mov a,m
    ora a
    jnz world_sight_wall
world_sight_clear:
    mov a,b
    add a
    add a
    add b
    add a
    mov c,a                 ; first tile of this story
    call world_room_index
    inr a
    mov b,a
    lxi h,world_gate_tiles
    lxi d,world_gate_state
world_sight_gate:
    mov a,m
    ora a
    jz world_combat_distance
    inx h
    cmp b
    jnz world_sight_next
    ldax d
    cpi world_gate_threshold
    jnc world_sight_next
    mov a,m
    sub c
    cpi 10
    jnc world_sight_next
    ; The bars sit at the right edge of the gate tile.
    push b
    mov b,a
    inr b
    mvi a,TILE_ORIGIN
world_sight_edge:
    adi TILE_WIDTH
    dcr b
    jnz world_sight_edge
    pop b
    call world_sight_crosses
    jnz world_obstructed
world_sight_next:
    inx h
    inx d
    inx d
    jmp world_sight_gate

; NZ when the two anchors straddle X in A.
world_sight_crosses:
    push h
    push b
    mov b,a
    lhld world_guard_slot
    lda placement_dx
    adi walk_anchor
    cmp b
    sbb a
    mov c,a
    mov a,m
    cmp b
    sbb a
    xra c
    pop b
    pop h
    ret
world_obstructed:
    mvi a,255
    ret

world_face_prince:
    call world_relative_x
    mvi a,4
    jnc world_save_guard_facing ; Prince X >= guard X: guard faces right
    mvi a,1
world_save_guard_facing:
    sta world_guard_dir
    ret
world_face_guard:
    call world_relative_x
    mvi a,1
    jnc world_save_facing
    mvi a,4
world_save_facing:
    sta walk_direction
    ret
world_combat_distance:
    call world_relative_x
    rnc
    cma
    inr a
    ret
world_relative_x:
    lhld world_guard_slot
    lda placement_dx
    adi walk_anchor
    sub m
    ret
world_direct_step:
    mov d,b
    cpi 1
    rnz
    xra a
    sub b
    mov d,a
    ret

world_draw_health:
    lda world_life
    lxi h,0c003h
    call world_health_slots
    lhld world_guard_slot
    mov a,m
    ora a
    jz world_clear_guard_hud
    inx h
    mov a,m
    lxi h,0df03h            ; plane-0 column 31, the right status corner
world_health_slots:
    mov c,a
    mvi b,3
world_health_slot:
    mov a,h
    ani 10h
    lxi d,world_health_art
    jz world_health_choose
    lxi d,world_health_art + 28
world_health_choose:
    ; Each side has two 14-byte glyphs: +0 spent, +14 remaining. A slot
    ; shows the remaining glyph while health is left, so full health draws
    ; three equal markers instead of skipping past the pair.
    mov a,c
    ora a
    jz world_health_row
    mov a,e
    adi 14
    mov e,a
    jnc world_health_row
    inr d
world_health_row:
    ldax d
    mov m,a
    inx d
    mov a,h
    ori 20h
    mov h,a
    ldax d
    mov m,a
    inx d
    mov a,h
    ani 0dfh
    mov h,a
    inr l
    mov a,l
    cpi 0ah
    jnz world_health_row
    mvi l,03h
    mov a,h
    ani 10h
    jnz world_health_right
    inr h
    jmp world_health_next
world_health_right:
    dcr h
world_health_next:
    ; One remaining unit is spent by each filled slot, left to right.
    mov a,c
    ora a
    jz world_health_counted
    dcr c
world_health_counted:
    dcr b
    jnz world_health_slot
    ret

world_clear_guard_hud:
    lxi h,0dd03h            ; the three guard columns, x=232..255
    mvi c,3
world_clear_hud_column:
    mvi b,7
world_clear_hud_row:
    xra a
    mov m,a
    mov a,h
    xri 20h
    mov h,a
    xra a
    mov m,a
    mov a,h
    xri 20h
    mov h,a
    inr l
    dcr b
    jnz world_clear_hud_row
    mvi l,3
    inr h
    dcr c
    jnz world_clear_hud_column
    ret

; Remaining minutes as two 3x5 digits at x=120..127, rows 4..8. Both
; actor planes carry the same bits, matching the health markers.
world_draw_time:
    xra a
    out 10h
    sta world_time_dirty
    lda world_min
    mvi c,0
world_time_divide:
    cpi 10
    jc world_time_digits_ready
    sui 10
    inr c
    jmp world_time_divide
world_time_digits_ready:
    mov b,a                 ; B = units
    mov a,c
    add a
    add a
    add c                   ; A = tens*5
    sta world_time_off_t
    mov a,b
    add a
    add a
    add b                   ; A = units*5
    sta world_time_off_u
    mvi d,0                 ; table offsets stay below 256
    mvi b,0                 ; B = row
world_time_row:
    mov a,b
    mov c,a
    lda world_time_off_t
    add c
    mov e,a
    lxi h,world_time_glyphs
    dad d
    mov a,m
    add a
    add a
    add a
    add a
    add a
    sta world_time_byte
    mov a,b
    mov c,a
    lda world_time_off_u
    add c
    mov e,a
    lxi h,world_time_glyphs
    dad d
    mov a,m
    mov c,a
    lda world_time_byte
    ora c
    mov c,a
    lxi h,0cf04h
    mov a,b
    add l
    mov l,a
    mvi a,0
    adc h
    mov h,a
    mov a,c
    mov m,a                 ; plane C000: one glyph byte per row
    mov a,h
    xri 20h
    mov h,a
    mov a,c                 ; A was the new H; reload the glyph
    mov m,a                 ; plane E000 carries the same bits
    mov a,h
    xri 20h
    mov h,a
    inr b
    mov a,b
    cpi 5
    jnz world_time_row
    ret

; Five rows per digit, bottom first (VRAM low addresses are the bottom
; scanlines); low three bits are the 3-pixel glyph.
world_time_glyphs:
    .db 7,5,5,5,7           ; 0
    .db 7,2,2,6,2           ; 1
    .db 7,4,7,1,7           ; 2
    .db 7,1,7,1,7           ; 3
    .db 1,1,7,5,5           ; 4
    .db 7,1,7,4,7           ; 5
    .db 7,5,7,4,7           ; 6
    .db 1,1,1,1,7           ; 7
    .db 7,5,7,5,7           ; 8
    .db 7,1,7,5,7           ; 9

world_health_art: .incbin "../build/health.bin"
world_action_lengths: .db 1,6,8,2,5,6,3,2,9,1,21
world_prince_art:
    .dw world_prince_ready_left,world_prince_ready_right
    .dw world_prince_draw_left,world_prince_draw_right
    .dw world_prince_attack_left,world_prince_attack_right
    .dw world_prince_block_left,world_prince_block_right
    .dw world_prince_hurt_left,world_prince_hurt_right
    .dw world_prince_dead_left,world_prince_dead_right
    .dw world_prince_advance_left,world_prince_advance_right
    .dw world_prince_retreat_left,world_prince_retreat_right
    .dw world_prince_pickup_left,world_prince_pickup_right
    .dw world_prince_crouch_left,world_prince_crouch_right
    .dw world_prince_drink_left,world_prince_drink_right
    .dw 0,0
    .dw world_prince_standup_left,world_prince_standup_right
    .dw world_prince_bump_left,world_prince_bump_right
    .dw world_prince_hardbump_left,world_prince_hardbump_right
    .dw world_prince_resheathe_left,world_prince_resheathe_right
    .dw world_prince_fastsheathe_left,world_prince_fastsheathe_right
world_guard_art:
    .dw world_guard_ready_left,world_guard_ready_right
    .dw 0,0
    .dw world_guard_attack_left,world_guard_attack_right
    .dw world_guard_blocked_left,world_guard_blocked_right
    .dw world_guard_hurt_left,world_guard_hurt_right
    .dw world_guard_dead_left,world_guard_dead_right
    .dw world_guard_advance_left,world_guard_advance_right
    .dw world_guard_retreat_left,world_guard_retreat_right
; Transient object storage is initialized by world_reset and excluded from
; the disk executable. It ends immediately below the foreground buffer.
world_guard_state = world_mask - world_object_bytes
world_gate_state = world_guard_state + 48
world_gate_hold = world_gate_state + world_gate_count * 2
world_loose_state = world_gate_hold + world_gate_count
world_plate_state = world_loose_state + world_loose_count
world_plate_hold = world_plate_state + world_plate_count
world_flask_state = world_plate_hold + world_plate_count
world_spike_state = world_flask_state + world_flask_count
world_spike_timer = world_spike_state + world_spike_count
world_patch_shown = world_spike_timer + world_spike_count
world_guard_slot: .dw world_guard_state
world_guard_row: .db 0
world_guard_dir: .db 0
world_guard_action: .db 0
world_guard_frame: .db 0
world_guard_wait: .db 0
world_guard_seed: .db 0
world_sword: .db 0
world_life: .db 3
world_kid_combat: .db 0
world_kid_frame: .db 0
world_sheathed: .db 0
world_keys: .db 0
; SPECIALK.S: min=725 game frames per "minute", t=60 minutes. 725 = 25*29,
; so two byte counters replace a 16-bit frame timestamp.
world_min: .db 0
world_time_sub: .db 0
world_time_major: .db 0
world_time_dirty: .db 0
world_time_byte: .db 0
world_time_off_t: .db 0
world_time_off_u: .db 0

; A gate is addressed by index even when its plate is in a different room.
; Index zero in the trigger table denotes the level exit.
world_reset:
    call world_reset_combat
    xra a
    sta world_exit_open
    sta world_last_hazard_room
    mvi a,60
    sta world_min
    mvi a,25
    sta world_time_sub
    mvi a,29
    sta world_time_major
    mvi a,1
    sta world_time_dirty
    xra a
    lxi h,world_loose_state
    mvi b,world_loose_count + world_plate_count * 2 + world_flask_count
world_reset_loose:
    mov m,a
    inx h
    dcr b
    jnz world_reset_loose
    lxi h,world_spike_initial
    lxi d,world_spike_state
    mvi b,world_spike_count
world_reset_spike_state:
    mov a,m
    add a                   ; initial 1 (extended) -> state 2 (raised)
    stax d
    inx h
    inx d
    dcr b
    jnz world_reset_spike_state
    lxi h,world_spike_timer
    lxi d,world_spike_state
    mvi b,world_spike_count
world_reset_spike_timer:
    ldax d
    ora a
    mvi a,0
    jz world_reset_spike_zero
    mvi a,15
world_reset_spike_zero:
    mov m,a
    inx d
    inx h
    dcr b
    jnz world_reset_spike_timer
    lxi h,world_gate_hold
    mvi b,world_gate_count
    xra a
world_reset_hold:
    mov m,a
    inx h
    dcr b
    jnz world_reset_hold
    lxi h,world_gate_initial
    lxi d,world_gate_state
    mvi b,world_gate_count
world_reset_gate:
    mov a,m
    stax d
    inx h
    inx d
    xra a
    stax d
    inx d
    dcr b
    jnz world_reset_gate
    ; Gates in world_gate_slam start open and are lowered as soon as the
    ; room carrying them (or the room on its right, which carries the seam
    ; patch of the same gate) is drawn. This shows the original slam.
    lxi h,world_gate_slam
world_reset_slam:
    mov a,m
    ora a
    jz world_reset_done
    inx h
    push h
    dcr a
    mov c,a
    add a
    lxi h,world_gate_state
    call world_index
    mvi m,15
    inx h
    mvi m,0
    mov a,c
    lxi h,world_gate_hold
    call world_index
    mvi m,1
    pop h
    jmp world_reset_slam
world_reset_done:
    ret

world_room_drawn:
    call world_enter_combat_room
    call world_release_slam
    call world_invalidate_patches
    call world_draw_objects
    jmp world_draw_time

; Clear the slam hold for gates whose room, or the room on its right
; (which paints the seam patch of that gate), is now on screen.
world_release_slam:
    call world_room_index
    inr a
    sta world_slam_room
    lhld walk_room
    lxi d,world_rec_left
    dad d
    mov e,m
    inx h
    mov d,m
    mov a,d
    ora e
    jz world_slam_no_left
    xchg
    lxi d,world_rec_number
    dad d
    mov a,m
    jmp world_slam_have_left
world_slam_no_left:
    xra a
world_slam_have_left:
    sta world_slam_left
    lxi h,world_gate_tiles
    lxi d,world_gate_hold
    mvi b,world_gate_count
world_slam_loop:
    mov a,m
    ora a
    rz
    mov c,a
    lda world_slam_room
    cmp c
    jz world_slam_clear
    lda world_slam_left
    cmp c
    jnz world_slam_next
world_slam_clear:
    xra a
    stax d
world_slam_next:
    inx h
    inx h
    inx d
    dcr b
    jnz world_slam_loop
    ret

world_slam_room: .db 0
world_slam_left: .db 0

; One call per game pose, not per retrace: KEEPTIME's unit is the 11 fps
; game frame. The clock stops while the Prince is dead, as in the original.
world_time_tick:
    lda world_life
    ora a
    rz
    lda world_min
    ora a
    jz world_time_expired
    lda world_time_sub
    dcr a
    sta world_time_sub
    ora a
    jnz world_time_tick_done
    mvi a,25
    sta world_time_sub
    lda world_time_major
    dcr a
    sta world_time_major
    ora a
    jnz world_time_tick_done
    mvi a,29
    sta world_time_major
    lda world_min
    dcr a
    sta world_min
    mvi a,1
    sta world_time_dirty
    lda world_min
    ora a
    jnz world_time_tick_done
world_time_expired:
    ; TOPCTRL.S: with no minutes left the attempt is over (YouLose). Reuse
    ; the existing loss path: it stops the clock, locks input, redraws the
    ; spent health markers and puts up CTRL+DOWN TO RESTART. The global
    ; Ctrl+Down hook reloads the level from any state. The HUD is marked
    ; dirty so the last minute reads 00 in the same pose as the loss.
    mvi a,1
    sta world_time_dirty
    jmp world_kill_prince
world_time_tick_done:
    ret

world_tick:
    ; Movement and combat retain their original sampling windows.
    lda world_edge
    sta world_keys
    di
    lda world_pickup_edge
    sta world_pickup_key
    xra a
    sta world_pickup_edge
    ei
    call world_time_tick
    call world_decay_gates
    call world_tick_spikes
    call world_clear_plates
    call world_sample_plates
    call world_combat_tick
    lda world_time_dirty
    ora a
    cnz world_draw_time
    jmp world_decay_loose

world_input:
    xra a
    sta world_suppress
    lda world_kid_combat
    ora a
    jnz world_input_combat
    lda world_state
    cpi 11
    jz world_input_combat
    ora a
    rnz                    ; cannot crouch while moving/in the air
world_input_combat:
    call world_combat_input
    jnc world_input_continue
    mvi a,1
    sta world_suppress
world_input_continue:
    ora a
    ret

world_room_index:
    lhld walk_room
    lxi d,18
    dad d
    mov a,m
    dcr a
    ret

world_index:
    mov e,a
    mvi d,0
    dad d
    ret

; A = X, B = story. Return A = room tile index.
world_tile_at:
    sui TILE_ORIGIN
    mvi c,0
world_tile_column:
    sui TILE_WIDTH
    jc world_tile_row
    inr c
    jmp world_tile_column
world_tile_row:
    mov a,b
    add a
    add a
    add b
    add a
    add c
    ret

; Rebuild visual contact from the same tile samples that drive the links.
; MOVER.S PUSHPP keeps a pressed plate down for pptimer poses and every
; fresh contact restarts that count. The hold also covers a plate pressed
; by a grabbed lip: that press happens after this tick has already drawn,
; so without it the next clear would erase the press before it is visible.
world_clear_plates:
    lxi h,world_plate_state
    lxi d,world_plate_hold
    mvi b,world_plate_count
world_plate_clear:
    ldax d
    ora a
    jz world_plate_clear_drop
    dcr a
    stax d
    mvi a,1
    jmp world_plate_clear_store
world_plate_clear_drop:
    xra a
world_plate_clear_store:
    mov m,a
    inx h
    inx d
    dcr b
    jnz world_plate_clear
    ret
world_mark_plate:
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lxi h,world_plate_tiles
    lxi d,world_plate_state
world_mark_loop:
    mov a,m
    ora a
    rz
    inx h
    cmp b
    jnz world_mark_next
    mov a,m
    cmp c
    jz world_mark_hit
world_mark_next:
    inx h
    inx d
    jmp world_mark_loop
world_mark_hit:
    mvi a,1
    stax d
    ; D points into world_plate_state; the parallel hold entry follows it.
    mov a,e
    adi world_plate_count
    mov e,a
    jnc world_mark_hold
    inr d
world_mark_hold:
    ; MOVER.S pptimer is five poses, but a grabbed lip is first drawn only
    ; when the hanging pose commits (~30 hardware frames). Keep the press
    ; visible through that commit instead of popping up before it appears.
    mvi a,15
    stax d
    ret

world_sample_plates:
    lda world_state
    cpi 3
    jc world_kid_plate
    cpi 7
    jc world_guard_plate
world_kid_plate:
    lda world_life
    ora a
    jz world_guard_plate
    call world_kid_tile
    jc world_guard_plate
    call world_press_tile
world_guard_plate:
    lda world_guard_action
    ora a
    rz
    cpi world_dead
    rz
    lda world_guard_row
    mov b,a
    lhld world_guard_slot
    mov a,m
    call world_tile_at
    jmp world_press_tile

; Records: room (1..24), tile, gate index (0 for exit), operation (+1/-1).
world_press_tile:
    push psw
    call world_mark_plate
    pop psw
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lxi h,world_button_links
world_button_link:
    mov a,m
    ora a
    rz
    cmp b
    jnz world_next_button
    inx h
    mov a,m
    dcx h
    cmp c
    jnz world_next_button
    push h
    push b
    inx h
    inx h
    mov a,m
    inx h
    mov b,m
    call world_activate_gate
    pop b
    pop h
world_next_button:
    lxi d,4
    dad d
    jmp world_button_link

world_activate_gate:
    ora a
    jz world_activate_exit
    dcr a
    add a
    lxi h,world_gate_state
    call world_index
    inx h
    mov a,b
    ora a
    jm world_close_gate
    mvi m,50               ; MOVER.S: gatetimer - gmaxval
    ret
world_close_gate:
    mvi m,0                ; stop the raise timer; the lift decays to 0
    ret
world_activate_exit:
    mvi a,1
    sta world_exit_open
    ; Force the exit frame to be restreamed from the now-open state.
    jmp world_invalidate_patches

world_decay_gates:
    lxi h,world_gate_state
    lxi d,world_gate_hold
    mvi b,world_gate_count
world_gate_tick:
    ldax d
    ora a
    jnz world_gate_skip_pair
    mov c,m
    inx h
    mov a,m
    ora a
    jz world_gate_lower
    dcr m
    mov a,c
    cpi 15
    jnc world_gate_tick_next
    adi 3
    cpi 16
    jc world_gate_keep_lift
    mvi a,15
    jmp world_gate_keep_lift
world_gate_lower:
    mov a,c
    ora a
    jz world_gate_tick_next
    dcr a
world_gate_keep_lift:
    dcx h
    mov m,a
    inx h
world_gate_tick_next:
    inx d
    inx h
    dcr b
    jnz world_gate_tick
    ret
world_gate_skip_pair:
    inx h
    jmp world_gate_tick_next

world_gate_threshold = 12
; Match the specific gate tile in this room and check its clearance.
world_gate_passable:
    push b
    push d
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lxi d,world_gate_state
    lxi h,world_gate_tiles
world_gate_lookup:
    mov a,m
    ora a
    jz world_gate_result
    inx h
    cmp b
    jnz world_gate_next
    mov a,m
    cmp c
    jz world_gate_clearance
world_gate_next:
    inx h
    inx d
    inx d
    jmp world_gate_lookup
world_gate_clearance:
    ldax d
    cpi world_gate_threshold
    cmc
world_gate_result:
    pop d
    pop b
    ret

; A is the tile newly occupied following a step or landing. Latch loose
; floor contact; a careful step onto spikes is safe, but a landing is not.
world_hazard_fall:
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lda world_last_hazard_room
    cmp b
    jnz world_hazard_new
    lda world_last_hazard_tile
    cmp c
    jnz world_hazard_new
    ; A landing is a new spike impact even if X did not change.
    lda world_state
    cpi 3
    jz world_hazard_new
    cpi 4
    rnz
world_hazard_new:
    mov a,b
    sta world_last_hazard_room
    mov a,c
    sta world_last_hazard_tile
    lhld walk_room
    mov e,m
    inx h
    mov h,m
    mov l,e
    mov a,c
    call world_index
    call read_terrain_id
    cpi 11
    jz world_trigger_loose
    cpi 2
    rnz
    lda world_state
    cpi 3                   ; jumping
    jz world_check_active_spikes
    cpi 4                   ; falling
    jz world_check_active_spikes
    lda walk_held
    ani 20h
    rnz
world_check_active_spikes:
    lda world_last_hazard_tile
    mov c,a
    lxi h,world_spike_tiles
    lxi d,world_spike_state
    call world_object_lookup
    rnc
    mov a,m
    dcr a
    cpi 2                   ; only extending (1) or raised (2)
    rnc
    mvi m,2                 ; leave the spikes raised under the body
    lxi d,world_spike_timer - world_spike_state
    dad d
    mvi m,0
    jmp world_kill_prince

world_exit_open: .db 0
world_last_hazard_room: .db 0
world_last_hazard_tile: .db 0

; Spikes spring when the Prince passes over them (same shelf, or one shelf
; above them at any height) and retract after a short timer.
; States: 0 retracted, 1 extending, 2 raised, 3 retracting.
world_spike_room: .db 0
world_spike_block: .db 0

world_tick_spikes:
    lxi h,world_spike_timer
    lxi d,world_spike_state
    mvi b,world_spike_count
world_spike_decay:
    mov a,m
    ora a
    jz world_spike_decay_next
    dcr m
    jnz world_spike_decay_next
    ldax d
    cpi 1
    jz world_spike_raise
    cpi 2
    jz world_spike_lower
    xra a                     ; retracting stop -> retracted
    stax d
    jmp world_spike_decay_next
world_spike_raise:
    mvi a,2                   ; partial -> fully raised
    stax d
    mvi m,15
    jmp world_spike_decay_next
world_spike_lower:
    mvi a,3                   ; raised -> retracting
    stax d
    mvi m,1
world_spike_decay_next:
    inx h
    inx d
    dcr b
    jnz world_spike_decay
    lda world_life
    ora a
    rz
    call world_room_index
    inr a
    sta world_spike_room
    ; A shaft has no supporting tile, but still has a column whose
    ; spikes must extend before the falling Prince reaches them.
    lda placement_dx
    adi walk_anchor
    call world_cell_index
    rc
    sta world_spike_block
    lxi h,world_spike_tiles
    mvi e,0
    mvi b,world_spike_count
world_spike_scan:
    mov a,m
    ora a
    rz
    mov c,a
    lda world_spike_room
    cmp c
    jnz world_spike_scan_next
    inx h
    mov a,m
    dcx h
    mov c,a
    lda world_spike_block
    cmp c
    jz world_spike_spring
    adi 10
    cmp c
    jz world_spike_spring
world_spike_scan_next:
    inx h
    inx h
    inr e
    dcr b
    jnz world_spike_scan
    ret
world_spike_spring:
    mov c,e
    mov a,c
    lxi h,world_spike_state
    call world_index
    mov a,m
    cpi 2
    jz world_spike_arm
    mvi a,1                   ; retracted or retracting -> extending
    mov m,a
    mov a,c
    lxi h,world_spike_timer
    call world_index
    mvi m,1
    ret
world_spike_arm:
    mov a,c
    lxi h,world_spike_timer
    call world_index
    mvi m,15
    ret

world_loose_slot:
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lxi h,world_loose_tiles
    lxi d,world_loose_state
    jmp world_object_lookup

; A = block centre. Return carry and HL = unconsumed item state.
world_item_at:
    cpi TILE_ORIGIN
    jc world_no_item
    cpi TILE_ORIGIN + 10*TILE_WIDTH
    jnc world_no_item
    cpi world_sword_x
    jnz world_item_flask
    lda world_row
    cpi world_sword_row
    jnz world_item_flask_center
    call world_room_index
    cpi world_sword_room - 1
    lxi h,world_sword
    jz world_item_available
world_item_flask_center:
    mvi a,world_sword_x
world_item_flask:
    call world_find_flask_at
    rnc
world_item_available:
    mov a,m
    ora a
    rnz
    stc
    ret
world_no_item:
    ora a
    ret
world_find_flask_at:
    mov d,a
    lda world_row
    mov b,a
    mov a,d
    call world_tile_at
    push psw
    call world_room_index
    inr a
    mov b,a
    pop psw
    mov c,a
    lxi h,world_flask_tiles
    lxi d,world_flask_state
world_object_lookup:
    mov a,m
    ora a
    rz
    inx h
    cmp b
    jnz world_object_next
    mov a,m
    cmp c
    jz world_object_found
world_object_next:
    inx h
    inx d
    jmp world_object_lookup
world_object_found:
    xchg
    stc
    ret

    .include "world_patches.inc"
    .include "world_room_io.inc"
