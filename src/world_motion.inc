; WORLD locomotion, collision and the 256-row foreground mask.
; Included only when WORLD is set. world_objects.inc owns the hooks
; world_reset/world_room_drawn/world_tick/world_input/world_compose_guard/
; world_prince_pose/world_gate_passable/world_exit_open.

; ---------------------------------------------------------------------------
; State

world_row:        .db 0
world_band_base:  .db world_band_base_row0
world_state:      .db 0          ; 0 idle 1 walk 2 run 3 jump 4 fall 5 ledge 6 climb 7 turn 8 external 9 reverse 10 climbdown 11 brake
world_ledge_x:    .db 0
world_fall_depth: .db 0
world_fall_step_px: .db 0        ; per-pose descent inside one room story
world_fall_rem:   .db 0          ; leftover pixels spread over the first poses
world_fall_drift: .db 0          ; horizontal drift per pose (original entry fall)
world_fall_landing_band: .db 0
world_start_fall: .db 0          ; the first fall is the level-entry stepfall
world_probe_x:    .db 0
world_foot_x:     .db 0          ; physical foot contact for this probe
world_stairs_index: .db 0
world_stairs_col:   .db 0
world_end:        .dw 0
world_kid_action: .db 0
world_suppress:   .db 0
world_edge:       .db 0
world_pose_base:  .db 0
world_wall_lock:  .db 0          ; collision lane bit retained while held
world_wall_hit:   .db 0
world_foot_tested: .db 0
world_careful_dx: .db 0
world_jump_run:   .db 0          ; 1 while the current jump is a running jump
world_ledge_room: .dw 0
world_ledge_origin: .db 0
world_ledge_hang_x: .db 0
world_ledge_probe_x: .db 0
world_ledge_attempt: .db 0
world_ledge_crossed: .db 0
world_ledge_hang_sample: .db 0
world_ledge_origin_support: .db 0
world_ledge_expect_col: .db 0
world_ledge_start_room: .dw 0
world_erase_band: .db 0          ; band of the pose still on screen
world_erase_pending: .db 0       ; clear it inside the timed commit
wclip_rows:       .db 0
wclip_col:        .db 0

