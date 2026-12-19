# Prince of Persia for Vector-06C

## Tickets and pull requests

1. **Scope.** Read the GitHub issue and its linked requirements. Define one observable change and its acceptance criterion. Split outcomes that can be verified and merged independently into smaller tickets with explicit dependencies.
2. **Queue.** Run unblocked, independent tickets in parallel, each on its own branch and worktree from current `origin/main`. Agree on ownership or add a dependency when tickets touch the same execution path, shared data, or ROM budget. Keep the shared checkout on its current branch.
3. **Evidence.** Reproduce the reported defect before changing code. Build the playable disk after the fix and run the reproduction and affected regressions. For rendering or performance changes, include visible frames and comparable measurements. The build's ROM budget check must pass.
4. **Integration.** One ticket, one branch, one PR into `main`. The PR closes only its own ticket and records the scenario, result, limitations, and verification commands. If `main` moves, rerun affected checks against the combined result. Keep layout changes separate from gameplay changes.
5. **Automatic acceptance.** When the ticket is complete, its acceptance evidence and verification commands are recorded, and the build, required checks and tests pass on the PR's current head, accept and merge the PR automatically without waiting for separate human approval. Do not merge on failing checks or incomplete scope. Use a merge method the repository allows (squash or rebase; merge commits are disabled).
6. **After each merge.** Fetch `origin/main`. If the shared checkout is clean and on `main`, fast-forward it and verify that both tips match. Report any blocker without switching branches or discarding changes.
7. **Cleanup before handoff or the next ticket.** Confirm the merged PR head matches your task branch. Remove your temporary files, then remove only your clean task worktree with `git worktree remove` from outside it. Verify its absence with `git worktree list` and retire the merged task branch. Preserve dirty, locked or unrelated worktrees; report any leftover task path and why it remains.

## Build and artifacts

- See [README.md](README.md) for commands and layout. Use `apple2/` as the behavioral reference; make port changes outside it.
- `build/` holds generated intermediates. If a change affects the playable disk, update the tracked `prince.fdd` from the verified build before merging its PR.
- GitHub Issues tracks the queue, dependencies, and acceptance results. Keep local captures, indexes, and private notes out of commits and issue text.

## Project skills

- **Gameplay bug, input, collision, animation, or visual regression:** open [Vector emulator reproduction](docs/agent-skills/vector-emulator-repro/SKILL.md).
- **ROM, EDD, FDD, or rendering cadence:** open [Vector budget check](docs/agent-skills/vector-budget-check/SKILL.md).
- **Editable PNGs, palette indices, or foreground masks:** open [Vector graphics pipeline](docs/agent-skills/vector-graphics-pipeline/SKILL.md).
- **Assembler, listing, ROM or disk startup:** [Toolchain](docs/agent-skills/vector-toolchain/SKILL.md).
- **IPC, breakpoints, input replay or frame capture:** [Emulator debugging](docs/agent-skills/vector-emulator-debug/SKILL.md).
- **Instruction selection, flags or hot loops:** [8080 optimization](docs/agent-skills/vector-8080-optimization/SKILL.md).
- **Address mapping, stack or EDD windows:** [Memory](docs/agent-skills/vector-memory/SKILL.md).
- **Cycles, input latency or visible deadlines:** [Performance](docs/agent-skills/vector-performance/SKILL.md).
- **Bitplanes, raster timing or compositing:** [Rendering](docs/agent-skills/vector-rendering/SKILL.md).
- **Disk layout, overlays or compression:** [FDD](docs/agent-skills/vector-fdd/SKILL.md).
- **VI53 effects or AY music:** [Audio](docs/agent-skills/vector-audio/SKILL.md).
