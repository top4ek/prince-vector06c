; 2+2 renderer benchmark. Compose actors in RAM; commit behind the beam.
.org 100h
    jmp game_start
    .db (program_end - 100h + 1023) / 1024 ; resident loader's sector count
.if WALK_PROBE
first_column = 0
column_count = 32
walk_min_x = 18
walk_max_x = 238         ; exclusive, leave room for the actor art
; Careful steps snap to their entry lane. Running and jumping use the real
; 10x24 tile seam and transfer one room width.
walk_entry_left = TILE_ORIGIN + 10 * TILE_WIDTH - 17
walk_entry_right = TILE_ORIGIN + 16
walk_tile_left = TILE_ORIGIN
walk_tile_right = TILE_ORIGIN + 10 * TILE_WIDTH
lane_overshoot_left = (10 * TILE_WIDTH) & 255
lane_overshoot_right = (-(10 * TILE_WIDTH)) & 255
; The probe grid is wider than the combat strip; the high jump's raised
; arms need rows above the 64-row combat band (frame 79 reaches y=96).
strip_rows = 128
.endif
.if WORLD
; World rooms are three stacked levels in one 256-row screen. Actors stay in
; the resident 128-row strip; each row only moves the VRAM commit window.
; world_band_base is the VRAM low byte of strip row zero.
world_band_table:
    .db world_band_base_row0,world_band_base_row0-world_row_stride,world_band_base_row0-2*world_row_stride
; One 256-byte page per byte column, 256 VRAM rows per column: 8192 bytes.
; The room RLE stream is staged here first, then the coverage mask replaces it.
world_mask_size = 8192
world_mask = dirty_now - world_mask_size
; Runtime room record layout (19 bytes).
world_rec_tiles = 0
world_rec_left = 2
world_rec_right = 4
world_rec_sectors = 6
world_rec_cylinder = 7
world_rec_overlay = 8
world_rec_rle = 9
world_rec_coverage = 11
world_rec_exit = 13
world_rec_up = 14
world_rec_down = 16
world_rec_number = 18
; WORLD cursor poses store [x, draw, dx, flags]; actions store
; [x, draw]. The shared actor baseline is added only when rendering.
world_pose_dx = 3
world_pose_flags = 4
; Cursor flags: leading edge plus 16 in bits 7..3; action bits in 2..0.
world_actor_baseline = 161
.endif
.if !WALK_PROBE
first_column = 11
column_count = 16
strip_rows = 64
.endif
last_dirty_row = 167
gate_top = 98
gate_bottom = 159
gate_height = gate_bottom - gate_top + 1
gate_column = GATE_COLUMN
active_gate = SCENE_GATE && GUARD_DRILL && PROFILE == 0
actor_top = last_dirty_row - 63
gate_left = scratch + 128 * (gate_column - first_column) + last_dirty_row - gate_bottom
jamb = scratch + 128 * (16 - first_column) + last_dirty_row - 160
game_start:
    di
    lxi sp,8000h
    xra a
    out 10h
.if PHASE_CACHE
    call load_phase_cache
.endif
.if GUARD_DRILL && PROFILE == 0
initialize_drill:
    xra a
    sta remainder
    sta retraces
    sta combat_pending
    sta guard_idle
    sta guard_recoil_limit
    dcr a
    sta prince_recoil_limit
    xra a
.if active_gate
    sta gate_hold
    mvi a,GATE_INITIAL
    sta gate_phase
    sta gate_next
.if GATE_COUNT == 2
    xra a
    sta gate2_hold
    dcr a
    sta gate2_phase      ; force the first VRAM copy, including on restart
    mvi a,GATE2_INITIAL
    sta gate2_next
.endif
.endif
    mvi a,SCENE_DX
    sta placement_dx
    mvi a,GUARD_DX
    sta guard_placement_dx
    mvi a,3
    sta prince_health
    sta guard_health
    mvi a,1
    sta health_dirty
.endif
    mvi a,0c3h
    sta 38h
    lxi h,on_retrace
    shld 39h
    mvi a,88h
    out 0
    xra a
    out 2                  ; select palette entry 0 and force 256-pixel mode
    mvi a,255
    out 3
.if WALK_PROBE
.if WORLD
    call world_motion_reset
    call world_reset
.endif
    call stage_walk_background
    call draw_background
    call load_walk_coverage
.if WORLD
    lxi h,0c000h
    call clear_sprites
    call world_room_drawn
    jmp initialize_palette
.endif
    lxi h,0c000h
    call clear_sprites
    jmp initialize_palette
.endif
.if !WALK_PROBE
    lxi d,background
    call draw_background
    call clear_sprites
    jmp initialize_palette
.endif
draw_background:
    lxi h,8000h
.if WALK_PROBE
background_packet:
    ldax d
    inx d
    ora a
    jm background_match
    inr a
    mov b,a
    call background_copy
    jmp background_limit
background_match:
    ani 7fh
    adi 3
    mov b,a
    ldax d
    mov c,a
    inx d
    ldax d
    inx d
    push d
    mov d,a
    mov e,c
    call background_copy
    pop d
background_limit:
    mov a,h
    cpi 0c0h
    jnz background_packet
    ret
background_copy:
    ldax d
    mov m,a
    inx d
    inx h
    dcr b
    jnz background_copy
    ret
.endif
.if !WALK_PROBE
background_run:
    ldax d
    mov b,a
    inx d
    ldax d
    inx d
background_byte:
    mov m,a
    inx h
    dcr b
    jnz background_byte
    mov a,h
    cpi 0c0h
    jnz background_run
    ret
.endif
clear_sprites:
    mvi m,0
    inx h
    mov a,h
    ora l
    jnz clear_sprites
    ret
initialize_palette:
.if PROFILE == 0
    ei
    hlt
    lxi h,palette
    call set_palette
    jmp palette_ready
set_palette:
    mvi c,0
palette_loop:
    mov a,c
    out 2
    mov a,m
    out 0ch
    out 0ch
    out 0ch
    out 0ch
    out 0ch
    out 0ch
    inx h
    inr c
    mov a,c
    cpi 16
    jnz palette_loop
    xra a
    out 2
    ret
palette_ready:
.endif
    lxi h,dirty_previous
    call reset_bounds
    call clear_workspace
    lxi h,copy_spans
    mvi m,0
    lxi h,scene
.if WALK_PROBE
.if WORLD
    lhld cursor
.endif
.if !WORLD
    mvi a,walk_initial_dx
    sta placement_dx
    lxi h,walk_right_idle
.endif
.endif
.if PROFILE
    ; Reconstruct the prior dirty union so its clearing cost is represented.
    lxi h,scene + pose_size * BEFORE_PREVIOUS_POSE
    shld cursor
    call compose_pose
    call remember_bounds
    lxi h,scene + pose_size * PREVIOUS_POSE
    shld cursor
    call compose_pose
    call remember_bounds
    ; A completed step changes X after committing the previous pose.
.if PROFILE_DX_DELTA
    lda placement_dx
    adi PROFILE_DX_DELTA
    sta placement_dx
.endif
    lxi h,scene + pose_size * POSE
    mvi a,PROFILE_GATE_PHASE
    sta gate_phase
.endif
    shld cursor
    call prepare_pose
frame:
.if PROFILE == 0
    ei
    hlt
.endif
start_pose:
.if WORLD && PROFILE == 0
    ; Alternate white and normal on the six committed ticks of pose 229.
    ; Program during blanking, before the beam wait, without delaying input.
    lda world_kid_combat
    cpi world_pickup
    jnz pose_palette_ready
    lda world_kid_frame
    cpi 6
    jnc pose_palette_ready
    ani 1
    lxi h,palette
    jnz pickup_palette
    lxi h,white_palette
pickup_palette:
    call set_palette
pose_palette_ready:
.endif
    xra a
    sta retraces
.if GUARD_DRILL
    ; Carry Ctrl from the first guard windup (168) into the second (151).
    lhld cursor
    lxi d,guard_windup - pose_size
    call compare_de
    jz keep_guard_parry_input
    xra a
.endif
    sta combat_pending
.if GUARD_DRILL
keep_guard_parry_input:
.endif
.if GUARD_DRILL
    ; Update the bottom HUD before the beam reaches it, independently
    ; of the actor commit, which runs behind the beam.
    lda health_dirty
    ora a
    cnz draw_health
.endif
.if PROFILE == 0
    ; 312 lines/frame, 192 T/line. The IRQ arrives on line 0; each
    ; delay iteration takes 32 T. Leave a full line after the dirty area.
    lxi b,(40 + last_dirty_row + 2) * 192 / 32
wait_beam:
    dcx b
    mov a,b
    ora c
    jnz wait_beam
.endif
render_start:
.if PROFILE == 3
    hlt
.endif
    ; The gate's background begins higher up than the fighters.
.if SCENE_GATE
    call gate_background_update
.if GATE_COUNT == 2
    call gate2_background_update
.endif
.endif
    ; Only the background and finished strips are written during scanout.
render_sprites:
.if PROFILE == 4
    hlt
.endif
.if WORLD
    ; A band change (fall step or story settle) queued the pose still on
    ; screen; clear it here, in the same scanout window as the new commit.
    lda world_erase_pending
    ora a
    cnz world_clear_previous
    call world_erase_flasks
.endif
    lxi h,copy_spans
    call copy_pose
.if WORLD
    call world_draw_flasks
.endif
render_end:
.if PROFILE == 5
    hlt
.endif
.if WALK_PROBE
    lda walk_reveal
    ora a
    cnz reveal_walk_room
.endif
    call remember_bounds
.if SCENE_GATE
.if active_gate
    lda gate_next
.endif
.if !active_gate
    lda gate_phase
    inr a
    ani 31
.endif
    sta gate_phase
.endif
    lhld cursor
.if WALK_PROBE
    jmp advance_walk
.endif
.if GUARD_DRILL
    lxi d,hold_pose
    call compare_de
    jnz advance_pose
    lda guard_idle
    inr a
    sta guard_idle
    cpi 6
    jnz advance_pose
    xra a
    sta guard_idle
    ; Fixed drill cadence stands in for AUTO.S's timer and skill roll.
    ; Beyond strike range, advance; inside it, start the usual windup.
    call combat_distance
    cpi 2 * 29
    jnc try_guard_advance
    cpi 2 * 12
    jc hold_stance
    lxi h,guard_attack
    jmp store_next_pose
try_guard_advance:
    mvi d,guard_advance_dx
    lda guard_placement_dx
    adi guard_stance_x
    call walkable_step
    jnc hold_stance
    lxi h,guard_advance
    jmp store_next_pose
