---
name: vector-toolchain
description: "Build and launch Vector-06C 8080 programs with local v6asm and v6emul; diagnose listings, ROM entry and FDD boot."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:25:54.672Z
  updated: 2026-12-19T11:25:54.672Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Vector-06C build and launch

1. Identify the project build entry and target (ROM, raw boot disk or OS program). Keep the project's generated includes, defines and order. Record `type -a v6asm v6emul`, `v6asm -v`, `v6emul --version`, `sha256sum` of inputs and outputs. On this Arch host `/usr/bin/v6asm` reported `2026.12.06-4f1f333`, `/usr/bin/v6emul` `1.1.0.r0.g5db448a`. Package dates can differ from binary versions. Recheck `--help` on drift.
2. For a standalone probe, use a fresh directory, not the tracked output. Smoke test:

```sh
d=$(mktemp -d)
printf '.org 0100h\nstart: mvi a,VALUE\n       inr a\n       hlt\n' > "$d/check.asm"
v6asm -c i8080 -l -D VALUE=41 -o "$d/check.rom" "$d/check.asm"
xvfb-run -a v6emul -rom "$d/check.rom" -load-addr 100 --halt-exit -run-frames 2 --dump-cpu
```

Expect `3E 29 3C 76` and A=2Ah. `-load-addr` is hex. `.org` and actual loader must agree. HLT termination is for this probe only, not interrupt-paced software. `-I` supplies extra include/asset directories. Inspect the matching `.lst`: standalone labels can have blank addresses and a `+` can hide more emitted bytes. Never count displayed bytes to size a region. Use `-g` for companion debug ELF where supported. Check `/usr/share/doc/v6asm-git/{syntax,directives,listing,debug-metadata}.md` before guessing directives.
3. For a boot disk use `xvfb-run -a v6emul -boot-rom /usr/share/v6emul/boot/boots.bin -fdd disk.fdd --fdd-autoboot -run-frames 140 --dump-cpu` on a copy. This only tests initial boot; use the loader's actual transfer/restart sequence and a visible milestone for success. `boot.bin` and `boots.bin` are distinct; record the hash. Do not mix direct ROM and FDD entry. For IPC see `vector-emulator-debug`.
4. On failure check architecture, origin, exact generated inputs, stale listing, and boot path in that order. Remove only your scratch files after retaining results. Pinned upstream: https://github.com/parallelno/v6asm/tree/4f1f333 and https://github.com/parallelno/v6emul/tree/5db448a .