; Keep a clipped bottom-tier fall above the status strip (HUD low 4..10;
; the actor's feet sit six rows above the band base).
world_fall_band_min = 5

; CTRL.S StepOffFwd is 3 Apple pixels; the step itself is 5. Scale the
; step onto the 24-px tile grid (5 * 24 / 14 = 9).
world_step_off = (5 * TILE_WIDTH + 7) / 14
; CTRL.S StepOffFwd is 3 Apple pixels: probe just past that zone.
world_step_edge = (3 * TILE_WIDTH + 13) / 14

; Standing frame 15 extends six columns either side of the loaded foot,
; and 41 lines up from the landing line (band base plus six in VRAM).
world_land_radius = 6
world_land_foot_row = 6
world_land_rows = 41

; ---------------------------------------------------------------------------
; Reset: called after the room pointer is valid, before the first redraw.

world_motion_reset:
    mvi a,world_start_row
    sta world_row
    mvi a,world_start_direction
    sta walk_direction
    lxi h,walk_start_room
    shld walk_room
    mvi a,walk_initial_dx
    sta placement_dx
    call world_update_band
    xra a
    sta world_state
    sta world_kid_action
    sta world_suppress
    sta world_edge
    sta world_pose_base
    sta world_wall_lock
    sta world_wall_hit
    sta world_foot_tested
    sta world_fall_depth
    sta world_fall_rem
    sta world_fall_step_px
    sta world_fall_drift
    sta world_start_fall
    sta world_erase_pending
    ; The canonical entry can begin in mid-air. Play the original
    ; stepfall from the first frame instead of standing at the edge.
    call world_probe_here_floor
    jc world_reset_ground
    mvi a,1
    sta world_start_fall
    call world_begin_fall
    ret
world_reset_ground:
    call world_idle_pose
    shld cursor
    ret

world_dir_left:
    lda walk_direction
    cpi 1
    ret

world_anchor_x:
    lda placement_dx
    adi walk_anchor
    ret

world_probe_here_floor:
    call world_anchor_x
    jmp world_probe_floor

; Terminal finalizers jump into the main loop and never return.  Call them
; with jmp, not call, so no return address is left on the stack.
world_finish_cursor:
    lhld cursor
    jmp world_finish_hl

world_row_dec:
    lda world_row
    dcr a
    sta world_row
    ret

world_anchor_lane:
    call world_anchor_x
    jmp lane_step

world_foot_support:
    call world_probe_foot_tile
    jmp world_kind_support

world_room_ptr:
    lhld walk_room
    mov e,m
    inx h
    mov h,m
    mov l,e
    ret

world_update_band:
    lda world_row
    mov e,a
    mvi d,0
    lxi h,world_band_table
    dad d
    mov a,m
    sta world_band_base
    ret

world_idle_pose:
    call world_dir_left
    lxi h,walk_left_idle
    rz
    lxi h,walk_right_idle
    ret

; ---------------------------------------------------------------------------
; Per-pose driver. Entered from advance_walk after the previous pose committed.

world_advance:
    lda world_state
    cpi 8
    jz world_advance_stairs
    call world_tick
    call world_climb_down
    jc world_action_entered
    call world_input
    lda world_life
    ora a
    jz world_idle_floor_ok
    lda world_wall_hit
    ora a
    jz world_no_wall_hit
    xra a
    sta world_wall_hit
    lda world_state
    dcr a
    cpi 2
    jc world_wall_ground
    jmp world_no_wall_hit
world_no_wall_hit:
    ; Test the old stance before input can change its facing.
    lda world_state
    cpi 7
    jz world_advance_turn
    ora a
    jnz world_active_action
    call world_probe_here_floor
    jnc world_action_drop
world_active_action:
    lda world_suppress
    ora a
    jnz world_idle_floor_ok
    call world_default_action
    sta world_kid_action
    lda world_state
    ora a
    jnz world_advance_state
    lda world_kid_action
    ora a
    jz world_idle_floor_ok
    jmp world_dispatch_action

world_dispatch_action:
    cpi 1
    jz world_action_walk
    cpi 2
    jz world_action_run
    cpi 3
    jz world_action_jump
    cpi 4
    jz world_action_stand_jump
    cpi 5
    jz world_action_climb
    cpi 6
    jz world_action_drop
    cpi 7
    jz world_action_turn
    jmp world_hold_idle

world_action_walk:
    jmp world_begin_walk
world_action_run:
    call world_begin_run
    jmp world_action_entered
world_action_jump:
    mvi a,1
    sta world_jump_run
    call world_begin_jump
    jmp world_action_entered
world_action_stand_jump:
    call world_begin_stand_jump
    jmp world_action_entered
world_action_climb:
    call world_begin_climb
    jmp world_action_entered
world_action_drop:
    call world_begin_fall
    jmp world_action_entered
world_action_turn:
    call world_begin_turn
world_action_entered:
    jmp world_finish_cursor

; Up is an edge for a jump; when hanging, holding it pulls the Prince up.
world_default_action:
    lda world_state
    cpi 5
    jz world_ledge_keys
    cpi 3
    jz world_air_ignore
    cpi 4
    jz world_air_ignore
    cpi 10
    jz world_air_ignore
    cpi 11
    jz world_air_ignore
    lda world_edge
    ani 2
    jz world_default_dir
    lda walk_held
    ani 5
    jz world_default_up
    lda world_state
    cpi 2
    mvi a,3
    rz
    call world_desired_facing
    mvi a,4
    ret
world_default_up:
    mvi a,5
    ret
world_ledge_keys:
    ; A fresh Down lets go even while Up is still held from the grab.
    lda world_edge
    ani 8
    mvi a,6
    rnz
    lda walk_held
    ani 2
    mvi a,5
    rnz
    ; Hanging is maintained only while Shift stays held.
    lda walk_held
    ani 20h
    jz world_ledge_keys_drop
    xra a
    ret
world_ledge_keys_drop:
    mvi a,6
    ret
world_default_dir:
    lda walk_held
    ani 5
    mov c,a
    jz world_default_unlock
    lda world_wall_lock
    ana c
    jnz world_idle_stop
world_default_unlock:
    xra a
    sta world_wall_lock
world_default_unlocked:
    ; A started step keeps its own animation and facing.
    lda world_state
    cpi 1
    jz world_step_dir
    ; Held lane continues a run; a fresh lane works even if released
    ; between poses.
    lda walk_held
    ani 5
    mov b,a
    ora a
    jnz world_have_lane
    lda world_edge
    ani 5
    mov b,a
    ora a
    jz world_idle_stop
world_have_lane:
    mov a,b
    call world_desired_side
    mvi a,7
    rnz
    ; Shift requests a careful step; a quick tap must survive retrace.
    lda walk_held
    ani 20h
    mov c,a
    lda world_edge
    ani 20h
    ora c
    jz world_start_running
    ; While running Shift does not abort motion. At rest a held
    ; Shift+lane after an earlier step must wait for a fresh command.
    lda world_state
    cpi 2
    jz world_careful_start
    lda world_edge
    ani 25h
    jz world_idle_stop
world_careful_start:
    mvi a,1
    ret
world_idle_stop:
    xra a
    ret
world_start_running:
    mvi a,2
    ret
world_step_dir:
    lda walk_direction
    mov c,a
    lda walk_held
    mov b,a
    ana c
    jz world_idle_stop
    mov a,b
    ani 20h
    jz world_start_running
    ; While the foot is still untested, a held cautious approach keeps
    ; stepping. After the edge probe has run, wait for a fresh command.
    lda world_foot_tested
    ora a
    jz world_careful_start
    lda world_edge
    mov b,a
    ani 20h
    jnz world_careful_start
    mov a,b
    ana c
    jz world_idle_stop
    mvi a,1
    ret

; GENCTRL clears input while jumping or falling. Acting on a lane key here
; would flip the facing in the air and snap the sprite at the landing.
world_air_ignore:
    xra a
    ret

world_desired_facing:
    lda walk_held
world_desired_side:
    ani 4
    jnz world_want_facing
    inr a
world_want_facing:
    mov c,a
    lda walk_direction
    cmp c
    mov a,c
    sta walk_direction
    ret

; ---------------------------------------------------------------------------
; Public starters

; Terminal walk starter: both its normal start and its wall-reaction branch
; enter the main loop, so callers must jump here.
world_begin_walk:
    xra a
    sta world_careful_dx
    call world_careful_stride
    jc world_careful_move
    lda world_foot_tested
    ora a
    jnz world_careful_off
    ; Open passage with no floor ahead is a bare edge; keep the F05
    ; rubble/masonry reaction when the passage itself is blocked.
    call world_ahead_barrier
    jnc world_wall_ground
world_careful_test:
    mvi a,1
    sta world_foot_tested
    call world_dir_left
    lxi h,testfoot_left
    lxi d,testfoot_left_end
    jz world_walk_start
    lxi h,testfoot_right
    lxi d,testfoot_right_end
    jmp world_walk_start
world_careful_off:
    mvi a,careful_full
    call world_fwd_to_screen
    jmp world_step_action
world_careful_move:
    mov a,d
world_step_action:
    sta world_careful_dx
    lxi h,careful_right
    ora a
    jp world_step_index
    lxi h,careful_left
    cma
    inr a
world_step_index:
    dcr a
    add a
    add a
    mov e,a
    mvi d,0
    dad d
    mov c,m
    inx h
    mov b,m
    inx h
    mov e,m
    inx h
    mov d,m
    mov h,b
    mov l,c
world_walk_start:
    shld cursor
    xchg
    shld world_end
    mvi a,1
    sta world_state
    xra a
    jmp world_action_entered

world_begin_run:
    call world_dir_left
    lxi h,run_left
    lxi d,run_left_end
    jz world_run_start
    lxi h,run_right
    lxi d,run_right_end
world_run_start:
    shld cursor
    xchg
    shld world_end
    mvi a,2
    sta world_state
    xra a
    ret

world_begin_jump:
    call world_dir_left
    lxi h,jump_left
    lxi d,jump_left_end
    jz world_jump_start
    lxi h,jump_right
    lxi d,jump_right_end
world_jump_start:
    shld cursor
    xchg
    shld world_end
    mvi a,3
    sta world_state
    xra a
    mvi a,1
    ret

world_begin_stand_jump:
    call world_dir_left
    lxi h,standing_jump_left
    lxi d,standing_jump_left_end
    jz world_sjump_start
    lxi h,standing_jump_right
    lxi d,standing_jump_right_end
world_sjump_start:
    shld cursor
    xchg
    shld world_end
    mvi a,3
    sta world_state
    xra a
    sta world_jump_run
    mvi a,1
    ret

world_begin_turn:
    call world_dir_left
    lxi h,turn_left
    lxi d,turn_left_end
    jz world_turn_start
    lxi h,turn_right
    lxi d,turn_right_end
world_turn_start:
    shld cursor
    xchg
    shld world_end
    mvi a,7
    sta world_state
    xra a
    ; Rebase the sprite anchor without moving the weight-bearing foot.
    call world_dir_left
    lda placement_dx
    jz world_turn_rebase_left
    ; Clamp at the raster edge instead of wrapping to the other side.
    adi walk_anchor
    adi world_facing_span
    jnc world_turn_store
    mvi a,255
    jmp world_turn_store
world_turn_rebase_left:
    adi walk_anchor
    sui world_facing_span
    jnc world_turn_store
    xra a
world_turn_store:
    sui walk_anchor
    sta placement_dx
    ret

; Running reversal. walk_direction already holds the requested facing;
; the runturn record named for the old facing carries the skid.
world_begin_reverse:
    call world_dir_left
    lxi h,reverse_right
    lxi d,reverse_right_end
    jz world_reverse_start
    lxi h,reverse_left
    lxi d,reverse_left_end
world_reverse_start:
    shld cursor
    xchg
    shld world_end
    mvi a,9
    sta world_state
    xra a
    ret

world_begin_fall:
    lda world_state
    cpi 4
    jz world_fall_keep_from
    xra a
    sta world_fall_depth
world_fall_keep_from:
    xra a
    sta world_jump_run
    ; CTRL.S startfall zeroes CharSword so a falling Prince can grab.
    ; Keep hurt/death animations; drop every other combat action.
    lda world_kid_combat
    cpi world_dead
    jz world_fall_keep_action
    cpi world_hurt
    jz world_fall_keep_action
    xra a
    sta world_kid_combat
    sta world_kid_frame
world_fall_keep_action:
    ; Spread one story of descent over the four pose transitions so the
    ; last pose meets the next row's band base without a snap.
    mvi a,world_row_stride / 4
    sta world_fall_step_px
    mvi a,world_row_stride & 3
    sta world_fall_rem
    lda world_start_fall
    ora a
    jz world_fall_no_drift
    mvi a,8
    sta world_fall_drift
    jmp world_fall_pose
world_fall_no_drift:
    xra a
    sta world_fall_drift
world_fall_pose:
    call world_dir_left
    lxi h,world_fall_left
    lxi d,world_fall_left_end
    jz world_fall_start
    lxi h,world_fall_right
    lxi d,world_fall_right_end
world_fall_start:
    shld cursor
    xchg
    shld world_end
    mvi a,4
    sta world_state
    xra a
    ret

world_begin_ledge:
    lda world_ledge_hang_x
    sui walk_anchor
    sta placement_dx
    call world_dir_left
    lxi h,world_ledge_left
    jz world_ledge_start
    lxi h,world_ledge_right
world_ledge_start:
    shld cursor
    shld world_end
    mvi a,5
    sta world_state
    xra a
    sta world_start_fall
    ret

world_begin_climb:
    lda world_state
    cpi 5
    jz world_climb_anim
    call world_try_stairs
    rc
    call world_dir_left
    lxi h,vertical_left
    lxi d,vertical_left_end
    jz world_vertical_jump
    lxi h,vertical_right
    lxi d,vertical_right_end
world_vertical_jump:
    jmp world_jump_start
world_climb_anim:
    call world_dir_left
    lxi h,world_climb_left
    lxi d,world_climb_left_end
    jz world_climb_start
    lxi h,world_climb_right
    lxi d,world_climb_right_end
world_climb_start:
    shld cursor
    xchg
    shld world_end
    mvi a,6
    sta world_state
    xra a
    ret

; ---------------------------------------------------------------------------
; State advancement

world_advance_state:
    lda world_state
    cpi 1
    jz world_advance_walk
    cpi 2
    jz world_advance_run
    cpi 3
    jz world_advance_jump
    cpi 4
    jz world_advance_fall
    cpi 5
    jz world_advance_ledge
    cpi 6
    jz world_advance_climb
    cpi 7
    jz world_advance_turn
    cpi 9
    jz world_advance_reverse
    cpi 10
    jz world_advance_climbdown
    cpi 11
    jz world_advance_brake
    jmp world_hold_idle

world_cursor_at_end:
    lhld cursor
    xchg
    lhld world_end
    ; world_end is the first record after the action, not a drawable pose.
    push d
    lxi d,-pose_size
    dad d
    pop d
    jmp compare_de

world_advance_walk:
    ; A started step is atomic: finish its animation and stride even if
    ; Shift or the lane key is released during the first pose.
    call world_cursor_at_end
    jz world_walk_finish
    jmp world_next_pose

world_walk_finish:
    lda world_careful_dx
    ora a
    jz world_walk_after_move
    mov d,a
    call world_step_dx
    jnc world_wall_ground
    lda world_state
    cpi 4
    jz world_action_entered
world_walk_after_move:
    lda world_kid_action
    ora a
    jz world_hold_idle
    cpi 1
    jnz world_dispatch_action
    jmp world_begin_walk

; Apple II COLL.S GETFWDDIST shortens a careful step at an edge or
; barrier. A stride is shorter than one tile, so back up an unsupported
; endpoint until both body passage and foot support agree.
world_careful_stride:
    ; GETFWDDIST can reach 13 units at an edge. If the next tile
    ; is clear, use the natural 11-unit stride instead (not step14).
    mvi a,1
    call world_careful_check
    rnc
    mvi a,careful_probe
    call world_careful_check
    mvi c,careful_probe
    jnc world_careful_bound
    mvi a,careful_full
    call world_careful_check
    rc
    mvi c,careful_full
world_careful_bound:
    ; Within one tile, bisect the supported prefix [B,C) rather
    ; than rechecking an unsupported seam for every screen pixel.
    mvi b,0
world_careful_bisect:
    mov a,b
    add c
    rar
    cmp b
    jz world_careful_found
    push b
    push psw
    call world_careful_check
    pop d
    pop b
    jnc world_careful_limit
    mov b,d
    jmp world_careful_bisect
world_careful_limit:
    mov c,d
    jmp world_careful_bisect
world_careful_found:
    ora a
    rz
    call world_fwd_to_screen
    mov d,a
    stc
    ret
world_careful_check:
    call world_fwd_to_screen
    mov d,a
    call world_anchor_lane
    jc world_seam_floor_ok
    push d
    call world_probe_step_floor
    pop d
    ret

; A = wrapped target anchor from lane_step, D = signed candidate stride.
; Carry set when the target resolves to supported floor either in this
; room's edge bleed or after the seam transition (with open passage).
world_seam_floor_ok:
    push d
    push psw
    call world_bleed_floor
    pop b
    jc world_seam_floor_ret
    mov a,d
    ora a
    mov a,b
    jm world_seam_floor_left
    lxi d,world_rec_right
    adi lane_overshoot_right
    jmp world_seam_floor_probe
world_seam_floor_left:
    lxi d,world_rec_left
    adi lane_overshoot_left
world_seam_floor_probe:
    push psw
    call world_link
    pop b
    jnc world_seam_floor_ret
    mov a,b
    call world_weight_x
    sta world_foot_x
    lxi d,world_rec_number
    dad d
    mov a,m
    call world_floor_room
world_seam_floor_ret:
    pop d
    ret

world_advance_run:
    lda world_kid_action
    cpi 1                   ; Shift does not abort a run
    jz world_run_continue
    cpi 2
    jz world_run_continue
    cpi 3
    jz world_action_jump
    cpi 4
    jz world_action_stand_jump
    cpi 7                   ; opposite lane: play the runturn skid
    jnz world_run_stop
    call world_begin_reverse
    jmp world_action_entered
world_run_continue:
    ; CTRL.S arunning: only forward + a fresh Down, after jump dispatch.
    lda world_edge
    ani 8
    jz world_run_stride
    mvi a,world_crouch
    sta world_kid_combat
    mvi a,world_dive_first
    call world_low_step
    jmp world_idle_floor_ok
world_run_stride:
    call world_apply_run_pose
    jnc world_wall_ground
    lda world_state
    cpi 4
    jz world_action_entered
    call world_cursor_at_end
    jz world_run_loop
    jmp world_next_pose
world_run_loop:
    call world_dir_left
    lxi h,cycle_left
    jz world_run_cycle
    lxi h,cycle_right
world_run_cycle:
    shld cursor
    jmp world_finish_hl
world_run_stop:
    lda walk_direction
    cpi 1
    lxi h,brake_left
    lxi d,brake_left_end
    jz world_brake_start
    lxi h,brake_right
    lxi d,brake_right_end
world_brake_start:
    shld cursor
    xchg
    shld world_end
    mvi a,11
    sta world_state
    xra a
    jmp world_action_entered

world_advance_brake:
    call world_cursor_at_end
    jz world_hold_idle
    jmp world_next_pose

world_apply_run_pose:
    lhld cursor
    lxi d,world_pose_dx
    dad d
    mov d,m
    mov a,d
    ora a
    jz world_run_no_dx
    jmp world_step_dx
world_run_no_dx:
    stc
    ret

; The runturn skid: every pose carries its own displacement, input is
; ignored until the aboutface completes, then the new run begins.
world_advance_reverse:
    lda world_kid_action
    cpi 3
    jz world_action_jump
    cpi 4
    jz world_action_stand_jump
    call world_apply_run_pose
    lda world_state
    cpi 4
    jz world_action_entered
    call world_cursor_at_end
    jz world_reverse_done
    jmp world_next_pose
world_reverse_done:
    lda world_kid_action
    cpi 2
    jz world_resume_reverse_run
    cpi 1
    jz world_action_walk
    jmp world_hold_idle
world_resume_reverse_run:
    call world_begin_run
    call world_dir_left
    lxi h,reverse_cycle_left
    jz world_resume_reverse_pose
    lxi h,reverse_cycle_right
world_resume_reverse_pose:
    shld cursor
    jmp world_action_entered

world_advance_jump:
    call world_apply_air_pose
    jc world_jump_go
    lda placement_dx
    adi walk_anchor
    call world_probe_passage
    jc world_jump_hit
world_jump_go:
    lda world_state
    cpi 5
    jz world_action_entered
    call world_cursor_at_end
    jz world_jump_land
    jmp world_next_pose
world_jump_land:
    call world_probe_here_floor
    jc world_jump_floor
    xra a
    sta world_jump_run
    call world_begin_fall
    jmp world_finish_cursor
world_jump_floor:
    ; Run the landing hook while world_state is still the jump: the hazard
    ; treats 3/4 as a landing, so active spikes impale even with Shift.
    call world_loose_landed
    lda world_kid_combat
    ora a
    jnz world_jump_land_idle
    lda world_jump_run
    ora a
    jz world_jump_land_idle
    xra a
    sta world_jump_run
    ; SEQTABLE.S runjump ends with rjlandrun and continues at runcyc1:
    ; resume the cycle instead of replaying the run's startup poses.
    call world_begin_run
    call world_dir_left
    lxi h,cycle_left
    jz world_land_run_start
    lxi h,cycle_right
world_land_run_start:
    shld cursor
    jmp world_action_entered
world_jump_land_idle:
    xra a
    sta world_jump_run
    jmp world_idle_floor_ok

world_apply_air_pose:
    ; Only the reach at the apex of a vertical jump can meet the upper lip.
    lhld cursor
    lxi d,world_pose_flags
    dad d
    mov a,m
    ani 7
    cpi 2
    jnz world_air_motion
    lda walk_held
    ani 22h
    jz world_check_ceiling
    call world_find_ledge
    jnc world_check_ceiling
    call world_begin_ledge
    stc
    ret
world_check_ceiling:
    ; SEQTABLE jumpup shares highjump through the first 79. Only the
    ; four extra 79s precede the common five-pose hangdrop. The five
    ; reach records span less than a page, so low-byte distance suffices.
    lda cursor
    mov b,a
    lda world_end
    sub b
    cpi 10 * pose_size
    jnz world_air_motion
    lhld walk_room
    push h
    lda world_row
    push psw
    call world_story_above
    jnc world_ceiling_solid
    ; CTRL.S DoJumphigh: standing base plus jumpupangle (-6 at 24/14).
    call world_anchor_x
    call world_weight_x
    sui 10
    call world_probe_tile
    cpi 20
    jz world_ceiling_solid
    call world_kind_support
    jnc world_ceiling_open
world_ceiling_solid:
    lhld cursor
    lxi d,4 * pose_size
    dad d
    shld cursor
world_ceiling_open:
    pop psw
    sta world_row
    pop h
    shld walk_room
    stc
    ret
world_air_motion:
    lhld cursor
    lxi d,world_pose_dx
    dad d
    mov d,m
    mov a,d
    ora a
    jnz world_step_dx
    stc
    ret

world_advance_fall:
    call world_try_fall_grab
    jc world_action_entered
    call world_cursor_at_end
    jz world_fall_next_row
    call world_defer_erase
    call world_fall_descend
    call world_fall_advance_x
    lda world_state
    cpi 4
    jz world_next_pose
    jmp world_idle_floor_ok

; One animation step of descent. world_row_stride is spread over the four
; pose transitions, so the last fall pose meets the next row's band base
; exactly. A bottom-tier fall is clamped above the status strip.
world_fall_descend:
    lda world_fall_step_px
    mov b,a
    lda world_fall_rem
    ora a
    jz world_fall_descend_band
    dcr a
    sta world_fall_rem
    inr b
world_fall_descend_band:
    lda world_band_base
    sub b
    jc world_fall_descend_clamp
    cpi world_fall_band_min
    jc world_fall_descend_clamp
    sta world_band_base
    ret
world_fall_descend_clamp:
    mvi a,world_fall_band_min
    sta world_band_base
    ret

; Entry and footsteps carry forward momentum; a loose board drops in place.
world_fall_advance_x:
    lda world_fall_drift
    ora a
    rz
    mov d,a
    jmp world_fall_step

; Move the airborne Prince by D. Only terrain passability applies; the
; fall's own row transition handles the descent. Room seams are ignored.
world_fall_step:
    push d
    call world_anchor_lane
    jc world_fall_step_stop
    push psw
    call world_probe_passage
    pop b
    jnc world_fall_step_hit
    ; A horizontal drift must also clear the story the fall is about to
    ; enter, or the body lands inside that story's wall (room 8 row2).
    lda world_row
    cpi 2
    jnc world_fall_step_commit
    inr a
    sta world_row
    push b
    mov a,b
    call world_probe_passage
    pop b
    push psw
    call world_row_dec
    pop psw
    jnc world_fall_step_hit
world_fall_step_commit:
    mov a,b
    sui walk_anchor
    sta placement_dx
    pop d
    stc
    ret
world_fall_step_hit:
    pop d
    lda placement_dx
    adi walk_anchor
    call world_probe_floor
    jc world_fall_step_ground
    jmp world_fall_bounce
world_fall_step_ground:
    call world_start_hardbump
    lda walk_direction
    sta world_wall_lock
    xra a
    sta world_state
    ret
world_fall_step_stop:
    pop d
    xra a
    ret

; Holding Up/Shift within grablead of the next floor catches the ledge
; just left (CTRL.S fallon). world_find_ledge probes one story above its
; current row, so present the landing story as current; the climb then
; decrements back to the ledge. On success the band snaps to the landing
; story, like CharY = FloorY, so the hang pose aligns with the ledge.
; The scripted entry stepfall and the bottom-room transition do not grab;
; depth of three or more stands for "falling too fast" (grabspeed).
world_try_fall_grab:
    lda walk_held
    ani 22h
    rz
    lda world_start_fall
    ora a
    rnz
    lda world_fall_depth
    cpi 3
    rnc
    lda world_row
    cpi 2
    jnc world_no_support
    inr a
    mov e,a
    mvi d,0
    lxi h,world_band_table
    dad d
    mov a,m
    sta world_fall_landing_band
    mov c,a
    lda world_band_base
    sub c
    jc world_no_support
    cpi 26                  ; CTRL.S grablead is 25 px
    jnc world_no_support
    lda world_row
    inr a
    sta world_row
    call world_find_ledge
    jnc world_fall_grab_fail
    call world_defer_erase
    lda world_fall_landing_band
    sta world_band_base
    call world_begin_ledge
    stc
    ret
world_fall_grab_fail:
    call world_row_dec
    ora a
    ret

world_fall_next_row:
    lxi h,world_fall_depth
    inr m
    lda world_row
    cpi 2
    jz world_fall_bottom
    inr a
    sta world_row
    call world_settle_band
    jmp world_fall_check_support
world_fall_bottom:
    lxi d,world_rec_down
    call world_link
    jnc world_fall_fatal
    shld walk_room
    xra a
    sta world_row
    sta world_start_fall
    call world_update_band
    call show_walk_room
world_fall_check_support:
    call world_probe_here_floor
    jc world_fall_landed
    call world_begin_fall
    jmp world_action_entered
world_fall_fatal:
    call world_settle_band
    call world_kill_prince
    jmp world_idle_floor_ok
world_fall_landed:
    ; CTRL.S hitflr: spikes are checked before the fall-velocity classes.
    ; world_state is still 4 here, so the hazard treats this as a landing.
    call world_loose_landed
    xra a
    sta world_start_fall
    lda world_life
    ora a
    jz world_idle_floor_ok
    ; CHECKFLOOR: under OofVelocity is a soft landing (one story), under
    ; DeathVelocity hurts (two stories), anything deeper is a hard landing.
    lda world_fall_depth
    cpi 3
    jnc world_fall_hard_land
    cpi 2
    jnc world_fall_med_land
    ; CTRL.S softland (17) shares stoop's chx and frames 107–109.
    ; Don't replace a combat pose with the unarmed landing.
    lda world_kid_combat
    ora a
    cz world_start_crouch
    jmp world_idle_floor_ok
world_fall_med_land:
    ; CTRL.S medland branches to hdland1 when the last life is lost.
    lda world_life
    dcr a
    jz world_fall_hard_land
    call world_damage_prince
    ; medland: chy -2 and chx 1+2 before 108. The fall already
    ; deferred erasure of the airborne band.
    lxi h,world_band_base
    inr m
    inr m
    mvi a,world_hardland_forward
    call world_pose_shift_fwd_ground
    lda placement_dx
    sta world_pose_base
    jmp world_idle_floor_ok
world_fall_hard_land:
    call world_kill_prince
    ; SEQTABLE hardland: chx 3, chy -2, then hold 185 without dropdead.
    ; The shared collapse bank already uses a -3 baseline (158 vs 161).
    mvi a,world_hardland_forward
    call world_pose_shift_fwd_ground
    lxi h,world_band_base
    dcr m
    mvi a,world_death_last_frame
    sta world_kid_frame
    jmp world_idle_floor_ok

world_settle_band:
    call world_defer_erase
    jmp world_update_band

; The fall and the story settle move the commit band. Erasing the pose that
; is still on screen immediately, in the middle of the pose cycle, leaves the
; actor blank until the next commit lands. Remember the displayed band and
; clear it inside render_sprites, just before the replacement pose is copied,
; so both writes share one scanout window.
world_defer_erase:
    lda world_band_base
    sta world_erase_band
    mvi a,1
    sta world_erase_pending
    ret

; Zero the previous pose at the saved band. dirty_previous still describes
; that pose; four-row groups match the extents build_copy_spans committed.
world_clear_previous:
    xra a
    sta world_erase_pending
    sta wclip_col
    lxi h,dirty_previous
world_clear_column:
    mov e,m                 ; first strip row of the committed pose
    inx h
    mov d,m                 ; one past the last
    inx h
    push h
    mov a,d
    sub e
    jc world_clear_done
    jz world_clear_done
    mov a,e
    ani 0fch                ; copy_pose rounds both ends to four rows
    mov e,a
    mov a,d
    adi 3
    ani 0fch
    sub e
    rrc
    rrc
    mov b,a                 ; four-row groups
    ora a
    jz world_clear_done
    lda world_erase_band
    add e
    mov e,a                 ; VRAM low byte, matches emit_span
    lda wclip_col
    adi 0c0h
    mov d,a                 ; plane 0 page
    adi 20h
    mov h,a
    mov l,e                 ; plane 1 page
    xra a
world_clear_group:
    stax d
    mov m,a
    inr e
    inr l
    stax d
    mov m,a
    inr e
    inr l
    stax d
    mov m,a
    inr e
    inr l
    stax d
    mov m,a
    inr e
    inr l
    dcr b
    jnz world_clear_group
world_clear_done:
    pop h
    lda wclip_col
    inr a
    sta wclip_col
    cpi column_count
    jc world_clear_column
    ret

; Keep the static background and erase only committed actor spans. Used when
; the screen is hidden (room staging) or the pose is discarded.
world_erase_pose:
    xra a
    sta world_erase_pending
    lxi h,copy_spans
world_erase_span:
    mov a,m
    ora a
    jz world_erase_done
    add a
    add a
    mov b,a
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    inx h
    inx h
    xra a
world_erase_rows:
    stax d
    inr e
    dcr b
    jnz world_erase_rows
    jmp world_erase_span
world_erase_done:
    lxi h,dirty_previous
    jmp reset_bounds

world_advance_ledge:
    lda world_ledge_attempt
    call world_loose_broken
    jc world_ledge_drop
    lda world_kid_action
    cpi 5
    jz world_ledge_climb
    cpi 6
    jz world_ledge_drop
    jmp world_finish_cursor
world_ledge_climb:
    call world_begin_climb
    jmp world_finish_cursor
world_ledge_drop:
    ; Let go: if the current story has a floor underfoot the Prince lands
    ; on it; otherwise he falls to the story below.
    call world_probe_here_floor
    jc world_ledge_drop_landed
    call world_begin_fall
    jmp world_finish_cursor
world_ledge_drop_landed:
    call world_loose_landed
    jmp world_idle_floor_ok

world_advance_climb:
    call world_cursor_at_end
    jz world_climb_done
    ; HL = last pose, DE = cursor. The 17 records span less than
    ; one page. Commit UP on 140 -> 141, keeping the source draw band
    ; for the baked chx/chy offsets until the room handoff.
    mov a,l
    sub e
    cpi 11*pose_size
    jnz world_next_pose
    lda world_row
    ora a
    jnz world_climb_story
    mvi a,3
world_climb_story:
    dcr a
    sta world_row
    jmp world_next_pose
world_climb_done:
    lda world_ledge_x
    sui walk_anchor
    sta placement_dx
    lhld world_ledge_room
    xchg
    lhld walk_room
    call compare_de
    jz world_climb_same_room
    xchg
    shld walk_room
    call world_update_band
    call show_walk_room
    call world_fit_seam_landing
    jmp world_climb_landed
world_climb_same_room:
    call world_settle_band
world_climb_landed:
    call world_loose_landed
    jmp world_idle_floor_ok

; Destination art is already loaded. Move an occluded landing at most
; one tile in the climb direction, without changing the grabbed edge.
; The two ledge probe bytes are dead after the grab and serve as scratch.
world_fit_seam_landing:
    lda world_ledge_x
world_fit_seam_try:
    sta world_ledge_expect_col
    call world_standing_clear
    jc world_fit_seam_supported
    ora a
    rz
    mov c,a
    lda world_ledge_expect_col
    add c
    cpi walk_tile_left
    rc
    cpi walk_tile_right
    rnc
    mov c,a
    lda world_ledge_x
    sub c
    jp world_fit_seam_distance
    cma
    inr a
world_fit_seam_distance:
    cpi TILE_WIDTH + 1
    rnc
    mov a,c
    jmp world_fit_seam_try
world_fit_seam_supported:
    lda world_ledge_expect_col
    call world_probe_step_floor
    rnc
    lda world_ledge_expect_col
    sta world_ledge_x
    sui walk_anchor
    sta placement_dx
    ret

; A = anchor. Carry set if the standing window is clear. Otherwise A is
; the signed distance past the masked column, or zero outside the raster.
world_standing_clear:
    call world_weight_x
    sui world_land_radius
    jc world_standing_outside
    mov c,a
    adi 2 * world_land_radius
    jc world_standing_outside
    sta world_ledge_probe_x
world_standing_col:
    mov a,c
    rrc
    rrc
    rrc
    ani 1fh
    adi world_mask / 256
    mov h,a
    lda world_band_base
    adi world_land_foot_row
    mov l,a
    mvi e,world_land_rows
    mov a,c
    ani 7
    mov d,a
    mvi a,80h
world_standing_bit:
    dcr d
    jm world_standing_bit_ready
    rrc
    jmp world_standing_bit
world_standing_bit_ready:
    mov b,a
world_standing_row:
    mov a,m
    ana b
    jnz world_standing_blocked
    inr l
    dcr e
    jnz world_standing_row
    lda world_ledge_probe_x
    cmp c
    jz world_standing_free
    inr c
    jmp world_standing_col
world_standing_free:
    stc
    ret
world_standing_blocked:
    lda world_ledge_probe_x
    mov b,a
    mov a,c
    sub b
    dcr a
    mov b,a
    lda walk_direction
    ani 4
    mov a,b
    rz
    adi 2 * world_land_radius + 2
    ora a
    ret
world_standing_outside:
    xra a
    ret

world_advance_turn:
    call world_probe_here_floor
    jnc world_action_drop
    call world_cursor_at_end
    jz world_hold_idle
    ; CTRL turning: only frame 48 can jump straight to runstt1.
    ; HL = last turn pose, DE = cursor; the span is under 256 bytes.
    mov a,l
    sub e
    cpi 4 * pose_size
    jnz world_next_pose
    lda walk_direction
    mov b,a
    lda walk_held
    ani 27h                 ; forward alone, not Up or Shift
    cmp b
    jnz world_next_pose
    ; Frame 48 is at +8. Sequence 43's -1 lands at +7, the final
    ; turn origin already used by the planted world anchor.
    jmp world_action_run
world_next_pose:
    lhld cursor
    lxi d,pose_size
    dad d
    jmp world_finish_hl

world_hold_idle:
    ; A collapsed loose floor removes support even when standing still.
    call world_probe_here_floor
    jc world_idle_floor_ok
    call world_begin_fall
    jmp world_finish_cursor
world_idle_floor_ok:
    xra a
    sta world_state
    call world_idle_pose
    shld cursor
    jmp world_finish_hl

world_finish_hl:
    call world_fit_body_pose
    xra a
    sta world_edge
    sta world_kid_action
    jmp store_next_pose

; A = screen X. Nonzero when the foreground mask covers the walking line.
; Clobbers A, C, D, H, L; the caller keeps its cursor on the stack.
world_fg_at_line:
    mov c,a
    rrc
    rrc
    rrc
    ani 1fh
    adi world_mask / 256
    mov h,a
    lda world_band_base
    adi world_land_foot_row
    mov l,a
    mov a,c
    ani 7
    mov d,a
    mvi a,80h
world_fg_bit:
    dcr d
    jm world_fg_ready
    rrc
    jmp world_fg_bit
world_fg_ready:
    ana m
    ret

; A moving pose can reach a wall before its anchor does. Probe only
; when its leading edge leaves the anchor's eight-pixel strip; tile
; boundaries are strip-aligned. This is separate from step-off support.
world_fit_body_pose:
    lda world_state
    ora a
    rz
    cpi 10
    jz world_fit_body_ready
    cpi 11
    jz world_fit_body_ready
    cpi 4
    rnc
world_fit_body_ready:
    push h
    cpi 1
    jnz world_fit_flags
    lxi d,world_pose_dx
    dad d
    mov a,m
    jmp world_fit_reach
world_fit_flags:
    lxi d,world_pose_flags
    dad d
    mov a,m
    rrc
    rrc
    rrc
    ani 1fh
    sui 16
world_fit_reach:
    mov d,a
    call world_anchor_lane
    jc world_fit_body_done
    mov a,c
    sta world_probe_x       ; leading-edge screen X
    ; The 8-pixel strips at the room edges show neighbor art; the body
    ; may enter that strip while its foot is still on this room's floor.
    cpi walk_tile_left
    jc world_fit_body_done
    cpi walk_tile_right
    jnc world_fit_body_done
    call world_probe_tile
    cpi 20                  ; full masonry block, not a foreground post
    jnz world_fit_body_side
    ; The visible platform lip can extend into an empty cell. Only a
    ; supported foot at that lip, with the leading edge hidden behind
    ; foreground masonry, may overhang the block; every other anchor,
    ; visible stone and every side-face check keeps the normal wall fit.
    lda world_probe_x
    sta wclip_col
    call world_anchor_x
    call world_probe_tile
    ora a
    jnz world_fit_block_restore
    call world_anchor_x
    call world_weight_x
    call world_probe_floor
    jnc world_fit_block_restore
    lda wclip_col
    call world_fg_at_line
    ora a
    jz world_fit_block_restore
    jmp world_fit_body_done
world_fit_block_restore:
    lda wclip_col
    jmp world_fit_block
world_fit_body_side:
    ; The block's right side face is drawn 11 pixels into the cell on
    ; its right. It is stone too, so a left-facing body stops at its face.
    lda world_probe_x
    sui TILE_ORIGIN
world_fit_side_mod:
    sui TILE_WIDTH
    jnc world_fit_side_mod
    adi TILE_WIDTH
    cpi 11
    jnc world_fit_body_done
    sta wclip_col
    lda world_probe_x
    sui TILE_WIDTH
    jc world_fit_body_done  ; no left tile before the playable lane
    cpi TILE_ORIGIN
    jc world_fit_body_done
    call world_probe_tile
    cpi 20
    jnz world_fit_body_done
    lda wclip_col
    adi TILE_WIDTH
    mov c,a                 ; offset relative to the block cell
    jmp world_fit_have_block
world_fit_block:
    sui TILE_ORIGIN
world_fit_block_mod:
    sui TILE_WIDTH
    jnc world_fit_block_mod
    adi TILE_WIDTH
    mov c,a                 ; offset within the blocked tile
world_fit_have_block:
    call world_dir_left
    jz world_fit_body_left
    mov a,c
    cma                     ; retreat offset+1, onto last open pixel
    jmp world_fit_body_move
world_fit_body_left:
    mov a,c
    cma
    adi TILE_WIDTH + 11 + 1 ; stop past the wall's right side face
world_fit_body_move:
    mov c,a
    call world_anchor_x
    add c
    cpi walk_tile_left
    jc world_fit_body_done
    cpi walk_tile_right
    jnc world_fit_body_done
    sui walk_anchor
    sta placement_dx
    ; A deliberate step across a tested lip can reach masonry beyond
    ; the gap. Fit the body, but let world_step_clip resolve the fall.
    lda world_state
    cpi 1
    jnz world_fit_hit
    lda world_foot_tested
    ora a
    jz world_fit_hit
    lda world_careful_dx
    ora a
    jnz world_fit_body_done
world_fit_hit:
    mvi a,1
    sta world_wall_hit
world_fit_body_done:
    pop h
    ret

; Pose animation offsets: HL points to a table of scaled signed forward
; offsets, A selects the frame. Target the pose's absolute offset from the
; action base, clamped to passage and footing so poses cannot enter a wall
; or step off the floor.
world_script_reach:
    mov e,a
    mvi d,0
    dad d
    mov a,m
    call world_fwd_to_screen
    mov d,a
    lda world_pose_base
    add d
    mov e,a
    lda placement_dx
    cma
    inr a
    add e
    jmp world_pose_shift_ground

world_fwd_to_screen:
    mov b,a
    lda walk_direction
    cpi 1
    mov a,b
    rnz
    cma
    inr a
    ret

world_pose_shift_fwd_ground:
    call world_fwd_to_screen
    jmp world_pose_shift_ground

world_pose_shift_fwd_air:
    call world_fwd_to_screen
    jmp world_pose_shift_air

world_pose_shift_ground:
    mov d,a
world_pose_shift_ground_loop:
    mov a,d
    ora a
    rz
    lda placement_dx
    adi walk_anchor
    add d
    call world_probe_step_floor
    jc world_pose_shift_commit
    mov a,d
    ora a
    jm world_pose_shift_ground_up
    dcr a
    mov d,a
    jmp world_pose_shift_ground_loop
world_pose_shift_ground_up:
    inr a
    mov d,a
    jmp world_pose_shift_ground_loop

world_pose_shift_air:
    mov d,a
world_pose_shift_air_loop:
    mov a,d
    ora a
    rz
    lda placement_dx
    adi walk_anchor
    add d
    call world_probe_passage
    jc world_pose_shift_commit
    mov a,d
    ora a
    jm world_pose_shift_air_up
    dcr a
    mov d,a
    jmp world_pose_shift_air_loop
world_pose_shift_air_up:
    inr a
    mov d,a
    jmp world_pose_shift_air_loop

world_pose_shift_commit:
    lda placement_dx
    add d
    sta placement_dx
    ret

; Ground and air contact reactions. A soft ground hit plays the original
; bump frames and recoils one bump step; a hard hit uses the long bump script.
world_start_bump:
    mvi a,world_bump
    sta world_kid_combat
    xra a
    sta world_kid_frame
    mvi a,-world_bump_back & 255
    jmp world_pose_shift_fwd_ground

world_start_hardbump:
    mvi a,world_hardbump
    lxi h,world_hardbump_offsets
    jmp world_begin_reach

world_wall_ground:
    lhld cursor
    lxi d,world_pose_flags
    dad d
    mov a,m
    ani world_pose_hard
    jnz world_wall_hard
    call world_start_bump
    jmp world_wall_finish
world_wall_hard:
    call world_start_hardbump
world_wall_finish:
    lda walk_direction
    sta world_wall_lock
    jmp world_idle_floor_ok

world_jump_hit:
    lda placement_dx
    adi walk_anchor
    call world_probe_floor
    jc world_wall_ground
    lda placement_dx
    adi walk_anchor
    call world_probe_tile
    ora a
    jz world_jump_air_fall
    lda world_probe_x
    mov b,a
    call world_dir_left
    mov a,b
    jnz world_jump_back_right
    adi world_weight_left_dx
    jmp world_jump_back_probe
world_jump_back_right:
    sui world_weight_right_dx
world_jump_back_probe:
    call world_probe_floor
    jc world_wall_ground
world_jump_air_fall:
    mvi a,-world_bump_back & 255
    call world_pose_shift_fwd_air
    xra a
    sta world_fall_drift
    call world_begin_fall
    lhld cursor
    jmp world_finish_hl

world_fall_bounce:
    xra a
    sta world_fall_drift
    mvi a,-world_bump_back & 255
    jmp world_pose_shift_fwd_air

world_ahead_barrier:
    lda placement_dx
    adi walk_anchor
    mov b,a
    call world_dir_left
    mov a,b
    jz world_ahead_left
    adi 1
    jmp world_ahead_probe
world_ahead_left:
    sui 1
world_ahead_probe:
    cpi walk_tile_left
    jc world_ahead_seam
    cpi walk_tile_right
    jnc world_ahead_seam
    call world_probe_passage
    ret
world_ahead_seam:
    call world_dir_left
    lxi d,world_rec_left
    jz world_ahead_seam_link
    lxi d,world_rec_right
world_ahead_seam_link:
    jmp world_link

; ---------------------------------------------------------------------------
; Position and room links

; D = signed dx. Carry set when the actor moved.
world_step_dx:
    push d
    call world_anchor_lane
    jc world_step_boundary
    push psw
    call world_probe_passage
    pop b
    jc world_step_commit
    cpi 4
    jnz world_step_clip
    ; A gate can close while someone is underneath. Let them leave the
    ; gate tile; the closed boundary still prevents entering across it.
    push b
    call world_anchor_x
    call world_probe_tile
    pop b
    cpi 4
    jnz world_step_fail
world_step_commit:
    mov a,b
    sui walk_anchor
    sta placement_dx
    xra a
    sta world_foot_tested
    call world_motion_support
    pop d
    stc
    ret
world_step_fail:
    pop d
    xra a
    ret

; A full-cell barrier can block the end of a ground stride even when the
; foot has already cleared the floor lip. Enter that gap, but do not
; move a supported or airborne actor closer to the wall on a failed step.
world_step_clip:
    lda world_state
    cpi 3
    jz world_step_fail
    mov a,b
    sui TILE_ORIGIN
world_step_clip_column:
    sui TILE_WIDTH
    jnc world_step_clip_column
    adi TILE_WIDTH          ; offset within the blocked tile
    mov c,a
    mov a,d
    ora a
    jm world_step_clip_left
    inr c
    sub c
    jc world_step_fail
    jz world_step_fail
    mov a,b
    sub c
    jmp world_step_clip_probe
world_step_clip_left:
    mvi a,TILE_WIDTH
    sub c
    mov c,a
    add d
    jp world_step_fail
    mov a,b
    add c
world_step_clip_probe:
    push psw
    call world_probe_passage
    pop b
    jnc world_step_fail
    mov a,b
    push b
    call world_probe_floor
    pop b
    jnc world_step_commit
    jmp world_step_fail

; A = wrapped seam X, D = signed delta. Check destination terrain before
; committing the room pointer, so a shut gate or wall blocks across a seam.
world_cross_dispatch:
    mov c,a
    mov a,d
    ora a
    mov a,c
    lxi d,world_rec_left
    jm world_cross_left
    lxi d,world_rec_right
    adi lane_overshoot_right
    jmp world_cross_probe
world_cross_left:
    adi lane_overshoot_left
world_cross_probe:
    push psw
    call world_link
    pop b
    rnc
    xchg
    lhld walk_room
    push h
    xchg
    shld walk_room
    mov a,b
    push psw
    call world_probe_passage
    pop b
    pop h
    jnc world_cross_cancel
    mov a,b
    sui walk_anchor
    sta placement_dx
    call show_walk_room
    call world_motion_support
    stc
    ret
world_cross_cancel:
    shld walk_room
    ret

world_motion_support:
    lda world_state
    cpi 3
    rz
    call world_probe_here_floor
    jc world_support_hazard
    ; A careful step already fitted its recovery pose at the old
    ; anchor. Its CHX is now committed: do not apply that reach twice.
    lda world_state
    cpi 1
    jz world_step_off_floor
    ; A stride near a wall can overshoot the painted floor edge in the
    ; narrow perspective gap. Apply the body barrier first; only a real
    ; drop with no wall stop starts a fall.
    lhld cursor
    call world_fit_body_pose
    call world_probe_here_floor
    jnc world_step_off_floor
world_support_hazard:
    jmp world_hazard_current
world_step_off_floor:
    call world_begin_fall
    call world_dir_left
    mvi a,2
    jnz world_save_fall_drift
    mvi a,-2 & 255
world_save_fall_drift:
    sta world_fall_drift
    ret

; Probe both kinds of collision independently: a closed gate is a barrier
; but still has a floor; an empty tile permits motion but not standing.
world_probe_step_floor:
    push psw
    call world_probe_passage
    pop b
    rnc
    mov a,b
    call world_probe_floor
    ret

; A loose board that has left the surface overrides the static top:
; its hole must drop the Prince rather than the painted floor carrying him.
world_probe_floor:
    sta world_probe_x
    call world_weight_x
    sta world_foot_x
    call world_flat_loose_broken
    jnc world_floor_check
    ora a
    ret
world_floor_check:
    push d
    lhld walk_room
    lxi d,world_rec_number
    dad d
    mov a,m
    pop d
; A = one-based room number, world_foot_x is the contact X.
world_floor_room:
    push h
    push d
    push b
    dcr a
    mov c,a
    add a
    add c
    mov c,a
    lda world_row
    add c
    mov c,a
    mvi b,0
    mvi a,world_tables_edd
    out 10h
    lxi h,world_floor_span_index
    dad b
    mov e,m
    inx h
    mov a,m
    sub e
    mov d,a
    mov l,e
    mvi h,0
    dad h
    lxi b,world_floor_spans
    dad b
world_floor_next:
    mov a,d
    ora a
    jz world_floor_no_support
    dcr d
    lda world_foot_x
    cmp m
    jc world_floor_skip
    inx h
    cmp m
    jc world_floor_supported
    jz world_floor_supported
    inx h
    jmp world_floor_next
world_floor_skip:
    inx h
    inx h
    jmp world_floor_next
world_floor_supported:
    stc
    jmp world_floor_return
world_floor_no_support:
    ora a
world_floor_return:
    mvi a,0                 ; preserve carry across the bank restore
    out 10h
    pop b
    pop d
    pop h
    ret

; A = physical foot X. Return the art tile's kind, ignoring the lip
; shift; zero outside the playable lane so a neighbour cannot wrap.
world_flat_foot_kind:
    cpi walk_tile_left
    jc world_flat_none
    cpi walk_tile_right
    jnc world_flat_none
    jmp world_probe_tile
world_flat_none:
    xra a
    ret

; A = X. Raw terrain kind in A and block index in B, without the loose
; conversion. Out-of-lane X reads as a block.
world_probe_raw_kind:
    push d
    call world_cell_index
    jc world_raw_wall
    mov b,a
    call world_room_ptr
    call world_index
    call read_terrain_id
    pop d
    ret
world_raw_wall:
    mvi a,20
    pop d
    ret

; A = physical foot X. Carry iff that art tile is a loose board that has
; already left the surface. A rattling or cracking board is still a floor.
world_flat_loose_broken:
    cpi walk_tile_left
    jc world_flat_loose_no
    cpi walk_tile_right
    jnc world_flat_loose_no
    call world_probe_raw_kind
    cpi 11
    jnz world_flat_loose_no
    mov a,b
    call world_loose_broken
    jc world_flat_loose_yes
world_flat_loose_no:
    ora a
    ret
world_flat_loose_yes:
    stc
    ret

world_kind_support:
    ora a
    rz
    cpi 9
    jz world_no_support
    cpi 12
    jz world_no_support
    cpi 20                  ; solid block: a body cell, not a floor slab
    jz world_no_support
    cpi 26
    ret
world_no_support:
    ora a
    ret

; Idle + Down at the front edge: step off and fall to the lower story.
; CTRL.S's :down steps five Apple pixels when the cliff is within
; StepOffFwd; without a cliff the same press crouches. A fresh press is
; consumed once, like clrD, so holding Down does not walk off the floor.
world_climb_down:
    lda world_state
    ora a
    rnz
    lda world_kid_combat
    ora a
    rnz
    lda world_edge
    ani 8
    rz
    call world_probe_here_floor
    jnc world_climb_down_ret
    call world_dir_left
    mvi d,world_step_edge
    jnz world_climb_down_probe
    mvi d,-world_step_edge & 255
world_climb_down_probe:
    call world_anchor_x
    add d
    call world_probe_floor
    jc world_climb_down_back
    call world_dir_left
    mvi d,world_step_off
    jnz world_climb_down_step
    mvi d,-world_step_off & 255
world_climb_down_step:
    jmp world_step_dx
; Back to an exposed drop: scan up to 10 px behind the feet for the cliff.
world_climb_down_back:
    lda world_row
    cpi 2
    jz world_climb_down_ret
    call world_dir_left
    mvi d,1
    jz world_climb_down_dir
    mvi d,-1 & 255
world_climb_down_dir:
    ; Probe the foot at the standing anchor, not the front-step probe: the
    ; back scan must start from the real foot contact or an edge found on
    ; its first step hangs from the stale front-probe position.
    call world_anchor_x
    call world_weight_x
    sta world_ledge_probe_x
    call world_anchor_x
    sta world_ledge_origin
    mvi a,11
    sta world_ledge_hang_sample
world_climb_down_scan:
    lda world_ledge_origin
    add d
    sta world_ledge_origin
    call world_probe_floor
    jnc world_climb_down_edge
    lda world_foot_x
    sta world_ledge_probe_x
    lda world_ledge_hang_sample
    dcr a
    sta world_ledge_hang_sample
    jnz world_climb_down_scan
    jmp world_climb_down_ret
world_climb_down_edge:
    call world_dir_left
    jz world_climb_down_origin_left
    lda world_ledge_probe_x
    sui TILE_WIDTH
    jc world_climb_down_ret
    jmp world_climb_down_origin_check
world_climb_down_origin_left:
    lda world_ledge_probe_x
    adi 1
    jc world_climb_down_ret
world_climb_down_origin_check:
    cpi walk_tile_left
    jc world_climb_down_ret
    cpi walk_tile_right
    jnc world_climb_down_ret
    sta world_ledge_origin
    lda world_row
    inr a
    sta world_row
    call world_find_ledge_origin_ready
    jc world_climb_down_start
    call world_row_dec
    jmp world_climb_down_ret
world_climb_down_start:
    call world_settle_band
    ; Both halves of the pose bank are drawn relative to the lower band.
    ; Keep the feet on the upper story until SEQTABLE's down after 141.
    call world_row_dec
    lda world_ledge_hang_x
    sui walk_anchor
    sta placement_dx
    call world_dir_left
    lxi h,world_climb_left + 13*pose_size
    lxi d,world_climb_left + 2*pose_size
    jz world_climb_down_anim
    lxi h,world_climb_right + 13*pose_size
    lxi d,world_climb_right + 2*pose_size
world_climb_down_anim:
    shld cursor
    xchg
    shld world_end
    mvi a,10
    sta world_state
    stc
    ret
world_climb_down_ret:
    xra a
    ret

; The anchor leads the foot in both facings: foot = anchor - 8 when
; facing right and anchor + 6 when facing left. Walls therefore stop the
; step at the real tile boundary; a wall's face must not squat on the
; next tile's floor lip, or running into it would step past support.
world_probe_passage:
    call world_probe_tile
    cpi 4
    jz world_passage_gate
    cpi 7
    jz world_no_support
    cpi 12
    jz world_no_support
    cpi 13
    jz world_no_support
    cpi 18
    jz world_no_support
    cpi 20
    jz world_no_support
    stc
    ret
world_passage_gate:
    mov a,b
    call world_gate_passable
    mvi a,4
    ret

; The pose anchor is not the feet. Frame 15 stands to the right of
; the anchor facing left, and to its left facing right.
world_weight_right_dx = 8
world_weight_left_dx = 6
world_facing_span = world_weight_right_dx + world_weight_left_dx
world_weight_x:
    mov c,a
    call world_dir_left
    mov a,c
    jz world_weight_left
    sui world_weight_right_dx
    rnc
    xra a
    ret
world_weight_left:
    adi world_weight_left_dx
    ret

; A floor rests on the perspective lip, not on the front wall grid.
world_probe_foot_tile:
    sui world_floor_contact_x
    jc world_foot_left
    cpi walk_tile_left
    jnc world_probe_tile
world_foot_left:
    push d
    lxi d,world_rec_left
    call world_link
    jnc world_foot_border
    xchg
    lhld walk_room
    push h
    xchg
    shld walk_room
    mvi a,walk_tile_right - 1
    call world_probe_tile
    pop h
    shld walk_room
    pop d
    ret
world_foot_border:
    pop d
    mvi a,walk_tile_left
    jmp world_probe_tile

; Read the canonical tile at X, returning kind in A and index in B.
world_probe_tile:
    push d
    call world_cell_index
    jc world_tile_wall
    mov b,a
    call world_room_ptr
    call world_index
    call read_terrain_id
    cpi 11
    jnz world_tile_done
    mov a,b
    call world_loose_broken
    mvi a,11
    jnc world_tile_done
    xra a
world_tile_done:
    pop d
    ret
world_tile_wall:
    mvi a,20
    pop d
    ret

world_cell_index:
    cpi walk_tile_left
    rc
    cpi walk_tile_right
    cmc
    rc
    sui TILE_ORIGIN
    mvi b,0
world_cell_divide:
    sui TILE_WIDTH
    jc world_cell_done
    inr b
    jmp world_cell_divide
world_cell_done:
    lda world_row
    add a
    mov c,a
    add a
    add a
    add c
    add b
    ora a
    ret

world_hazard_current:
    call world_kid_tile
    rc
    jmp world_hazard_fall

; Local tile at the support the floor probe actually selected, shared by
; hazards and plates. Priority matches world_probe_floor: the flat art
; tile first, then a broken loose there removes the event tile, otherwise
; the shifted lip. This keeps an event on the floor that carries the
; Prince instead of a neighbour, and lets a loose board under the shifted
; lip crack while a flat empty cell does not swallow the contact.
world_kid_tile:
    call world_anchor_x
    call world_weight_x
    sta world_foot_x
    lda world_foot_x
    call world_flat_foot_kind
    call world_kind_support
    jc world_kid_flat
    lda world_foot_x
    call world_flat_loose_broken
    jc world_kid_none
    lda world_foot_x
    call world_foot_support
    jnc world_kid_none
    mov a,b
    ora a
    ret
world_kid_flat:
    mov a,b
    ora a
    ret
world_kid_none:
    stc
    ret

; Read a directional link from the current room without committing it.
world_link:
    lhld walk_room
    dad d
    mov e,m
    inx h
    mov a,m
    ora e
    rz
    mov h,m
    mov l,e
    stc
    ret

; A hand can be up to one tile from its facing edge when the approach
; block is clear. CTRL.S checks the adjacent block, not a 14-px window.
world_ledge_reach = TILE_WIDTH + world_floor_contact_x
; Probe one story above without moving the viewport. A shelf needs solid
; footing and an open approach, not just a linked room above.
world_find_ledge:
    call world_anchor_x
    ; Top hand of hanging frame 91, relative to the pose anchor.
    mov b,a
    call world_dir_left
    mov a,b
    jz world_ledge_hand_left
    sui 4
    jmp world_ledge_hand_ready
world_ledge_hand_left:
    adi 2
world_ledge_hand_ready:
    sta world_ledge_origin
world_find_ledge_origin_ready:
    lhld walk_room
    push h
    lda world_row
    push psw
    call world_story_above
    jnc world_ledge_restore
    jmp world_ledge_above

; Caller saves the current room and row. Carry clear at the map roof.
world_story_above:
    ora a
    jnz world_ledge_here
    lxi d,world_rec_up
    call world_link
    rnc
    shld walk_room
    mvi a,3
world_ledge_here:
    dcr a
    sta world_row
    stc
    ret
world_ledge_above:
    lhld walk_room
    shld world_ledge_start_room
    xra a
    sta world_ledge_attempt
world_ledge_primary:
    lda world_ledge_origin
    call world_ledge_clear
    jnc world_ledge_try_back
    call world_ledge_set_expect
    call world_ledge_scan_origin
    jc world_ledge_found
world_ledge_try_back:
    ; CTRL.S DoJumpup retries with the clear block one space behind and
    ; the ledge directly overhead. A wall or a shelf can cover the hand.
    mvi a,1
    sta world_ledge_attempt
    call world_dir_left
    jz world_ledge_back_left
    lda world_ledge_origin
    sui TILE_WIDTH
    jc world_ledge_restore
    jmp world_ledge_back_ready
world_ledge_back_left:
    lda world_ledge_origin
    adi TILE_WIDTH
    jc world_ledge_restore
world_ledge_back_ready:
    cpi walk_tile_left
    jc world_ledge_restore
    cpi walk_tile_right
    jnc world_ledge_restore
    sta world_ledge_origin
    call world_ledge_clear
    jnc world_ledge_restore
    call world_ledge_set_expect
    call world_ledge_scan_origin
    jc world_ledge_found
    jmp world_ledge_restore

; Carry set when a supporting edge was found; world_ledge_x has the sample.
world_ledge_scan_origin:
    xra a
    sta world_ledge_crossed
    call world_dir_left
    mvi d,-1 & 255
    jz world_ledge_scan
    mvi d,1
world_ledge_scan:
    push d
    call world_ledge_test_side
    pop d
    jc world_ledge_scan_found
    mov a,d
    ora a
    jm world_ledge_scan_left
    inr d
    mov a,d
    cpi world_ledge_reach + 1
    jnz world_ledge_scan
    ora a
    ret
world_ledge_scan_left:
    dcr d
    mov a,d
    cpi (-world_ledge_reach - 1) & 255
    jnz world_ledge_scan
    ora a
    ret
world_ledge_scan_found:
    stc
    ret

; Classify the clear block once per attempt. A real space must meet the
; ledge in the next column; a support tile is grabbed at its own lip, so
; the ledge is in the same column. This keeps a shifted overhang from
; being grabbed as if it were a ledge behind the Prince.
world_ledge_set_expect:
    lda world_ledge_origin
    call world_probe_tile
    call world_kind_support
    mvi a,0
    jnc world_ledge_expect_store
    mvi a,1
world_ledge_expect_store:
    sta world_ledge_origin_support
    lda world_ledge_origin
    call world_cell_index
    mov a,b
    sta world_ledge_expect_col
    lda world_ledge_origin_support
    ora a
    jnz world_ledge_expect_done
    call world_dir_left
    jz world_ledge_expect_left
    lda world_ledge_expect_col
    inr a
    sta world_ledge_expect_col
    ret
world_ledge_expect_left:
    lda world_ledge_expect_col
    dcr a
    sta world_ledge_expect_col
world_ledge_expect_done:
    ret

; CTRLSUBS.S CHECKLEDGE: is the block above the hand clear?
; Block, gate, panel with floor, mirror and slicer are walls. A panel
; without floor is clear only facing left. A walkable tile is clear only
; at its perspective lip, which is where the exit-plate edge is grabbed.
world_ledge_clear:
    lda world_ledge_origin
    call world_probe_tile
    cpi 20
    jz world_ledge_clear_no
    cpi 7
    jz world_ledge_clear_no
    cpi 4
    jz world_ledge_clear_no
    cpi 13
    jz world_ledge_clear_no
    cpi 18
    jz world_ledge_clear_no
    cpi 12
    jz world_ledge_clear_panel
    call world_kind_support
    jnc world_ledge_clear_yes
    lda world_ledge_origin
    call world_foot_support
    jc world_ledge_clear_no
world_ledge_clear_yes:
    stc
    ret
world_ledge_clear_panel:
    call world_dir_left
    jz world_ledge_clear_yes
world_ledge_clear_no:
    ora a
    ret

world_ledge_found:
    ; The hang picture uses the visible edge of the current room. At a
    ; doorway grab the sample crossed into the neighbour, so use the
    ; wrapped edge for the hang; world_ledge_x stays in the destination
    ; room for the climb and the plate press.
    lda world_ledge_crossed
    ora a
    jz world_ledge_hang_same_room
    ; The seam sample already marks the raster contact, unlike a tile
    ; lip. Cancel frame 91's outward pixel before snapping the anchor.
    call world_dir_left
    jz world_ledge_hang_clamp_left
    lda world_ledge_hang_sample
    cpi 252
    jc world_ledge_hang_right_inset
    mvi a,251
world_ledge_hang_right_inset:
    dcr a
    jmp world_ledge_hang_sample_ready
world_ledge_hang_clamp_left:
    lda world_ledge_hang_sample
    cpi 2
    jnc world_ledge_hang_left_inset
    mvi a,2
world_ledge_hang_left_inset:
    inr a
    jmp world_ledge_hang_sample_ready
world_ledge_hang_same_room:
    lda world_ledge_x
world_ledge_hang_sample_ready:
    mov b,a
    mvi c,4
    call world_dir_left
    jnz world_ledge_snap
    mvi c,-2 & 255
world_ledge_snap:
    mov a,b
    add c
    sta world_ledge_hang_x
    lda world_ledge_x
    add c
    mov b,a
    call world_dir_left
    mov a,b
    jz world_ledge_land_left
    ; Project the cumulative chx 5 (141) + 1 (after 119) once.
    adi (6*TILE_WIDTH+7)/14
    jmp world_ledge_land
world_ledge_land_left:
    sui (6*TILE_WIDTH+7)/14
world_ledge_land:
    sta world_ledge_x
    call world_ledge_fit_support
    jnc world_ledge_land_failed
    ; A grabbed edge presses its plate immediately, before the pull-up.
    ; walk_room/world_row still hold the target story, so the press is
    ; linked to that level; the saved originals stay untouched on the stack.
    ; A successful seam cross leaves walk_room on the linked room, so the
    ; probe and the climb both use the room the ledge belongs to.
    xra a
    sta world_ledge_attempt
    lda world_ledge_x
    call world_weight_x
    cpi walk_tile_left + world_floor_contact_x
    jc world_ledge_no_press
    call world_probe_foot_tile
    mov a,b
    sta world_ledge_attempt
    push psw
    call world_loose_slot
    jnc world_ledge_no_loose
    mov a,m
    ani 0f0h
    jnz world_ledge_no_loose
    mvi m,10h
world_ledge_no_loose:
    pop psw
    call world_press_tile
world_ledge_no_press:
    lhld walk_room
    shld world_ledge_room
    pop psw
    sta world_row
    pop h
    shld walk_room
    stc
    ret
world_ledge_land_failed:
    ; The first edge may leave the landing anchor without support (for
    ; example just past a shelf). Try the one-space-back pair once.
    lda world_ledge_attempt
    ora a
    jnz world_ledge_restore
    lhld world_ledge_start_room
    shld walk_room
    jmp world_ledge_try_back
world_ledge_restore:
    pop psw
    sta world_row
    pop h
    shld walk_room
    ora a
    ret
world_ledge_test_side:
    lda world_ledge_origin
    call lane_step
    jnc world_ledge_test_floor
    mov c,a
    mov a,c
    sta world_ledge_hang_sample
    mvi a,1
    sta world_ledge_crossed
    mov a,d
    ora a
    mov a,c
    lxi d,world_rec_left
    jm world_ledge_cross_left
    lxi d,world_rec_right
    adi lane_overshoot_right
    jmp world_ledge_link
world_ledge_cross_left:
    adi lane_overshoot_left
world_ledge_link:
    push psw
    call world_link
    pop b
    rnc
    xchg
    lhld walk_room
    push h
    xchg
    shld walk_room
    mov a,b
    call world_ledge_test_floor
    pop h
    rc
    shld walk_room
    ret

; A = candidate edge X. The grab hand follows the perspective lip, the
; same shifted top surface used by the exit plate; a panel with floor is
; grabbable only facing right (CTRLSUBS.S CHECKLEDGE).
; The seam sample can fall on a post face while the destination's
; visible top ends just inside it. Walk the landing anchor inward along
; the facing direction, at most one tile, until the foot is supported.
world_ledge_fit_support:
    lda world_ledge_x
    call world_probe_step_floor
    rc
    mvi d,TILE_WIDTH
world_ledge_fit_next:
    lda world_ledge_x
    mov c,a
    call world_dir_left
    jz world_ledge_fit_left
    inr c
    jmp world_ledge_fit_move
world_ledge_fit_left:
    dcr c
world_ledge_fit_move:
    mov a,c
    cpi walk_tile_left
    jc world_ledge_fit_fail
    cpi walk_tile_right
    jnc world_ledge_fit_fail
    sta world_ledge_x
    call world_probe_step_floor
    rc
    dcr d
    jnz world_ledge_fit_next
world_ledge_fit_fail:
    ora a
    ret

world_ledge_test_floor:
    sta world_ledge_probe_x
    call world_foot_support
    jnc world_ledge_floor_no
    cpi 11
    jnz world_ledge_floor_not_loose
    ; CTRLSUBS.S CHECKLEDGE: the block above the Prince must be clear. An
    ; intact loose board is grabbable from the next lane, never from a
    ; body standing under the plank.
    lda world_ledge_origin_support
    ora a
    jnz world_ledge_floor_no
world_ledge_floor_not_loose:
    cpi 7
    jnz world_ledge_floor_check
    call world_dir_left
    jz world_ledge_floor_no
world_ledge_floor_check:
    ; The sample must sit in the column the clear block expects: the next
    ; column for real space, the same column for a support lip. A room
    ; crossing re-bases the column, so accept those samples as before.
    lda world_ledge_crossed
    ora a
    jnz world_ledge_floor_ok
    lda world_ledge_probe_x
    sui world_floor_contact_x
    jc world_ledge_floor_no
    call world_cell_index
    jc world_ledge_floor_no
    lda world_ledge_expect_col
    cmp b
    jnz world_ledge_floor_no
world_ledge_floor_ok:
    lda world_ledge_probe_x
    sta world_ledge_x
    stc
    ret
world_ledge_floor_no:
    ora a
    ret

; ---------------------------------------------------------------------------
; Stairs / vertical room links. Only when the door at record+13 matches,
; the exit is open and the room's active row is world_exit_row.

world_try_stairs:
    lda world_exit_open
    ora a
    rz
    lda world_row
    cpi world_exit_row
    jnz world_no_support
    lhld walk_room
    lxi d,world_rec_exit
    dad d
    mov a,m
    ora a
    rz
    ; A two-tile doorway is EXIT followed by EXIT2. CTRL.S :up checks
    ; getunderft/getbehind/getinfront, so sample the anchor block and its
    ; neighbours instead of a narrow distance around one anchor.
    call world_anchor_x
    call world_cell_index
    jc world_no_support
    sta world_stairs_index
    mov a,b
    sta world_stairs_col
    lda world_stairs_index
    call world_exit_at
    jc world_stairs_found
    lda world_stairs_col
    ora a
    jz world_stairs_try_right
    lda world_stairs_index
    dcr a
    call world_exit_at
    jc world_stairs_found
world_stairs_try_right:
    lda world_stairs_col
    cpi 9
    jz world_no_support
    lda world_stairs_index
    inr a
    call world_exit_at
    jnc world_no_support
world_stairs_found:
    lhld walk_room
    lxi d,world_rec_exit
    dad d
    mov a,m
    sui walk_anchor
    sta placement_dx
    mvi a,8
    sta world_state
    lxi h,exit_stairs
    shld cursor
    lxi h,scene_end
    shld world_end
    stc
    ret

; A = block index in the active row. Carry when that block is a doorway
; piece (EXIT 16 or EXIT2 17).
world_exit_at:
    push d
    call world_room_ptr
    call world_index
    call read_terrain_id
    cpi 16
    jz world_exit_yes
    cpi 17
    jz world_exit_yes
    pop d
    ora a
    ret
world_exit_yes:
    pop d
    stc
    ret

world_advance_climbdown:
    lda world_ledge_attempt
    call world_loose_broken
    jc world_climbdown_lost
    ; Reuse the two mirrored pose banks, not the pull-up timeline.
    ; cursor - (world_end - pose_size) measures distance from frame 136.
    ; The whole sequence spans only 60 bytes, so low-byte subtraction
    ; remains exact across a page boundary.
    lhld world_end
    mov e,l
    lhld cursor
    mov a,l
    sub e
    adi pose_size
    jz world_climbdown_done
    lxi d,-3*pose_size      ; 148 -> 145
    cpi 12*pose_size
    jz world_climbdown_step
    lxi d,-2*pose_size      ; 140 -> 138 -> 136
    cpi 5*pose_size
    jc world_climbdown_step
    jnz world_climbdown_single
    lxi h,world_row         ; 141 -> 140: chx/chy are in the pose records
    inr m
    lhld cursor
world_climbdown_single:
    lxi d,-pose_size
world_climbdown_step:
    dad d
    jmp world_finish_hl
world_climbdown_done:
    call world_begin_ledge
    jmp world_finish_cursor
world_climbdown_lost:
    ; Before down, start falling from the shelf, not the draw band's row.
    ; After down use the same release/landing test as a broken handhold.
    call world_settle_band
    jmp world_ledge_drop

world_advance_stairs:
    call world_cursor_at_end
    jz finish_walk_exit
    jmp world_next_pose

; ---------------------------------------------------------------------------
; Clip the full 256-row foreground mask into the composed strip.

; Remove foreground pixels from the just-composed strip. dirty_now rows are
; strip rows; the mask is indexed by world_band_base + strip row.
world_clip_coverage:
    lxi h,dirty_now
    lxi d,world_mask
    mvi b,0
world_clip_column:
    mov c,m
    inx h
    mov a,m
    inx h
    sub c
    jc world_clip_next
    jz world_clip_next
    sta wclip_rows
    push h
    push d
    ; mask pointer = column base + world_band_base + start row
    mov a,e
    add c
    mov e,a
    mov a,d
    aci 0
    mov d,a
    lda world_band_base
    add e
    mov e,a
    mov a,d
    aci 0
    mov d,a
    ; scratch page for this byte column
    mov a,b
    adi scratch / 256
    mov h,a
    mov l,c
world_clip_row:
    ldax d
    ora a
    jz world_clip_clear
    cma
    ana m
    mov m,a
    mov a,l
    adi 80h
    mov l,a
    ldax d
    cma
    ana m
    mov m,a
    mov a,l
    sui 80h
    mov l,a
world_clip_clear:
    inx d
    inr l
    lda wclip_rows
    dcr a
    sta wclip_rows
    jnz world_clip_row
    pop d
    pop h
world_clip_next:
    inr d                   ; 256-byte stride
    inr b
    mov a,b
    cpi column_count
    jc world_clip_column
    ret