advance_pose:
.endif
    lxi d,pose_size
    dad d
    shld cursor
.if COMBAT_ENTRY
    ; Keep the ready pose until input. After the attack, return to that pose.
.if GUARD_DRILL
    lxi d,guard_parry_windup
    call compare_de
    jz hold_stance
    lxi d,guard_blocked
    call compare_de
    jz resolve_guard_strike
    lxi d,guard_parry_miss
    call compare_de
    jz resume_guard_recovery
    lxi d,prince_hurt
    call compare_de
    jz resume_guard_extension
    lxi d,guard_extension
    call compare_de
    jz guard_hits_prince
    lxi d,prince_extension
    call compare_de
    jz prince_hits_guard
    lxi d,prince_dead
    call compare_de
    jz finish_prince_recoil
    lxi d,guard_dead
    call compare_de
    jz finish_guard_recoil
    lxi d,guard_hurt
    call compare_de
    jz hold_prince_dead
    lxi d,prince_advance
    call compare_de
    jz hold_guard_dead
    lxi d,prince_retreat
    call compare_de
    jz finish_advance
    lxi d,guard_advance
    call compare_de
    jz finish_retreat
    lxi d,scene_end
    call compare_de
    jz finish_guard_advance
    lxi d,guard_attack
    call compare_de
    jz hold_stance
.endif
    lxi d,strike_pose
    call compare_de
    jz hold_stance
    lxi d,strike_end
    call compare_de
    jz hold_stance
    lxi d,scene_end
    call compare_de
    jnz pace
hold_stance:
    lxi h,hold_pose
.endif
.if !COMBAT_ENTRY
    lxi d,scene_end
    call compare_de
    jnz pace
    lxi h,scene
.endif
store_next_pose:
    shld cursor
pace:
.if active_gate
    call plan_gate
.endif
    ; Nominal 11 poses/s on 50 Hz hardware: 4 or 5 retraces per pose.
    lda remainder
    adi 6
    mvi b,4
    cpi 11
    jc pace_store
    sui 11
    inr b
pace_store:
    sta remainder
.if GUARD_DRILL
    lhld cursor
    lxi d,guard_windup
    call compare_de
    jz prepare_guard_windup
.endif
    call select_combat_action
    jc prepare_action
    push b
    call prepare_pose
    pop b
pace_wait:
    ; Always wait for a fresh IRQ: preparation can span several retraces.
    ei
    hlt
.if WALK_PROBE
    lda walk_restart
    ora a
    jnz restart_walk
.endif
.if GUARD_DRILL && PROFILE == 0
    lda combat_pending
    ani 02h
    jz no_drill_restart
    lda prince_health
    ora a
    jz restart_drill
    lda guard_health
    ora a
    jz restart_drill
no_drill_restart:
.endif
    call select_combat_action
    jc prepare_action
    lda retraces
    cmp b
    jc pace_wait
    jmp start_pose
prepare_action:
    call prepare_pose
    jmp frame

.if WALK_PROBE
restart_walk:
    xra a
    sta walk_restart
    sta walk_jump
.if WORLD
    call world_motion_reset
    call world_reset
.endif
.if !WORLD
    lxi h,walk_start_room
    shld walk_room
    mvi a,4
    sta walk_direction
    mvi a,walk_initial_dx
    sta placement_dx
.endif
    call show_walk_room
.if !WORLD
    lxi h,walk_right_idle
    shld cursor
.endif
    jmp prepare_action

finish_walk_exit:
    ; A000h is the light stone plane. The caption lives above the room
    ; artwork and the normal room redraw removes it on restart.
    lxi d,exit_banner
    call draw_banner
walk_exit_wait:
    ei
    hlt
    lda walk_restart
    ora a
    jz walk_exit_wait
    jmp restart_walk
.endif

.if WALK_PROBE
draw_banner:
    ldax d
    mov h,a
    inx d
    ldax d
    mov l,a
    inx d
    ldax d
    mov c,a
    inx d
    ldax d
    inx d
    sta exit_banner_column + 1
    mov a,l
    sta exit_banner_next + 1
exit_banner_column:
    mvi b,12
exit_banner_row:
    ldax d
    mov m,a
    inx d
    inr l
    dcr b
    jnz exit_banner_row
exit_banner_next:
    mvi l,0
    inr h
    dcr c
    jnz exit_banner_column
    ret
.endif

.if GUARD_DRILL && PROFILE == 0
restart_drill:
    di
    jmp initialize_drill
.endif

.if GUARD_DRILL
finish_advance:
    mvi a,advance_dx
    jmp move_prince
finish_retreat:
    mvi a,retreat_dx
    jmp move_prince
finish_prince_recoil:
.if PROFILE == 0
    lda prince_recoil_limit
    sui prince_stance_x
    sta placement_dx
    mvi a,255
    sta prince_recoil_limit
    jmp hold_stance
.endif
.if PROFILE
    mvi a,prince_recoil_dx
.endif
move_prince:
    mov c,a
    lda placement_dx
    add c
    sta placement_dx
    jmp hold_stance
finish_guard_advance:
    mvi a,guard_advance_dx
    jmp move_guard
finish_guard_recoil:
.if PROFILE == 0
    lda guard_recoil_limit
    sui guard_stance_x
    sta guard_placement_dx
    xra a
    sta guard_recoil_limit
    jmp hold_stance
.endif
.if PROFILE
    mvi a,guard_retreat
.endif
move_guard:
    mov c,a
    lda guard_placement_dx
    add c
    sta guard_placement_dx
    jmp hold_stance

draw_health:
    xra a
    sta health_dirty
    lda guard_health
    lxi h,0df04h
    call draw_health_slots
    lda prince_health
    lxi h,0c004h
draw_health_slots:
    mov c,a
    mvi b,3
health_slot:
    mov a,h
    ani 10h
    lxi d,prince_health_spent
    jz health_select
    lxi d,guard_health_spent
health_select:
    mov a,c
    ora a
    jz health_row
    dcr c
    ; The filled bitmap follows the spent bitmap for this side.
    mov a,e
    adi 14
    mov e,a
    jnc health_row
    inr d
health_row:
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
    cpi 0bh
    jnz health_row
    mvi l,04h
    mov a,h
    ani 10h
    jnz health_right
    inr h
    jmp health_next
health_right:
    dcr h
health_next:
    dcr b
    jnz health_slot
    ret

; Seven scanlines, bottom first; ivory fill or grey outline on black.
; Mirror the bases at the outer edges so both tips point inward.
prince_health_spent:
    .incbin "../build/health.bin"
guard_health_spent = prince_health_spent + 28

prepare_guard_windup:
    ; Choose once, at the first retrace of guard 151. Either variant
    ; must be composed before the upcoming pose's normal deadline.
    lda retraces
    ora a
    jnz sample_guard_parry
    ei
    hlt
sample_guard_parry:
    lda combat_pending
    ani 40h
    jz prepare_windup
    lxi h,guard_parry_windup
    shld cursor
prepare_windup:
    push b
    call prepare_pose
    pop b
    jmp pace_wait

; AUTO.S:TestStrike, guard entering 153 against prince 150. Both
; fighters have drawn swords and stay on the same floor in this scene.
resolve_guard_strike:
    call combat_distance
    cpi 2 * 29
    lxi h,guard_parry_miss
    jnc store_next_pose
    lxi h,guard_blocked
    jmp store_next_pose

; TestStrike only wounds a sword-ready opponent on full extension (154).
guard_hits_prince:
    call strike_in_range
    jnc pace
    lxi h,prince_health
    dcr m
    mvi a,1
    sta health_dirty
    lxi h,prince_dead
    jz store_next_pose
.if PROFILE == 0
    lda placement_dx
    adi prince_stance_x
    mvi d,prince_recoil_dx
    mvi e,255
    call recoil_limit
    sta prince_recoil_limit
.endif
    lxi h,prince_hurt
    jmp store_next_pose
prince_hits_guard:
    call strike_in_range
    jnc pace
    lxi h,guard_health
    dcr m
    mvi a,1
    sta health_dirty
    lxi h,guard_dead
    jz store_next_pose
.if PROFILE == 0
    lda guard_placement_dx
    adi guard_stance_x
    mvi d,guard_retreat
    mvi e,1
    call recoil_limit
    sta guard_recoil_limit
.endif
    lxi h,guard_hurt
    jmp store_next_pose

.if PROFILE == 0
; Clamp a sub-tile recoil to the last walkable pixel. A is stance X,
; D is the signed displacement, E steps the limit back towards stance.
recoil_limit:
    push psw
    add d
    call walkable_at_x
    jnc shorten_recoil
    pop psw
    add d
    ret
shorten_recoil:
    pop psw
    mov c,a
    mov a,d
    add e
    mov d,a
    mov a,c
    jnz recoil_limit
    ret
.endif
strike_in_range:
    call combat_distance
    sui 2 * 12
    cpi 2 * (29 - 12)
    ret
combat_distance:
    lda guard_placement_dx
    mov c,a
    lda placement_dx
    sub c
    adi guard_distance
    ret

.endif
.if GUARD_DRILL || WALK_PROBE
.if WORLD
walkable_step:
    add d
    jmp world_probe_step_floor
.endif
.if !WORLD
; In: A = stance X, D = step delta (shorter than one tile). Checking
; both endpoints covers every tile crossed. Preserve B for pace_wait.
walkable_step:
    mov e,a
    push b
    call walkable_at_x
    jnc walkable_step_done
    mov a,e
    add d
    call walkable_at_x
walkable_step_done:
    pop b
    ret

; Project the probe onto the selected LEVEL1 row.
; Carry means both floor and clear passage.
walkable_at_x:
.if WALK_PROBE
    ; Collision follows the real room tile span. The conservative walk clamp
    ; stays in the advance policy that decides when to change rooms.
    cpi walk_tile_left
    jc outside_walk_row
    cpi walk_tile_right
    jnc outside_walk_row
.endif
    sui TILE_ORIGIN
    jnc tile_column
    ora a
    ret
.if WALK_PROBE
outside_walk_row:
    ora a
    ret
.endif
tile_column:
.if WALK_PROBE
    push psw
    lhld walk_room
    mov a,m
    inx h
    mov h,m
    mov l,a
.if WORLD
    ; The record holds 30 original tiles: three stacked 10-tile rows.
    push d
    lda world_row
    mov e,a
    mvi d,0
    mov a,e
    add a
    add a
    add e
    add a
    mov e,a
    mvi d,0
    dad d
    pop d
