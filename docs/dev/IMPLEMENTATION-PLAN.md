# rigwarden: Implementation plan

> **The order in which rigwarden is built.** This is a *temporary* document: it is archived to
> `archive/` when 1.0.0 ships. It defines milestones, iterations and their contents by ID.
> Acceptance criteria are in [`REQUIREMENTS.md`](REQUIREMENTS.md); the design is in
> [`DESIGN.md`](DESIGN.md).
>
> **Status is not tracked here.** Progress, dates and assignments live only in GitHub (issues,
> milestones and the Project). This file changes only when the *plan* changes.

## 1. Approach
- **One-week iterations.** Iterations are numbered here; their calendar dates live in the
  GitHub Project's Iteration field.
- **Milestones are releases.** Each milestone ends with a tagged pre-1.0 release (`v0.N.0`) that
  is usable for something, so progress is real and testable at every step.
- **Safety and foundations first, polish last.** The listen-only state is built and hardware-tested
  before any unattended feature depends on it.
- **Spikes early.** Each assumption in DESIGN §18 (V1–V10) gets a short time-boxed spike, scheduled
  before the work that depends on it. A spike's result updates `DESIGN.md` (and `DECISIONS.md` if
  a decision changes).
- **Fault log.** Every fault met during development is written up in `docs/TROUBLESHOOTING.md`
  when it's solved (F-32). This seeds the troubleshooting guide with real faults.

## 2. Definition of done
A piece of work is done when:
1. its acceptance criteria in `REQUIREMENTS.md` pass (CI for automated ones; the hardware ones
   are run on the reference radio when the milestone closes);
2. `uv run tools/dev.py check` passes, including the coverage gates (new safety-critical modules
   are registered in `pyproject.toml`);
3. user docs are updated (`SETUP.md` / `OPERATING.md` / `TROUBLESHOOTING.md` as relevant) and
   `DESIGN.md` reflects what was actually built;
4. `CHANGELOG.md` has an entry under *Unreleased* for user-visible changes.

## 3. Milestones

| Milestone | Iterations | Theme | Usable for |
|---|---|---|---|
| **v0.1.0** | 1–2 | Foundation | Developers: CLI skeleton, data files, docs search |
| **v0.2.0** | 3–5 | Setup and undo | Installing and fully removing the system integration |
| **v0.3.0** | 6–7 | Radio control | **Attended operation**: check, status, tune, modes |
| **v0.4.0** | 8–9 | Location and time | Grid and clock management, offline |
| **v0.5.0** | 10–11 | Listen-only | The safety foundation, hardware-verified |
| **v0.6.0** | 12–14 | Watch and decode | **Unattended watches** with FT8/FT4/WSPR decoding |
| **v0.7.0** | 15–16 | Intel, notifications, replay, diagnostics | Reviewing collected traffic; fault diagnosis |
| **v0.8.0** | 17–18 | Docs and lifecycle | Binder, updates, migrations, complete docs |
| **v1.0.0** | 19–20 | Release | Stable release after the full release checklist and an offline drill |
| *Later* | — | — | F-33 widget, F-34 optional applications, F-35 docs site |

---

### v0.1.0: Foundation (iterations 1–2)
**Goal:** a solid skeleton everything else plugs into, and the hardware facts the design needs.

| Iteration | Work |
|---|---|
| 1 | **F-01** CLI framework: `commands/` layout, error type with troubleshooting references, exit codes, logging. Core plumbing: `paths`, `clock`, `system.Runner` + `FakeRunner`, `FakeRigctld` test server. **Spike (hardware):** V5 (Hamlib model, CI-V address, baud), V3 (input-only audio profile, replug behaviour), V10 (DE19 USB topology). |
| 2 | **F-02** data files: `store`, `schemas`, validation messages, `templates/`. **F-03** radio profiles with the X5105 + DE19 profile from the spike. **F-30** `docs`, `docs open`, `docs search`. Skeletons of `docs/SETUP.md`, `OPERATING.md`, `TROUBLESHOOTING.md` (**F-32** begins). |

**Exit:** F-01, F-02, F-03, F-30 acceptance criteria pass; spike results recorded in DESIGN §18.

### v0.2.0: Setup and undo (iterations 3–5)
**Goal:** install and completely remove the system integration, on every supported distro.

| Iteration | Work |
|---|---|
| 3 | **F-06** setup engine: manifest, `file`/`line`/`service`/`symlink`/`reload` actions, baseline, setup log, `--dry-run` diffs, sudo handling, launcher shim. **F-08** undo. |
| 4 | **F-05** `setup identify`. **F-07** system integration: udev rule, rigctld unit, WirePlumber rule, replay source, chrony drop-in (**spike V9**: chrony includes per distro), gpsd. |
| 5 | **F-09** dependency installation: `deps.json` for Arch, Debian and Fedora families, AUR helper support, upstream binaries with checksums and cache, `setup --deps-only` used by CI. First VM test of `setup → undo` on all three families. |

**Exit:** F-05–F-09 criteria pass, including the byte-for-byte undo test on VMs and the [HW]
F-07 checks.

### v0.3.0: Radio control (iterations 6–7)
**Goal:** attended operation through rigwarden.

| Iteration | Work |
|---|---|
| 6 | `rig.py` client (`RigReader`/`RigTuner`/`RigOperator`) against `FakeRigctld`. **F-13** `tune`, `freqs`. **F-15** `status` and `status --json` v1. **F-14** `check` (radio, rigctld, audio, default device, clock, location, profile rows; `--quick`). |
| 7 | **F-04** `apps.json` for the core applications and their `SETUP.md` checklists. **F-16** `mode` / `mode off` with lock and idle inhibit. **F-11** `backup` / `restore`. |

