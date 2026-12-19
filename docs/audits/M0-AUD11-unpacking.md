# M0-AUD11 — LZU5 on the room load path

[#45](https://github.com/top4ek/prince-vector06c/issues/45) · [STOR-07](../specifications/storage.md) · [host groups](M0-AUD10-packed-groups.md) · [baseline](M0-AUD13-blackout.md)

**Reject double compression for interactive room entry.** Even with decoder installation free, room 5 saves three sectors but adds 158 black retraces. Room 16 saves none and adds 144. Neither meets the no-regression pause criterion. This does not decide preload compression or change the disk format.

## Matched disk jumps

Room 5 is the largest transfer; room 16 has the common six-sector transfer and largest art payload. First entry follows a fresh boot and a staged source load. Repeat reloads the source in the same process, then crosses again. Neither caches the destination. Both passes gave identical cycle differences at 59,904 cycles/retrace. Read includes seek and staging; unpack includes argument setup and E3 selection. Packed paths spend another 76 cycles jumping back, unmapping and returning to the drawing path. The original background RLE and coverage decode still run.

| Route / format | Art + overlay bytes | Sectors | Read cc | Art unpack cc | Overlay unpack cc | Stage to first world_input cc | Black retraces |
|---|---:|---:|---:|---:|---:|---:|---:|
| 21→5 raw | 4967 + 3591 | 9 | 851092 | 0 | 0 | 2912384 | 49 |
| 21→5 packed | 4157 + 582 | 6 | 567400 | 7757356 | 1988044 | 12377216 | 207 |
| 22→16 raw | 5053 + 693 | 6 | 567580 | 0 | 0 | 2626172 | 44 |
| 22→16 packed | 4110 + 273 | 6 | 567400 | 7992256 | 643552 | 11252348 | 188 |

Frames relative to Right down: inclusive solid-black interval → first nonblank destination, also the first post-reveal `world_input` call (not a guarantee that the jump is cancellable).

| Route | Raw first | Packed first | Raw repeat | Packed repeat | First destination pixel SHA-256 prefix, all four |
|---|---|---|---|---|---|
| 21→5 | 26–74 → 75 | 26–232 → 233 | 27–75 → 76 | 27–233 → 234 | `132467417d9f` |
| 22→16 | 22–65 → 66 | 22–209 → 210 | 24–67 → 68 | 24–211 → 212 | `370548566f9d` |

## Reproduce the instrumented measurement

1. On `5b04e43` follow the baseline build, boot, versions, hashes and Right+Up edges. Use `mkdir -p build && touch build/shift.inc && python -m tools.build`. Use a separate disk copy per route and format. Extract the two original streams from cylinder 22 or 33, offsets 0 and 5120 within the cylinder, lengths above. Run `wine lzu5.exe INPUT OUTPUT` separately per stream using the host audit executable. Replace only the target cylinder with the packed streams each zero-padded to 5120 bytes. Read just the first six sectors together.
2. Assemble the host audit's forward `lzu5.asm` (source SHA-256 `0a2d69cc28dc86ca5b8a6b22ba18c6d40596e53718264d9c150f7b227ef091df`) with `v6asm -c i8080 -l -o forward.rom forward.asm`. Select forward branches, use `equ`, `100h` for `$100`, and a label after `inr l` for `$+4`. Set origin 3D00h, probabilities 3F00h. Append this adapter (combined SHA-256 `3841565c2d2cfb5f44ec49b96a84d89662c093d71a85ebc26f4596769304d5ef`):

```asm
 lxi h,4000h
 lxi d,5f00h
 call delzu5
 mvi a,0e3h
 out 10h
 lxi h,5400h
 lxi d,0ef00h
 call delzu5
 jmp 321ch
```

3. Use `xvfb-run -a python -m tools.profile_world` as the driver template, not an unmodified benchmark. Stage source 21 or 22, row 0, x=235, direction 4. For packed runs only, set destination record byte +6 to 6 and replace 31FCh with `21 00 40 CD 23 32 C3 18 3E`. At the first frame stop after 31E2h, during disk I/O, install the adapter and decoder via IPC command 42 at 3D00h. This borrows the obsolete coverage mask before its next clear: 280 B writable decoder, 25 B adapter, 51 B probabilities and 6144 B sector input at 4000h–57FFh. Allow 12 stack bytes for three nested calls and three pushes. Output goes directly to 5F00h and E3:EF00h. No permanent resident placement or installation cost was measured.
4. Use the Lua observer's `GetCC()` at 31E2, 3E18, 3E21, 3E2E, `draw_background`, `reveal_walk_room` and 2C60 hex. Raw read ends at `draw_background`; packed read ends at 3E18. Sample borderless pixels each retrace through input. During background draw compare both output ranges (IPC 93, global 5F00 and 4EF00 hex) against original unpadded disk bytes; all eight pairs matched. Check `walk_room`, restore 31FC–3204, advance 100 frames, then `restart_at` the same source and replay. No production code, controller speed or EDD configuration changes are required.