.endif
    pop psw
.endif
.if !WALK_PROBE
    lxi h,level1_tiles + LEVEL_ROW_OFFSET
.endif
    call find_tile_in_row
    call read_terrain_id
.if WORLD
    cpi 4
    jnz world_gate_done
    ; A = index of the gate tile in this room's 30 original tiles.
    lda world_row
    mov e,a
    mvi d,0
    mov a,e
    add a
    add a
    add e
    add a
    add b
    call world_gate_passable
    jc world_gate_open
    xra a
    ret
world_gate_open:
    stc
    ret
world_gate_done:
    cpi 11
    jnz world_loose_done
    ; Loose floor: a broken tile behaves exactly like empty space.
    lda world_row
    mov e,a
    mvi d,0
    mov a,e
    add a
    add a
    add e
    add a
    add b
    call world_loose_broken
    jnc world_loose_intact
    lda walk_air
    rrc
    ret
world_loose_intact:
    mvi a,11
world_loose_done:
.endif
    ; BGDATA.S IDs; CMPSPACE and CMPBARR in CTRLSUBS.S.
.if WALK_PROBE
    jnz walk_nonempty
    lda walk_air
    rrc
    ret
walk_nonempty:
.endif
    ora a
    rz                  ; space
.if SCENE_GATE
    cpi 4
    jnz terrain_static
    ; Match the gate to its committed phase.
    mov a,l
    cpi level1_tiles + GATE_TILE_OFFSET - (level1_tiles + GATE_TILE_OFFSET) / 256 * 256
    jz terrain_gate
.if active_gate && GATE_COUNT == 2
    cpi (level1_tiles + GATE2_TILE_OFFSET) & 255
    jz terrain_gate2
.endif
    mvi a,4
terrain_static:
.endif
    mov b,a
    lxi h,blocked_terrain
    mvi c,blocked_terrain_end - blocked_terrain
terrain_barrier:
    mov a,b
    cmp m
    rz
    inx h
    dcr c
    jnz terrain_barrier
    cpi 26              ; arch tops and higher IDs have no floor
    ret
blocked_terrain:
    .db 4,7,9,12,13,18,20 ; gate, panels, pillar top, mirror, slicer, block
blocked_terrain_end:
.if SCENE_GATE
.if active_gate && GATE_COUNT == 2
terrain_gate2:
    lda gate2_phase
    jmp terrain_gate_clearance
.endif
terrain_gate:
    ; gate_phase is the phase just committed to VRAM. Require clearance
    ; through the full actor strip above the walkway.
    lda gate_phase
terrain_gate_clearance:
    call gate_step
    cpi (gate_bottom - actor_top + GATE_LIFT) / GATE_LIFT
    cmc
    ret
.endif

; A = X relative to the row origin; HL = first tile.
find_tile_in_row:
.if WORLD
    mvi b,0
.endif
find_tile_loop:
    sui TILE_WIDTH
    rc
    inx h
.if WORLD
    inr b
.endif
    jmp find_tile_loop

.endif

read_terrain_id:
    mvi a,level1_edd
    out 10h
.if WORLD
    mov c,m
    xra a
    out 10h
    mov a,c
.endif
.if !WORLD
    mov b,m
    xra a
    out 10h
    mov a,b
.endif
    ani 31
    ret
.endif
.if GUARD_DRILL
hold_prince_dead:
    lxi h,guard_hurt - pose_size
    jmp store_next_pose
hold_guard_dead:
    lxi h,prince_advance - pose_size
    jmp store_next_pose
resume_guard_recovery:
    lxi h,guard_recovery
    jmp store_next_pose
resume_guard_extension:
    lxi h,guard_extension
    jmp store_next_pose
.endif

; Carry means a combat action replaced a ready pose.
select_combat_action:
.if WORLD
    ; World input is sampled once per pose in world_tick/world_input.
    xra a
    ret
.endif
.if WALK_PROBE
.if !WORLD
    lhld cursor
    lxi d,walk_left
    call compare_de
    jnc no_strike
    ; Read direction from the same keyboard sample as the Up edge.
    lda walk_held
    ani 5
    jz idle_jump
    call walk_set_direction
    mvi e,0
    jz direction_kept
    mvi e,1
direction_kept:
    lda walk_jump
    ora a
    jnz start_standing_jump
    ; CTRL.S's standing handler: back means DoTurn before any run or step.
    mov a,e
    ora a
    jz same_direction
    lda walk_direction
    cpi 1
    lxi h,turn_left
    jz start_turn
    lxi h,turn_right
start_turn:
    shld cursor
    stc
    ret
same_direction:
    lda walk_held
    ani 20h
    jz start_run
    lda walk_direction
    cpi 1
    mvi d,walk_left_reach
    jz check_walk
    mvi d,walk_right_reach
    jmp check_walk
idle_jump:
    lda walk_jump
    ora a
    rz
    lhld walk_room
    lxi d,13               ; staircase anchor, zero if the row has no exit
    dad d
    mov e,m
    mov a,e
    ora a
    jz start_vertical_jump
    lda placement_dx
    adi walk_anchor
    sub e
    sui 4
    cpi 44
    jnc start_vertical_jump
    mov a,e
    sui walk_anchor
    sta placement_dx
    xra a
    sta walk_jump
    lxi h,exit_stairs
    jmp start_walk
walk_set_direction:
    ani 4
    jnz walk_have_direction
    inr a
walk_have_direction:
    mov c,a
    lda walk_direction
    cmp c
    mov a,c
    sta walk_direction
    ret

.endif

advance_walk:
.if WORLD
    jmp world_advance
.endif
.if !WORLD
    lxi d,exit_stairs
    call compare_de
    jc advance_walk_motion
    lxi d,pose_size
    dad d
    lxi d,scene_end
    call compare_de
    jz finish_walk_exit
    jmp walk_continue
advance_walk_motion:
    lxi d,walk_left
    call compare_de
    jc pace
    lxi d,pose_size
    dad d
    lxi d,walk_right
    call compare_de
    jz finish_walk_left
    lxi d,run_left
    call compare_de
    jc walk_continue
    jz finish_walk_right
    lxi d,run_right_end
    call compare_de
    jc advance_run
    jnz advance_walk_action
advance_run:
    ; CTRL.S gates the first standing jump, full run jump and braking.
    lxi d,9
    call walk_pose_field
    mov c,a
    cpi 4
    jc run_startup
    ; control_running order: a released lane brakes only on footfall 7 or
    ; 11, a held reverse wins, and otherwise Up still starts the run jump.
    lda walk_held
    ani 5
    jnz run_horizontal
    mov a,c
    cpi 7
    jz start_brake
    cpi 11
    jz start_brake
    jmp run_check_jump
run_horizontal:
    lda walk_direction
    mov e,a
    lda walk_held
    ana e
    jz start_run_exit
run_check_jump:
    mov a,c
    cpi 7                   ; run_jump requires frame_7_run
    jc continue_run
    lda walk_jump
    ora a
    jnz jump_from_run
    jmp continue_run
run_startup:
    lda walk_direction
    mov e,a
    lda walk_held
    ana e
    jz continue_run
    lda walk_jump
    ora a
    jnz standing_jump_from_run
continue_run:
    lda walk_direction
    cpi 1
    lxi d,run_left_end
    jz wrap_run
    lxi d,run_right_end
wrap_run:
    call compare_de
    jnz run_next
    lxi h,cycle_left
    lda walk_direction
    cpi 1
    jz run_next
    lxi h,cycle_right
run_next:
    shld walk_next
    call walk_pose_delta
    mov d,a
    lda placement_dx
    adi walk_anchor
    mov e,a
    call lane_step
    jc run_cross
    mov a,e
    call walkable_step
    jnc stop_running
    mov a,d
    lhld walk_next
    jmp move_walk
run_cross:
    call change_lane_room
    jnc start_brake
    lhld walk_next
    jmp store_next_pose
start_run_exit:
    ; A held lane opposite the current direction wins over Up.
    xra a
    sta walk_jump
    lda walk_direction
    cpi 1
    lxi h,reverse_left
    jz store_next_pose
    lxi h,reverse_right
    jmp store_next_pose
start_brake:
    xra a
    sta walk_jump
    lda walk_direction
    cpi 1
    lxi h,brake_left
    jz store_next_pose
    lxi h,brake_right
    jmp store_next_pose
stop_running:
    xra a
    sta walk_jump
    call walk_idle_pose
    jmp store_next_pose
jump_from_run:
    call start_jump
    jmp pace
standing_jump_from_run:
    call start_standing_jump
    jmp pace
start_run:
    lda walk_direction
    cpi 1
    lxi h,run_left
    jz start_walk
    lxi h,run_right
    jmp start_walk

start_jump:
    lda walk_direction
    cpi 1
    lxi h,jump_left
    lxi d,jump_left_end
    jz test_jump
    lxi h,jump_right
    lxi d,jump_right_end
    jmp test_jump
start_standing_jump:
    lda walk_direction
    cpi 1
    lxi h,standing_jump_left
    lxi d,standing_jump_left_end
    jz test_jump
    lxi h,standing_jump_right
    lxi d,standing_jump_right_end
test_jump:
    xra a
    sta walk_jump
    ; Check every displacement before taking off. A gap is passable in
    ; the airborne frames, but both the takeoff and landing need floor.
    push b
    push h
    shld walk_next
    xchg
    shld walk_jump_end
    lhld walk_room
    push h                  ; restore the starting room if the jump fails
    lda placement_dx
    adi walk_anchor
    sta walk_test_x
test_jump_pose:
    lhld walk_next
    lxi d,8
    dad d
    mov d,m
    inx h
    mov a,m
    sta walk_air
    inx h
    shld walk_next
    lda walk_test_x
    call lane_step
    jnc test_jump_floor
    call probe_lane_cross
    jnc test_jump_fail
    shld walk_room
test_jump_floor:
    sta walk_test_x
    call walkable_at_x
    mvi a,0
    sta walk_air
    jnc test_jump_fail
    lhld walk_jump_end
    xchg
    lhld walk_next
    call compare_de
    jnz test_jump_pose
    pop h
    shld walk_room
    pop h
    pop b
    jmp start_walk
test_jump_fail:
    pop h
    shld walk_room
    pop h
    pop b
start_vertical_jump:
    xra a
    sta walk_jump
.if LEVEL_ROW_OFFSET - LEVEL_ROW_OFFSET / 30 * 30
    call jump_ceiling
    jnz start_ceiling_jump