**Exit:** F-04, F-11, F-13–F-16 criteria pass, [HW] ones on the reference radio.

### v0.4.0: Location and time (iterations 8–9)
| Iteration | Work |
|---|---|
| 8 | `maidenhead.py`. **F-26** `grid` with gpsd, internet (**spike V7**: provider terms and format) and manual sources. |
| 9 | **F-28** `time`. **F-27** Meshtastic extra (`setup --with meshtastic`) with **spike V2** on the Heltec V4 and RAK WisBlock. |

**Exit:** F-26–F-28 criteria pass.

### v0.5.0: Listen-only (iterations 10–11)
**Goal:** the safety foundation, proven on hardware before anything depends on it.

| Iteration | Work |
|---|---|
| 10 | `audio.py` profile switching and node checks. **F-17** `listen_only.py` state machine and `listen-only on/off/status`; unit tests for every transition and failure (100% branch). |
| 11 | The full [HW] listen-only safety suite (F-17, DESIGN §10.3 H1–H6) on the reference radio; fixes; `check` and `status` integration. |

**Exit:** every F-17 criterion passes on hardware. **No later milestone starts until this one is
closed.**

### v0.6.0: Watch and decode (iterations 12–14)
| Iteration | Work |
|---|---|
| 12 | **Spike V8** (`pw-record` raw streaming). **F-19** recorder: FLAC segments with configurable length and UTC alignment. **F-18** scheduling: timer, `watch tick`, slot lifecycle, skip rules, `mode` takeover. |
| 13 | **F-20** live FT8/FT4/WSPR decoding with reference fixtures. **Spike V1** (JS8 command-line decoding). **F-21** deferred decoding. |
| 14 | **F-23** retention (`recordings` commands). **F-10** `deps verify` / `deps list` / drift (uses the decoders and fixtures). **Spike V6** (headless PipeWire in CI containers). |

**Exit:** F-10, F-18–F-21, F-23 criteria pass, including a live [HW] FT8 watch.

### v0.7.0: Intel, notifications, replay and diagnostics (iterations 15–16)
| Iteration | Work |
|---|---|
| 15 | **F-24** intel collection, digest and browsing. **F-25** notifications. |
| 16 | **F-22** replay decoding (**spike V4**: stream re-targeting). **F-29** `diag` with redacted summary. |

**Exit:** F-22, F-24, F-25, F-29 criteria pass.

### v0.8.0: Documentation and lifecycle (iterations 17–18)
| Iteration | Work |
|---|---|
| 17 | **F-31** `docs binder`. **F-12** `update` and migrations. Remaining `check` rows (dependencies, storage, setup drift). |
| 18 | **F-32** completion pass: user-facing `README.md`, `SETUP.md`, `OPERATING.md`, `TROUBLESHOOTING.md` reviewed end to end against the built system. |

**Exit:** F-12, F-14, F-31, F-32 criteria pass.

### v1.0.0: Release (iterations 19–20)
| Iteration | Work |
|---|---|
| 19 | Release candidate: VM `setup → check → undo` on Arch, Fedora and Debian/Ubuntu; full hardware test suite; tested-with versions in `deps.json`; bug fixes. |
| 20 | Offline drill (REQUIREMENTS §7); fix the gaps it finds; print the binder; release 1.0.0 following `CONTRIBUTING.md`; archive this plan. |

**Exit:** REQUIREMENTS §7 end-to-end acceptance passes.

---

## 4. Spike schedule
| Spike | Assumption (DESIGN §18) | Iteration | Needs hardware |
|---|---|---|---|
| V5, V3, V10 | X5105 + DE19 facts, input-only profile, USB topology | 1 | Radio + DE19 |
| V9 | chrony drop-in includes per distro | 4 | VMs |
| V7 | IP geolocation provider | 8 | — |
| V2 | Meshtastic position precision | 9 | Heltec V4, RAK WisBlock |
| V8 | `pw-record` raw streaming | 12 | — |
| V1 | JS8 command-line decoding | 13 | — |
| V6 | Headless PipeWire in CI | 14 | — |
| V4 | PipeWire stream re-targeting for replay | 16 | — |

## 5. Risks
| Risk | Effect | Response |
|---|---|---|
| Part-time pace | Iterations slip | Milestones are scope-based; dates move in the Project, not here |
| V3 fails (no input-only profile) | Listen-only design changes | DESIGN §18 fallback (disable the playback node); spike in iteration 1 so it's known early |
| uaccess limits watches to logged-in sessions (D-08) | Users expect logged-out watches | Documented in README and SETUP; revisit with a new decision only if it matters in practice |
| Distro packaging differences | Setup breaks on one family | CI container matrix + VM tests every milestone from v0.2.0 |
| Upstream changes (Hamlib, WSJT-X, Pat) | Breakage after updates | `deps verify`, drift warnings, quarterly review (CONTRIBUTING) |
| Scope creep | 1.0 never ships | New ideas go to *Later* unless they are needed for a Must requirement |

## 6. Tracking on GitHub
- Each milestone above is a **GitHub milestone** (`v0.1.0` … `v1.0.0`).
- Each feature (F-xx) is a **feature issue** linking to its requirement; implementation tasks are
  its sub-issues. Each spike (V-x) is a **spike issue**.
- Issues carry the milestone and an iteration. Views, fields and labels are set up in the GitHub
  Project.
