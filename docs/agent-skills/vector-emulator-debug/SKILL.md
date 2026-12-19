---
name: vector-emulator-debug
description: "Drive local Vector-06C v6emul IPC: deterministic keys, registers, mapped memory, breakpoints, frames and cycle traces."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:25:54.671Z
  updated: 2026-12-19T11:25:54.671Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# v6emul IPC

Use the existing project driver first. Pin binary and protocol together: https://github.com/parallelno/v6emul/blob/5db448a/docs/ipc-protocol.md . Verify command numbers against the tested revision when upgrading.

1. Launch the matching media via `vector-toolchain` with `--serve -tcp-port PORT`. Use one free loopback port and isolated working directory/media per session. Under X11 use `xvfb-run -a` around the driver. Connect to 127.0.0.1 with a deadline, checking child exit; the default 9876 is not safe for concurrent jobs. Only stop a process you started.
2. Send a little-endian uint32 byte count followed by MessagePack `{cmd: integer, data: map}`. Read exactly four bytes and then the full declared reply, with timeout and EOF checks. Check `ok` before consuming `data`. Stop (2) before inspection; 6 RESTART disables boot ROM and is not cold reset. For a disk, wait for the loader milestone before switching to RAM.
3. Step one instruction (7) or one frame (8); 9 ignores breakpoints. For bounded replay use 50 `{maxFrames:N,maxCycles:0,haltExit:false}` with N positive. Record 11 registers including PC, SP and cc; 10 gets cc only, 19 raster and frameNum. Use successive readings in the same reset epoch. Key 47 `{scancode:S,action:1}` down, advance by the requested duration, then action 0 up. Record every edge, including releases on failure. Do not substitute state writes for input.
4. Command 93 `{addr:G,len:N}` reads **global** bytes, not necessarily what the CPU sees. Capture 20 mapping and translate ordinary RAM with 22 `{addr:A}` first; split spans at mapping boundaries. Stack mapping and boot ROM require separate interpretation. See `vector-memory`.
5. For a debugger stop: attach 51 `{data:true}`, inspect 67 before adding 60 (replaces the same address). Schema 1 needs addr, memPages, status ACTIVE, autoDelete, operand, condition, value, counter and comment. Restrict pages to intended code. Record 95 stop sequence, RUN (1), require a newer matching stop before attributing a hit. Watchpoints use 69 with their own schema. Restore only your changes. Never use delete-all on a shared session.
6. Use -3 GET_FRAME for MessagePack width, height and binary pixels. Check size against actual dimensions and confirm channels against known colors. -4 GET_FRAME_RAW is a distinct v2 binary envelope; never decode as a normal reply. Save the frames bracketing the event and distinguish state change from visible change. Exit (4), reap the child and clean up even on failure. Report media hash, actual input, expected vs observed transition, first divergent frame and any unverified paths.