.endif
    lda walk_direction
    cpi 1
    lxi h,vertical_left
    jz start_walk
    lxi h,vertical_right
    jmp start_walk

.if LEVEL_ROW_OFFSET - LEVEL_ROW_OFFSET / 30 * 30
start_ceiling_jump:
    lda walk_direction
    cpi 1
    lxi h,vertical_ceiling_left
    jz start_walk
    lxi h,vertical_ceiling_right
    jmp start_walk

jump_ceiling:
    ; DoJumphigh tests the block one row up at the hand-contact X.
    push b
    lhld walk_room
    mov e,m
    inx h
    mov h,m
    mov l,e
    lxi d,-10
    dad d
    lda placement_dx
    adi walk_anchor - TILE_ORIGIN - 6
    call find_tile_in_row
    call read_terrain_id
    pop b
    rz
    cpi 9                   ; pillar top
    rz
    cpi 12                  ; panel without floor
    rz
    cpi 26                  ; arch top
    rc                      ; nonzero = floor or solid block
    xra a
    ret
.endif

advance_walk_action:
    xra a
    sta walk_jump
    lxi d,jump_right_end
    call compare_de
    jc jump_action
    jz jump_action
    lxi d,standing_jump_right_end
    call compare_de
    jc standing_jump_action
    jz standing_jump_action
    lxi d,brake_right_end
    call compare_de
    jc brake_action
    jz brake_action
    lxi d,reverse_right_end
    call compare_de
    jc reverse_action
    jz reverse_action
    lxi d,turn_right_end
    call compare_de
    jc turn_action
    jz turn_action
    lxi d,vertical_left_end
    call compare_de
    jz finish_brake
    lxi d,vertical_right_end
    call compare_de
    jz finish_brake
    lxi d,vertical_ceiling_left_end
    call compare_de
    jz finish_brake
    lxi d,vertical_ceiling_right_end
    call compare_de
    jz finish_brake
    jmp slide_walk
jump_action:
    lxi d,jump_left_end
    call compare_de
    jz finish_run_jump
    lxi d,jump_right_end
    call compare_de
    jz finish_run_jump
    jmp jump_move
finish_run_jump:
    call jump_apply_delta
    lda walk_direction
    cpi 1
    lxi h,cycle_left
    jz store_next_pose
    lxi h,cycle_right
    jmp store_next_pose
standing_jump_action:
    lxi d,standing_jump_left_end
    call compare_de
    jz finish_standing_jump
    lxi d,standing_jump_right_end
    call compare_de
    jnz jump_move
finish_standing_jump:
    call walk_idle_pose
jump_move:
    call jump_apply_delta
    jmp store_next_pose

; Apply one scripted jump displacement, preserving the pose in HL.
jump_apply_delta:
    push h
    call walk_pose_delta
    mov d,a
    lda placement_dx
    adi walk_anchor
    call lane_step
    jc jump_cross
    sui walk_anchor
    sta placement_dx
    pop h
    ret
jump_cross:
    call change_lane_room
    pop h
    ret

.endif

; A = old lane X, D = signed displacement. Return wrapped new X in A,
; carry set only when the step crossed the real tile seam.
lane_step:
    add d
    mov c,a
    jc lane_step_carry
    mov a,d
    ora a
    jm lane_step_cross       ; negative step borrowed below zero
    mov a,c
    cpi walk_tile_right
    cmc
    ret
lane_step_carry:
    mov a,d
    ora a
    jp lane_step_cross       ; positive step overflowed past 255
    mov a,c
    cpi walk_tile_left
    ret
lane_step_cross:
    mov a,c
    stc
    ret
.if !WORLD

; A = wrapped new X, D = signed displacement. On success return the
; linked room in HL and the X on its side of the seam in A.
probe_lane_cross:
    mov b,a
    lhld walk_room
    call walk_room_link
    rnc
    mov a,d
    ora a
    mov a,b
    jm lane_enter_left
    adi lane_overshoot_right
    stc
    ret
lane_enter_left:
    adi lane_overshoot_left
    stc
    ret

change_lane_room:
    call probe_lane_cross
    rnc
    shld walk_room
    sui walk_anchor
    sta placement_dx
    call show_walk_room
    stc
    ret

brake_action:
    lxi d,brake_left_end
    call compare_de
    jz finish_brake
    lxi d,brake_right_end
    call compare_de
    jnz slide_walk
finish_brake:
    call walk_idle_pose
    jmp slide_walk
reverse_action:
    lxi d,reverse_left_end
    call compare_de
    jz finish_reverse
    lxi d,reverse_right_end
    call compare_de
    jnz slide_walk
finish_reverse:
    call safe_walk_delta
    call apply_walk_delta
    lda walk_direction
    xri 5
    sta walk_direction
    cpi 1
    lxi h,reverse_cycle_left
    jz store_next_pose
    lxi h,reverse_cycle_right
    jmp store_next_pose
turn_action:
    lxi d,turn_left_end
    call compare_de
    jz finish_turn
    lxi d,turn_right_end
    call compare_de
    jnz slide_walk
finish_turn:
    lda walk_direction
    cpi 1
    mvi a,turn_left_dx
    jz apply_turn_delta
    mvi a,turn_right_dx
apply_turn_delta:
    call apply_walk_delta
    call walk_idle_pose
    jmp slide_walk
slide_walk:
    call safe_walk_delta
    jmp move_walk
safe_walk_delta:
    ; Collision truncates the skid, not the animation.
    call walk_pose_delta
    ora a
    rz
    push h
    mov d,a
    lda placement_dx
    adi walk_anchor
    mov e,a
    call walkable_step
    pop h
    mov a,d
    rc
    xra a
    ret
walk_pose_delta:
    lxi d,8
walk_pose_field:
    push h
    lhld cursor
    dad d
    mov a,m
    pop h
    ret

walk_continue:
    xra a
    sta walk_jump
    jmp store_next_pose

finish_walk_left:
    xra a
    sta walk_jump
    mvi a,walk_left_dx
    lxi h,walk_left_idle
    jmp move_walk
finish_walk_right:
    xra a
    sta walk_jump
    mvi a,walk_right_dx
    lxi h,walk_right_idle
move_walk:
    call apply_walk_delta
    jmp store_next_pose
.endif

apply_walk_delta:
    mov c,a
    lda placement_dx
    add c
    sta placement_dx
    ret
walk_idle_pose:
    lda walk_direction
    cpi 1
    lxi h,walk_left_idle
    rz
    lxi h,walk_right_idle
    ret

.if !WORLD
check_walk:
    lda placement_dx
    adi walk_anchor
    mov e,a
    add d
    cpi walk_min_x
    jc cross_walk_room
    cpi walk_max_x
    jnc cross_walk_room
    mov a,e
    call walkable_step
    rnc
    mov a,d
    cpi walk_left_reach
    lxi h,walk_left
    jz start_walk
    lxi h,walk_right
start_walk:
    shld cursor
    stc
    ret

cross_walk_room:
    ; Only transfer from a walkable tile. The room links already check
    ; the last tile of this room and the first tile of the destination.
    push b
    mov a,e
    call walkable_at_x
    pop b
    rnc
    lhld walk_room
    call walk_room_link
    rnc
    shld walk_room
    mov a,c
    sta placement_dx
    call walk_idle_pose
    push h
    call show_walk_room
    pop h
    jmp start_walk

; In: HL = room record, D = signed step. Out: carry set with HL = linked
; room and C = entry placement_dx; carry clear when that side is closed.
walk_room_link:
    inx h
    inx h
    mvi c,(walk_entry_left - walk_anchor) & 255
    mov a,d
    ora a
    jm walk_room_link_read
    inx h
    inx h
    mvi c,(walk_entry_right - walk_anchor) & 255
walk_room_link_read:
    mov e,m
    inx h
    mov a,m
    ora e
    rz
    mov h,m
    mov l,e
    stc
    ret

.endif

show_walk_room:
    ; Hide the partial redraw and reveal only after the new actor commit.
    ei
    hlt
    lxi h,walk_black_palette
    call set_palette
    mvi a,1
    sta walk_reveal
.if WORLD
    call world_erase_pose
    ; The destination already owns walk_room; discard old flask pixels
    ; before drawing any destination sprites.
    mvi c,0
    call world_flask_scan
.endif
    call stage_walk_background
    call draw_background
    call load_walk_coverage
.if WORLD
    call clear_workspace
    lxi h,copy_spans
    mvi m,0
    call world_room_drawn
.endif
    ret

reveal_walk_room:
    xra a
    sta walk_reveal
    ei
    hlt
    lxi h,palette
    jmp set_palette

walk_black_palette:
    .dw 0,0,0,0,0,0,0,0

stage_walk_background:
.if WORLD
    jmp world_stage_room
.endif
.if !WORLD
    ; Mapping the cache hides VRAM, so copy its RLE stream to main RAM first.
    lhld walk_room
    lxi d,6
    dad d
    mov a,m
    out 10h
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    mov c,m
    inx h
    mov b,m
    xchg
    lxi d,walk_background_buffer
stage_walk_byte:
    mov a,m
    stax d
    inx h
    inx d
    dcx b
    mov a,b
    ora c
    jnz stage_walk_byte
    xra a
    out 10h
    lxi d,walk_background_buffer
    ret
.endif

; Decode the room's foreground coverage into the staging buffer once the RLE
; copy has been drawn; the buffer is free after draw_background. The blob
; starts at the RLE address plus the RLE length in the same EDD window.
load_walk_coverage:
.if WORLD
    jmp world_load_mask
.endif
.if !WORLD
    ; The blob omits zero rows, so the previous room's mask must go first.
    call clear_coverage
    lhld walk_room
    lxi d,11
    dad d
    mov a,m
    inx h
    ora m                ; appended coverage length, 0 disables occlusion
    rz
    lhld walk_room
    lxi d,6
    dad d
    mov a,m
    out 10h
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    mov c,m
    inx h
    mov b,m
    xchg
    dad b                ; coverage blob follows the RLE stream
    call decode_coverage
    xra a
    out 10h
    ret
load_coverage_none:
    call clear_coverage
    ret

; Coverage blob: for each of 32 columns a run count, then per run the start
; scratch row, the row count and the 8-pixel mask repeated over those rows.
; Runs only carry nonzero rows; the mask is identical for both actor planes.
decode_coverage:
    push h
    xra a
    sta cov_col_index
    lxi h,walk_coverage
    shld cov_dest
    pop h
decode_coverage_column:
    mov c,m              ; runs in this column
    inx h
decode_coverage_run:
    mov a,c
    ora a
    jz decode_coverage_next
    mov e,m              ; start row
    inx h
    mov b,m              ; row count
    inx h
    mov d,m              ; mask byte
    inx h
    push h
    push b
    lhld cov_dest
    mov a,l
    add e
    mov l,a
    mov a,h
    aci 0
    mov h,a
    pop b
    mov a,b
    ora a
    jz decode_coverage_filled
decode_coverage_fill:
    mov m,d
    inx h
    dcr b
    jnz decode_coverage_fill
decode_coverage_filled:
    pop h
    dcr c
    jmp decode_coverage_run
decode_coverage_next:
    push h               ; keep the blob pointer while advancing the column
    lhld cov_dest
    lxi b,0x80
    dad b
    shld cov_dest
    pop h
    lda cov_col_index
    inr a
    sta cov_col_index
    cpi column_count
    jc decode_coverage_column
    ret

clear_coverage:
    lxi h,walk_coverage
    mvi b,16             ; 4096 bytes = 32 columns × 128 rows
    xra a
clear_coverage_page:
    mvi c,0
clear_coverage_byte:
    mov m,a
    inr l
    dcr c
    jnz clear_coverage_byte
    inr h
    dcr b
    jnz clear_coverage_page
    ret
.endif

; The composition buffer still holds the pose just drawn for dirty_now, so
; zeroing foreground bits here keeps both actor planes out of the room's
; front layer. The previous dirty union is cleared and committed normally,
; so pixels the actor leaves under a front layer are still erased.
clip_actor_coverage:
.if WORLD
    jmp world_clip_coverage
.endif
.if !WORLD
    lxi h,dirty_now
    lxi d,walk_coverage
    mvi b,0
clip_coverage_column:
    mov c,m              ; start row
    inx h
    mov a,m              ; end row
    inx h
    sub c
    jc clip_coverage_next
    jz clip_coverage_next
    sta clip_rows_left
    push h
    push d
    mov a,b
    adi scratch / 256
    mov h,a
    mov l,c
    mov a,e
    add c
    mov e,a
    mov a,d
    aci 0
    mov d,a
clip_coverage_row:
    ldax d
    ora a
    jz clip_coverage_clear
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
clip_coverage_clear:
    inx d
    inr l
    lda clip_rows_left
    dcr a
    sta clip_rows_left
    jnz clip_coverage_row
    pop d
    pop h
clip_coverage_next:
    mov a,e
    adi 80h
    mov e,a
    jnc clip_coverage_advanced
    inr d
clip_coverage_advanced:
    inr b
    mov a,b
    cpi column_count
    jc clip_coverage_column
    ret
.endif
.endif
.if !WALK_PROBE
    lda combat_pending
    ora a
.if GUARD_DRILL
    ani 65h             ; Left, Right, Shift and Ctrl; Up restarts.
.endif
    rz
    lhld cursor
    lxi d,input_start
    call compare_de
    jc no_strike
    lxi d,strike_pose
    call compare_de
    jnc no_strike
.if COMBAT_ENTRY
    lda combat_pending
    ani 40h
    jnz select_block
.if GUARD_DRILL
    lda combat_pending
    ani 20h
    jnz select_attack
    lda combat_pending
    ani 01h
    jz select_retreat
    ; Do not advance to less than the minimum sword distance.
    call combat_distance
    cpi 2 * 12 - (advance_dx - 256)
    jc no_strike
    mvi d,advance_dx
    jmp check_prince_step
select_retreat:
    lda placement_dx
    adi prince_stance_x + retreat_dx
    cpi 193
    jnc no_strike
    mvi d,retreat_dx
check_prince_step:
    lda placement_dx
    adi prince_stance_x
    call walkable_step
    jnc no_strike
    mov a,d
    cpi advance_dx
    lxi d,prince_advance
    jz select_attack
    lxi d,prince_retreat
    jmp select_attack
.endif
.if !GUARD_DRILL
    jmp select_attack
.endif
select_block:
    lxi d,strike_end
select_attack:
.endif
    xchg
    shld cursor
    stc
    ret
.endif
no_strike:
    ora a
    ret

on_retrace:
    push psw
    lda retraces
    inr a
    sta retraces
    ; Latch taps during RAM composition instead of polling only when idle.
    in 1
    cma
.if GUARD_DRILL || WALK_PROBE
    ani 60h
    push b
    mov b,a
    ; PPI port B selects the palette index in output mode; switch to input
    ; only while reading the cursor-key matrix. Mode-set clears the latches.
    mvi a,8ah
    out 0
    mvi a,0feh
    out 3
    in 2
    mov c,a
    mvi a,88h
    out 0
    xra a
    out 2
    mvi a,0ffh
    out 3
    mov a,c
    cma
.if WORLD
    ani 0f0h
.endif
.if !WORLD
    ani 70h
.endif
    rrc
    rrc
    rrc
    rrc
    ora b
    pop b
.endif
.if WALK_PROBE
    push b
    mov b,a
.if WORLD
    lda world_raw_keys
    mov c,a
    mov a,b
    sta world_raw_keys
    mov a,c
.endif
.if !WORLD
    lda walk_held
.endif
    cma
    ana b
    mov c,a
.if WORLD
    ; An IRQ can interrupt a pose after its restart check. Consume the
    ; chord before exposing Down or Shift to that pose. Keep raw history
    ; so holding the chord across the reload cannot restart twice.
    mov a,b
    ani 48h
    cpi 48h
    jnz world_game_keys
    mvi b,0
    mov a,c
    ani 48h
    jz world_edge_stored
    sta walk_restart
    jmp world_edge_stored
world_game_keys:
    lda world_edge
    ora c
    sta world_edge
    mov a,c
    ani 20h
    jz world_edge_stored
    sta world_pickup_edge
world_edge_stored:
    mov a,b
    sta walk_held
    pop b
    jmp retrace_done
.endif
.if !WORLD
    ani 40h
    jz no_restart_edge
    sta walk_restart
no_restart_edge:
    mov a,c
    ani 2
    jz no_jump_edge
    sta walk_jump
no_jump_edge:
    mov a,b
    sta walk_held
    pop b
    ani 25h
.endif
.endif
.if !WALK_PROBE
.if COMBAT_ENTRY
.if !GUARD_DRILL
    ani 60h
.endif
.endif
.if !COMBAT_ENTRY
    ani 20h
.endif
.endif
    jz retrace_done
    push b
    mov b,a
    lda combat_pending
    ora b
    sta combat_pending
    pop b
retrace_done:
    pop psw
    ei
    ret

compare_de:
    mov a,l
    sub e
    mov a,h
    sbb d
    rc
    mov a,l
    xra e
    mov c,a
    mov a,h
    xra d
    ora c
    ret

; Only a committed pose contributes to the next dirty union.
remember_bounds:
    lxi h,dirty_now
    lxi d,dirty_previous
    mvi b,column_count * 2
remember_byte:
    mov a,m
    stax d
    inx h
    inx d
    dcr b
    jnz remember_byte
    ret

prepare_pose:
.if PROFILE == 1
    hlt
.endif
    call compose_pose
prepare_end:
.if PROFILE == 2
    hlt
.endif
    ret

compose_pose:
    call clear_spans
    lxi h,dirty_now
    call reset_bounds
.if !PHASE_CACHE
    mvi a,column_count
    sta guard_first
    xra a
    sta guard_end
.endif
.if PHASE_CACHE
.if SHADOW
    lxi h,overlay_shadow_row
    shld overlay_actor_row + 1
.if COMPACT_STRIKE
    lxi h,overlay_compact_shadow
    shld overlay_compact_actor + 1
.endif
.endif
.endif
.if WORLD
    call world_compose_guard
.endif
.if !WALK_PROBE
    lda guard_placement_dx
    mov c,a
    lhld cursor
.if GUARD_DRILL && PROFILE == 0
    ; Limit X before phase selection, so art and settled position agree.
    mov a,m
    add c
    mov b,a
    lda guard_recoil_limit
    cmp b
    jc place_guard
    sub m
    mov c,a
place_guard:
.endif
    call place_actor
.if !PHASE_CACHE
    push h
    call find_guard_columns
    pop h
.endif
.endif
.if PHASE_CACHE
.if SHADOW
    xchg
    lxi h,overlay_row
    shld overlay_actor_row + 1
.if COMPACT_STRIKE
    lxi h,overlay_compact_row
    shld overlay_compact_actor + 1
.endif
    xchg
.endif
.endif
.if WALK_PROBE
    lhld cursor
.if !WORLD
    lxi d,4                 ; skip the empty guard record
    dad d
.endif
.if WORLD
    call world_prince_pose
.endif
.endif
    lda placement_dx
    mov c,a
.if GUARD_DRILL && PROFILE == 0
    mov a,m
    add c
    mov b,a
    lda prince_recoil_limit
    cmp b
    jnc place_prince
    sub m
    mov c,a
place_prince:
.endif
    call place_actor
.if PHASE_CACHE
    xra a
    out 10h
.endif
.if SCENE_GATE
    call prepare_gate
.endif
.if !GUARD_DRILL && !WALK_PROBE
    call mask_jamb
.endif
.if WALK_PROBE
    call clip_actor_coverage
.endif
    jmp build_copy_spans

.if !PHASE_CACHE
; Only columns touched by the guard can need the prince's opaque mask.
find_guard_columns:
    lxi h,dirty_now + 1
    mvi b,0
guard_column:
    mov a,m
    ora a
    jz guard_next
    lda guard_first
    cmp b
    jc guard_first_known
    mov a,b
    sta guard_first
guard_first_known:
    mov a,b
    inr a
    sta guard_end
guard_next:
    inx h
    inx h
    inr b
    mov a,b
    cpi column_count
    jnz guard_column
    ret
.endif

clear_workspace:
.if WALK_PROBE
    ; One 256-byte page per screen byte column: plane 0 uses rows 0-127,
    ; plane 1 the same offsets with bit 7 set.
    lxi h,scratch
    mvi d,column_count
clear_wide_page:
    mvi c,0
    xra a
clear_wide_byte:
    mov m,a
    inr l
    dcr c
    jnz clear_wide_byte
    inr h
    dcr d
    jnz clear_wide_page
    ret
.endif
.if !WALK_PROBE
    ; Two columns per page, two 64-byte planes per column. L bit 6
    ; selects the second plane without moving the strip's row offset.
    lxi h,scratch
    mvi b,column_count / 2
    xra a
clear_page:
    mvi c,64
clear_group:
    mov m,a
    inr l
    mov m,a
    inr l
    mov m,a
    inr l
    mov m,a
    inr l
    dcr c
    jnz clear_group
    inr h
    dcr b
    jnz clear_page
    ret
.endif

; Clear the last prepared spans (not necessarily the last committed pose).
clear_spans:
    lxi h,copy_spans
clear_span:
    mov a,m
    ora a
    rz
    mov b,a
    inx h
    inx h
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    push h
    xchg
    xra a
clear_span_group:
    mov m,a
    inr l
    mov m,a
    inr l
    mov m,a
    inr l
    mov m,a
    inr l
    dcr b
    jnz clear_span_group
    pop h
    jmp clear_span

reset_bounds:
    mvi b,column_count
reset_column:
    mvi m,strip_rows
    inx h
    mvi m,0
    inx h
    dcr b
    jnz reset_column
    ret

; Actor: pixel X, baseline, relative draw list. Return next actor in HL.
place_actor:
    mov a,c
.if WORLD
    ; C encodes anchor - walk_anchor. Recover its high byte before
    ; adding the pose origin, so off-screen columns stay signed.
    cpi 256 - walk_anchor
    cmc
    sbb a
    mov b,a
    mov a,c
.endif
    add m
    mov c,a
.if WORLD
    mov a,b
    aci 0
    rrc
    rrc
    rrc
    ani 0e0h
    mov b,a
.endif
    inx h
    lda placement_dy
.if WORLD
    adi world_actor_baseline
.endif
.if !WORLD
    add m
.endif
    sta actor_baseline
.if WORLD
    mov e,m
    inx h
    mov d,m
    inx h
.endif
.if !WORLD
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
.endif
    push h
    xchg
.if PHASE_CACHE
.if HYBRID_STRIKE
    ; A nonzero high byte tags on-demand artwork and indexes its refill
    ; plan. Phase zero still uses the original resident pointer offset.
    mov a,h
    ora a
    jz resident_actor
    mov a,c
    ani 7
    jnz refill_shifted
    mvi h,0
    jmp resident_actor
refill_shifted:
    push b
    call refill_actor
    pop b
    jmp phase_ready
resident_actor:
.endif
    ; HL holds the actor's pointer-table offset; X selects the slot.
.if WALK_PROBE
    mov e,h
.if WORLD
    ; Bits 15:14 index the four resident phase slots; low 14 bits are the
    ; offset inside that slot's art window.
    mov a,h
    ani 3fh
    mov h,a
    mov a,e
    rlc
    rlc
    ani 3
    add a                   ; two-byte slot records
.endif
.if !WORLD
    mov a,h
    ani 7fh
    mov h,a
    mov a,e
    rlc
    ani 1                   ; facing is encoded in the drawing record
    add a                   ; two-byte slot records
.endif
.endif
.if !WALK_PROBE
    mov a,c
    ani 7
    add a
.endif
    push h
    mov e,a
    mvi d,0
    lxi h,phase_slots
    dad d
    mov a,m
    out 10h
    inx h
    mov a,m
    pop h
.if WALK_PROBE
    add h                   ; the walking pose table spans two pages
.endif
    mov h,a
    mov e,m
    inx h
    mov h,m
    mov l,e
.if HYBRID_STRIKE
phase_ready:
.endif
    mov a,c
.endif
.if !PHASE_CACHE
    mov a,c
    ; Subtract the artwork's native phase before splitting into column and shift.
    sub m
    inx h
    mov c,a
.endif
    rrc
    rrc
    rrc
    ani 31
.if WORLD
    ora b
.endif
    sta actor_column
.if !PHASE_CACHE || WALK_PROBE
    mov a,c
    ani 7
.if !WALK_PROBE
    sta actor_phase
.endif
.if PAIRED_COLUMNS
.if WORLD
    ; Patch both planes once per actor, not once per strip.
    push h
    mov e,a
    add a
    add a
    add e
    mov e,a
    mvi d,0
    lxi h,pair_rotations
    dad d
    mov a,m
    sta pair_bits_lo + 1
    sta pair_bits_hi + 1
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    xchg
    shld pair_rotate_lo
    shld pair_rotate_hi
    xchg
    mov e,m
    inx h
    mov d,m
    xchg
    shld pair_rotate_lo + 2
    shld pair_rotate_hi + 2
    pop h
    jmp place_actor_overlay
; Mask, then four 8080 opcodes (0F=RRC, 07=RLC, 00=NOP).
pair_rotations:
    .db 0,0,0,0,0
    .db 1,15,0,0,0
    .db 3,15,15,0,0
    .db 7,15,15,15,0
    .db 15,15,15,15,15
    .db 31,7,7,7,0
    .db 63,7,7,0,0
    .db 127,7,0,0,0
.endif
.if !WORLD
    jz pair_aligned
    adi shift_tables / 256 - 1
    mov b,a
    adi 7
    jmp pair_pages
pair_aligned:
    mvi b,identity_column / 256
    mvi a,empty_column / 256
pair_pages:
    sta pair_spill_lo + 1
    sta pair_spill_hi + 1
    mov a,b
    sta pair_main_lo + 1
    sta pair_main_hi + 1
.endif
.endif
.if !PAIRED_COLUMNS
    jz place_aligned
    adi shift_tables / 256 - 1
    sta shift_page + 1
.if ROTATE_TABLES
    ; One rotation page serves both passes; select disjoint bits in each.
    lda actor_phase
    push h
    mov e,a
    mvi d,0
    lxi h,shift_masks - 1
    dad d
    mov a,m
    pop h
    sta shift_mask_bits + 1
    sta shift_mask_color_lo + 1
    sta shift_mask_color_hi + 1
    sta shift_copy_lo + 1
    sta shift_copy_hi + 1
.endif
    lxi d,shift_copy_row
    xchg
    shld shift_unmasked + 1
    xchg
    push h
    call overlay_pose
    pop h
    lda actor_column
    inr a
    sta actor_column
.if ROTATE_TABLES
    lda shift_mask_bits + 1
    cma
    sta shift_mask_bits + 1
    sta shift_mask_color_lo + 1
    sta shift_mask_color_hi + 1
    sta shift_or_lo + 1
    sta shift_or_hi + 1
.endif
.if !ROTATE_TABLES
    lda shift_page + 1
    adi 7
    sta shift_page + 1
.endif
    lxi d,shift_or_row
    xchg
    shld shift_unmasked + 1
    xchg
place_aligned:
.endif
.endif
place_actor_overlay:
    call overlay_pose
    pop h
    ret

.if HYBRID_STRIKE
refill_buffer = scratch - 256 - 1024
; Input: A = nonzero phase, H = one plus the refill table byte offset.
; Shared per-pose records: relative lookup page (bit 7 = merge), source,
; destination, end low byte. Destination spans cover main and carry for every phase.
refill_actor:
    dcr a
    push psw
    add a
    sta refill_draw_phase + 1
    pop psw
    adi shift_tables / 256 - 1
    sta refill_page + 1
    mov e,h
    dcr e
    mvi d,0
    lxi h,refill_table
    dad d
    mov a,m
    inx h
    mov h,m
    mov l,a
    mvi a,0e0h             ; Phase zero is at the start of window zero.
    out 10h
refill_record:
    mov a,m
    inx h
    ora a
    jz refill_draw
refill_page:
    adi 0
    mov b,a
    mov e,m
    inx h
    mov d,m
    inx h
    mov c,m
    inx h
    mov a,m
    inx h
    push d
    mov e,c
    mov d,a
    mov a,m
    inx h
    sta refill_copy_end + 1
    sta refill_merge_end + 1
    xthl
    mov a,b
    ora a
    jm refill_merge_start
refill_copy:
    mov c,m
    ldax b
    inx h
    stax d
    inx d
    mov c,m
    ldax b
    inx h
    stax d
    inx d
    mov a,e
refill_copy_end:
    cpi 0
    jnz refill_copy
    pop h
    jmp refill_record
refill_merge_start:
    ani 7fh
    mov b,a
refill_merge:
    mov c,m
    ldax b
    inx h
    xchg
    ora m
    xchg
    stax d
    inx d
    mov c,m
    ldax b
    inx h
    xchg
    ora m
    xchg
    stax d
    inx d
    mov a,e
refill_merge_end:
    cpi 0
    jnz refill_merge
    pop h
    jmp refill_record
refill_draw:
    mov e,m
    inx h
    mov h,m
    mov l,e
refill_draw_phase:
    lxi d,0
    dad d
    mov e,m
    inx h
    mov h,m
    mov l,e
    ret
.endif

; Draw command: row count, signed column/row offsets, artwork address.
overlay_pose:
    mov a,m
    inx h
    ora a
    rz
.if COMPACT_STRIKE
    sta compact_count + 1
    ani 7fh
.endif
    mov c,a
    lda actor_column
    add m
    sui first_column
    mov b,a
    inx h
    lda actor_baseline
    mov e,a
    mvi a,last_dirty_row
    sub e
    add m
    mov e,a
    inx h
.if WORLD
    ; Strip rows above screen row zero would wrap into the next VRAM column.
    lda world_band_base
    cma
    inr a
    jz world_top_ok
    mov d,a
    mov a,e
    add c
    cmp d
    jc world_top_ok
    mov a,d
    sub e
    jc skip_strip
    jz skip_strip
    mov c,a
world_top_ok:
.endif
    mov a,b
    cpi column_count
    jnc skip_strip
    mov a,e
    add c
    cpi strip_rows + 1
    jnc skip_strip
    cmp c
    jc skip_strip
    push h
    push b
    mov a,b
    add a
    mov l,a
    mvi h,0
    push d
    lxi d,dirty_now
    dad d
    pop d
    mov a,e
    cmp m
    jnc keep_start
    mov m,a
keep_start:
    inx h
    add c
    cmp m
    jc keep_end
    mov m,a
keep_end:
    pop b
    pop h
.if PAIRED_COLUMNS && (!WALK_PROBE || WORLD)
    push h
.if WORLD
    ; The guard may already be composited; merge instead of overwriting.
    lxi h,pair_mask
    shld pair_write + 1
.endif
.if !WORLD
    lxi h,pair_copy
    lda guard_first
    cmp b
    jz pair_check_guard_end
    jnc pair_set_writer
pair_check_guard_end:
    lda guard_end
    cmp b
    jc pair_set_writer
    jz pair_set_writer
    lxi h,pair_mask
pair_set_writer:
    shld pair_write + 1
.endif
    pop h
.endif
.if !PHASE_CACHE && !PAIRED_COLUMNS
    push h
shift_unmasked:
    lxi h,shift_or_row
    lda guard_first
    cmp b
    jz check_guard_end
    jnc set_shift_loop
check_guard_end:
    lda guard_end
    cmp b
    jc set_shift_loop
    jz set_shift_loop
    lxi h,shift_mask_row
set_shift_loop:
    shld shift_loop + 1
    pop h
.endif
    mov a,b
.if WALK_PROBE
    ; One 256-byte page per byte column; the row offset is the low byte.
    adi scratch / 256
    mov d,a
.endif
.if !WALK_PROBE
    rrc
    mov d,a
    ani 80h
    ora e
    mov e,a
    mov a,d
    ani 7
    adi scratch / 256
    mov d,a
.endif
.if !PAIRED_COLUMNS
    mov b,m
    inx h
    mov a,m
    inx h
    push h
    mov h,a
    mov l,b
.if COMPACT_STRIKE
compact_count:
    mvi a,0
    ora a
    jm overlay_compact_actor
.endif
.if !PHASE_CACHE
    lda actor_phase
    ora a
    jnz overlay_shifted
.endif
.if PHASE_CACHE
.if SHADOW
overlay_actor_row:
    jmp overlay_row
.endif
.endif
overlay_row:
    mov b,m
    inx h
    ldax d
    ana b
    ora m
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    ldax d
    ana b
    ora m
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    inr e
    dcr c
    jnz overlay_row
    pop h
    jmp overlay_pose

.if COMPACT_STRIKE
overlay_compact_actor:
    jmp overlay_compact_row
overlay_compact_row:
    mov a,m
    inx h
    ora m
    cma
    mov b,a
    dcx h
    ldax d
    ana b
    ora m
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    ldax d
    ana b
    ora m
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    inr e
    dcr c
    jnz overlay_compact_row
    pop h
    jmp overlay_pose
.if SHADOW
overlay_compact_shadow:
    mov b,m
    inx h
    mov a,b
    cma
    ana m
    stax d
    mov a,e
    xri 40h
    mov e,a
    mov a,m
    cma
    ana b
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    inr e
    dcr c
    jnz overlay_compact_shadow
    pop h
    jmp overlay_pose
.endif
.endif

.if PHASE_CACHE
.if SHADOW
; First actor only: the composition buffer is clear here. Invert the
; two colour bits inside the original silhouette; leave uncovered bits clear.
overlay_shadow_row:
    mov b,m
    inx h
    mov a,b
    ora m
    cma
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    mov a,b
    ora m
    cma
    stax d
    inx h
    mov a,e
    xri 40h
    mov e,a
    inr e
    dcr c
    jnz overlay_shadow_row
    pop h
    jmp overlay_pose
.endif
.endif

.if !PHASE_CACHE
overlay_shifted:
    ; A strip is shorter than 256 bytes; compare only the low end address.
    mov a,c
    add a
    add c
    add l
    sta shift_end + 1
shift_page:
    mvi b,0
shift_loop:
    jmp shift_mask_row
shift_mask_row:
    mov a,m
    cma
    mov c,a
    ldax b
.if ROTATE_TABLES
shift_mask_bits:
    ani 0
.endif
.if !ROTATE_TABLES
    ora a
.endif
    jz shift_empty
    cma
    sta shift_keep_lo + 1
    sta shift_keep_hi + 1
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_mask_color_lo:
    ani 0
.endif
    mov c,a
    ldax d
shift_keep_lo:
    ani 0
    ora c
    stax d
    mov a,e
    xri 40h
    mov e,a
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_mask_color_hi:
    ani 0
.endif
    mov c,a
    ldax d
shift_keep_hi:
    ani 0
    ora c
    stax d
    mov a,e
    xri 40h
    mov e,a
    jmp shift_next
shift_empty:
    inx h
    inx h
shift_next:
    inx h
    inr e
    mov a,l
shift_end:
    cpi 0
    jnz shift_loop
    pop h
    jmp overlay_pose

; No guard here and no spill written yet: the first half owns the strip.
shift_copy_row:
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_copy_lo:
    ani 0
.endif
    stax d
    mov a,e
    xri 40h
    mov e,a
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_copy_hi:
    ani 0
.endif
    stax d
    mov a,e
    xri 40h
    mov e,a
    jmp shift_next

; In a guard-free column the two strip halves have disjoint bits.
shift_or_row:
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_or_lo:
    ani 0
.endif
    mov c,a
    ldax d
    ora c
    stax d
    mov a,e
    xri 40h
    mov e,a
    inx h
    mov c,m
    ldax b
.if ROTATE_TABLES
shift_or_hi:
    ani 0
.endif
    mov c,a
    ldax d
    ora c
    stax d
    mov a,e
    xri 40h
    mov e,a
    jmp shift_next

.if ROTATE_TABLES
shift_masks: .db 7fh,3fh,1fh,0fh,07h,03h,01h
.endif
.endif
.endif
.if PAIRED_COLUMNS
; HL and DE walk the main and spill sources. Patch the destination to
; keep both source pointers live across the two planes.
    mov a,e
    sta pair_target + 1
    add c
    sta pair_end + 1
    mov a,d
    sta pair_target + 2
    mov c,m
    inx h
    mov b,m
    inx h
    mov e,m
    inx h
    mov d,m
    inx h
    push h
    mov h,b
    mov l,c
pair_row:
    ldax d
    inx d
.if WORLD
    ; main XOR ((spill XOR main) AND mask) selects the incoming bits.
    xra m
pair_bits_lo:
    ani 0
    xra m
    inx h
pair_rotate_lo:
    .db 0,0,0,0
.endif
.if !WORLD
    mov c,a
pair_spill_lo:
    mvi b,0
    ldax b
    mov c,m
    inx h
pair_main_lo:
    mvi b,0
    ; Read the main fragment without losing the spill accumulator.
    push psw
    ldax b
    mov c,a
    pop psw
    ora c
.endif
.if WORLD
    mov b,a                 ; inline rotations leave B free for the low plane
.endif
.if !WORLD
    sta pair_lo + 1
.endif
    ldax d
    inx d
.if WORLD
    xra m
pair_bits_hi:
    ani 0
    xra m
    inx h
pair_rotate_hi:
    .db 0,0,0,0
.endif
.if !WORLD
    mov c,a
pair_spill_hi:
    mvi b,0
    ldax b
    mov c,m
    inx h
pair_main_hi:
    mvi b,0
    push psw
    ldax b
    mov c,a
    pop psw
    ora c
.endif
    mov c,a
    push h
pair_target:
    lxi h,0
.if WORLD
    mov a,b
.endif
.if !WORLD
pair_lo:
    mvi a,0
.endif
.if !WALK_PROBE || WORLD
pair_write:
    jmp pair_copy
pair_mask:
.if !WORLD
    mov b,a
.endif
    ora c
    cma
    push psw
    ana m
    ora b
    mov m,a
    mov a,l
.if WALK_PROBE
    xri 80h
.endif
.if !WALK_PROBE
    xri 40h
.endif
    mov l,a
    pop psw
    ana m
    ora c
    mov m,a
    jmp pair_advance
.endif
pair_copy:
    mov m,a
    mov a,l
.if WALK_PROBE
    xri 80h
.endif
.if !WALK_PROBE
    xri 40h
.endif
    mov l,a
    mov m,c
pair_advance:
    mov a,l
.if WALK_PROBE
    xri 80h
.endif
.if !WALK_PROBE
    xri 40h
.endif
    inr a
    sta pair_target + 1
    pop h
pair_end:
    cpi 0
    jnz pair_row
    pop h
    jmp overlay_pose
.endif
skip_strip:
    inx h
    inx h
.if PAIRED_COLUMNS
    inx h
    inx h
.endif
    jmp overlay_pose

; Build one four-byte-group interval per affected column, for both planes.
; The old and new bounds are separate because Shift can replace a prepared pose.
; A queued band change has world_clear_previous erase the displayed pose at
; its saved band in this same commit; its rows belong to the old base and must
; not be unioned through the new one, or the interval wraps past the 8-bit
; VRAM row.
build_copy_spans:
    lxi h,copy_spans
    shld span_tail
    lxi h,dirty_previous
    lxi d,dirty_now
.if WORLD
    lda world_erase_pending
    ora a
    jz span_have_previous
    mov h,d
    mov l,e
span_have_previous:
.endif
    mvi b,0
span_column:
    ldax d
    cmp m
    jc span_start
    mov a,m
span_start:
    ani 0fch
    mov c,a
    inx d
    inx h
    ldax d
    cmp m
    jnc span_end
    mov a,m
span_end:
    inx d
    inx h
    sub c
    jc span_next
    jz span_next
    adi 3
    ani 0fch
    rrc
    rrc
    push h
    push d
    push b
    mov d,a
    lhld span_tail
    call emit_span
    shld span_tail
    pop b
    pop d
    pop h
span_next:
    inr b
    mov a,b
    cpi column_count
    jc span_column
    lhld span_tail
    mvi m,0
    ret

emit_span:
    mov m,d
    inx h
    mov a,c
.if WORLD
    lda world_band_base
    add c
.endif
.if !WORLD
    adi 255 - last_dirty_row
.endif
    mov m,a
    inx h
    mov a,b
    adi 0c0h + first_column
    mov m,a
    inx h
    mov a,b
.if WALK_PROBE
    mov a,c
    mov m,a
    inx h
    mov a,b
    adi scratch / 256
    mov m,a
    inx h
.endif
.if !WALK_PROBE
    rrc
    mov e,a
    ani 80h
    ora c
    mov m,a
    inx h
    mov a,e
    ani 7
    adi scratch / 256
    mov m,a
    inx h
.endif
    mov m,d
    inx h
    mov a,c
.if WORLD
    lda world_band_base
    add c
.endif
.if !WORLD
    adi 255 - last_dirty_row
.endif
    mov m,a
    inx h
    mov a,b
    adi 0e0h + first_column
    mov m,a
    inx h
.if WALK_PROBE
    mov a,c
    ori 80h
    mov m,a
    inx h
    mov a,b
    adi scratch / 256
    mov m,a
    inx h
.endif
.if !WALK_PROBE
    mov a,e
    ani 80h
    ora c
    ori 40h
    mov m,a
    inx h
    mov a,e
    ani 7
    adi scratch / 256
    mov m,a
    inx h
.endif
    ret

; Room jamb: suppress both actor planes in column 16 through row 160.
mask_jamb:
    lxi h,jamb
    mvi b,160 - actor_top + 1
    xra a
jamb_row:
    mov m,a
    inr l
    dcr b
    jnz jamb_row
    lxi h,jamb + 64
    mvi b,160 - actor_top + 1
jamb_other_plane:
    mov m,a
    inr l
    dcr b
    jnz jamb_other_plane
    ret

; Commit command: 4-byte group count, VRAM destination, scratch source.
copy_pose:
    mov a,m
    inx h
    ora a
    rz
    mov b,a
    mov e,m
    inx h
    mov d,m
    inx h
    mov c,m
    inx h
    mov a,m
    inx h
    push h
    mov h,a
    mov l,c
    xchg
copy_group:
    ldax d
    mov m,a
    inx d
    inr l
    ldax d
    mov m,a
    inx d
    inr l
    ldax d
    mov m,a
    inx d
    inr l
    ldax d
    mov m,a
    inx d
    inr l
    dcr b
    jnz copy_group
    pop h
    jmp copy_pose


.if SCENE_GATE
gate_step:
.if !active_gate
    cpi 16
    rc
    cma
    adi 32
.endif
    ret

.if active_gate
; Sample settled actor positions once per committed pose, not each prepare:
; keyboard input can discard and recompose a pending pose.
plan_gate:
    lxi h,gate_phase
    lxi d,gate_plate_ranges
.if GATE_COUNT == 2
    call plan_one_gate
    lxi h,gate2_phase
    lxi d,gate2_plate_ranges
.endif
plan_one_gate:
    push h
    push d
    mvi b,0
    lda prince_health
    ora a
    jz gate_check_guard
    lda placement_dx
    adi prince_stance_x
    xchg
    call gate_plate_at_x
    mov b,a
gate_check_guard:
    pop h
    lda guard_health
    ora a
    jz gate_choose_action
    lda guard_placement_dx
    adi guard_stance_x
    ; HL already points to this gate's plate table.
    call gate_plate_at_x
    cmp b
    jc gate_choose_action
    mov b,a
gate_choose_action:
    ; HL points to three consecutive bytes: committed phase, next, hold.
    pop h
    mov a,b
    cpi 2
    jz gate_fast_close
    ora a
    jz gate_countdown
    mvi a,11             ; hold open for about one second after release
    inx h
    inx h
    mov m,a
    dcx h
    dcx h
gate_countdown:
    inx h
    inx h
    mov a,m
    dcx h
    dcx h
    cpi 255
    jz gate_fast_close
    ora a
    jz gate_lower
    mov a,m
    cpi 15
    jc gate_raise
    inx h
    inx h
    dcr m
    dcx h
    dcx h
    mvi a,15
    jmp gate_store_next
gate_raise:
    inr a
    jmp gate_store_next
gate_lower:
    mov a,m
    ora a
    jz gate_store_next
    dcr a
    jmp gate_store_next
gate_fast_close:
    mov a,m
    sui 3
    jc gate_closed
    mvi c,255
    jnz gate_store_fast
gate_closed:
    xra a
    mov c,a
gate_store_fast:
    inx h
    inx h
    mov m,c
    dcx h
    dcx h
gate_store_next:
    inx h
    mov m,a
    ret

gate_plate_at_x:
    mov c,a
gate_plate_scan:
    mov a,m
    ora a
    rz
    mov a,c
    cmp m
    inx h
    jc gate_plate_skip
    cmp m
    jc gate_plate_found
    jz gate_plate_found
gate_plate_skip:
    inx h
    inx h
    jmp gate_plate_scan
gate_plate_found:
    inx h
    mov a,m
    ret
.endif
; Prepare the next gate mask in RAM without advancing the visible phase.
prepare_gate:
.if active_gate
    lda gate_next
.endif
.if !active_gate
    lda gate_phase
    inr a
    ani 31
    call gate_step
.endif
    call gate_art_at_phase
    shld gate_frame
.if gate_column >= first_column && gate_column + 3 <= first_column + column_count
    xchg
    lxi h,gate_left
    call gate_mask_strip
    lxi h,gate_left + 128
    call gate_mask_strip
    lxi h,gate_left + 256
.endif
    ret

gate_art_at_phase:
    lxi h,gate_art
    ora a
    rz
    mov b,a
    lxi d,gate_height * 3
gate_advance:
    dad d
    dcr b
    jnz gate_advance
    ret

.if gate_column >= first_column && gate_column + 3 <= first_column + column_count
gate_mask_strip:
    mvi c,gate_bottom - actor_top + 1
gate_mask_row:
    ldax d
    ora a
    jz gate_mask_next
    cma
    mov b,a
    ana m
    mov m,a
    mov a,l
    xri 40h
    mov l,a
    mov a,b
    ana m
    mov m,a
    mov a,l
    xri 40h
    mov l,a
gate_mask_next:
    inx d
    inr l
    dcr c
    jnz gate_mask_row
    lxi h,gate_height - (gate_bottom - actor_top + 1)
    dad d
    xchg
    ret
.endif

.macro GATE_COPY_ROW()
    mov a,m
    stax d
    inx h
    inr e
.endmacro

gate_background_update:
    lhld gate_frame
    mvi d,80h + gate_column
.if GATE_COUNT == 2
    jmp gate_background_copy

gate2_background_update:
.if active_gate
    lda gate2_next
    lxi h,gate2_phase
    cmp m
    rz
.endif
.if !active_gate
    ; Charge every profile for the worst second-gate lookup and copy.
    mvi a,15
.endif
    call gate_art_at_phase
    mvi d,80h + GATE2_COLUMN
.if active_gate
    call gate_background_copy
    lda gate2_next
    sta gate2_phase
    ret
.endif
.endif
gate_background_copy:
    mvi c,3
gate_background_column:
    mvi e,255 - gate_bottom
    ; 62 rows: copy the first two, then ten per loop iteration.
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    mvi b,(gate_height - 2) / 10
gate_background_row:
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    GATE_COPY_ROW()
    dcr b
    jnz gate_background_row
    inr d
    dcr c
    jnz gate_background_column
    ret
.endif

.if WORLD && PROFILE == 0
white_palette:
    .db 255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255
.endif
palette:
    ; Hardware index bits 3..0 are 8000, A000, C000, E000.
    ; Recesses, highlights and masonry; actor colors take priority.
.if WALK_PROBE
    ; DOS room tones live in indices 4/8/12: 0xa4 light stone, 0x49 dark
    ; mortar, 0x9a blue-grey side. Every 4-entry group repeats the actor
    ; colors 65h/0ffh/0a7h, so sprites stay readable over any stone tone.
    .db 0,65h,0ffh,0a7h,0a4h,65h,0ffh,0a7h,49h,65h,0ffh,0a7h,9ah,65h,0ffh,0a7h
.endif
.if !WALK_PROBE
    .db 0,52h,0ffh,0a7h,9ah,52h,0ffh,0a7h,51h,52h,0ffh,0a7h,0a4h,52h,0ffh,0a7h
.endif
cursor: .dw 0
.if active_gate
gate_phase: .db GATE_INITIAL
gate_next: .db GATE_INITIAL
gate_hold: .db 0
.if GATE_COUNT == 2
gate2_phase: .db 255
gate2_next: .db GATE2_INITIAL
gate2_hold: .db 0
.endif
.endif
.if !active_gate
gate_phase: .db 0
.endif
gate_frame: .dw 0
remainder: .db 0
retraces: .db 0
combat_pending: .db 0
.if GUARD_DRILL
guard_idle: .db 0
prince_health: .db 3
guard_health: .db 3
health_dirty: .db 1
.if PROFILE == 0
prince_recoil_limit: .db 255
guard_recoil_limit: .db 0
.endif
.endif
guard_placement_dx: .db GUARD_DX
placement_dx: .db SCENE_DX
placement_dy: .db SCENE_DY
.if WALK_PROBE
walk_room: .dw walk_start_room
walk_reveal: .db 0
walk_direction: .db 4
walk_held: .db 0
.if WORLD
world_raw_keys: .db 0
.endif
walk_next: .dw 0
walk_jump: .db 0
walk_restart: .db 0
walk_air: .db 0
walk_test_x: .db 0
walk_jump_end: .dw 0
.if !WORLD
; Decoded 32×128 foreground mask, one 128-byte row block per screen byte
; column. It reuses the room RLE staging buffer after draw_background has
; consumed it, so coverage costs no extra RAM; clipping only reads it.
walk_coverage = walk_background_buffer
cov_dest: .dw 0
cov_col_index: .db 0
clip_rows_left: .db 0
.endif
.endif
actor_column: .db 0
actor_baseline: .db 0
.if !PHASE_CACHE
actor_phase: .db 0
guard_first: .db 0
guard_end: .db 0
.endif
span_tail: .dw 0
; Three pairs of bounds per column fit in one page. Keep WORLD mask page-aligned.
dirty_now = scratch - 256
dirty_previous = dirty_now + column_count * 2
copy_spans = dirty_previous + column_count * 2
.include "../build/scene.inc"
.if !WALK_PROBE
background:
    .incbin "../build/background.bin"
.endif
.if SCENE_GATE
gate_art:
    .incbin "../build/gate.bin"
.endif
.if WORLD
    .include "world_gate_mask.inc"
.endif
.if PHASE_CACHE
; Stream only the windows occupied by phase slots.
load_phase_cache:
    mvi a,ASSET_CYLINDER
    call fdd_begin
    mvi a,0e0h
    sta load_bank
    out 10h
    lxi h,8000h
load_sector:
    call fdd_read
    mov a,h
    ora a
    jnz load_next_sector
    lda load_bank
    inr a
    cpi 0e0h + preload_banks
    jz load_finished
    sta load_bank
    out 10h
    mvi h,80h
load_next_sector:
    call fdd_next
    jmp load_sector
load_finished:
    xra a
    out 10h
    ret
load_bank: .db 0
.endif
.if WORLD
    .include "world_seam.inc"
    .include "world_patches_early.inc"
.endif
.if !WORLD && (!PHASE_CACHE || HYBRID_STRIKE || WALK_PROBE)
    .include "../build/shift.inc"
.endif

.if PHASE_CACHE
    .include "fdd.inc"
.endif
.if WORLD
    .include "world_motion.inc"
    .include "world_objects.inc"
.endif
program_end:
.if WORLD
    ; Linked for resident call targets, split onto room cylinders by the build.
    .include "../build/room_code.inc"
.endif
