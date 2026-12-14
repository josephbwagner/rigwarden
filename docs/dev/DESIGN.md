# rigwarden: Design

> **How rigwarden works.** This document describes the current design and is kept up to date
> as the code changes. Requirement IDs (`F-`, `S-`, `N-`) refer to
> [`REQUIREMENTS.md`](REQUIREMENTS.md); decision IDs (`D-`) refer to
> [`DECISIONS.md`](DECISIONS.md), which explains *why*.
>
> Once code exists, details the code owns (exact JSON keys, CLI flags) shrink here to a summary
> plus a pointer to the code or `--help` output, so they are never written down twice.

## Contents
1. [Architecture](#1-architecture)
2. [Repository and runtime layout](#2-repository-and-runtime-layout)
3. [Code structure](#3-code-structure)
4. [Data files](#4-data-files)
5. [Command-line contract](#5-command-line-contract)
6. [System integration](#6-system-integration)
7. [Setup engine and undo](#7-setup-engine-and-undo)
8. [Dependencies](#8-dependencies)
9. [Radio control and operating modes](#9-radio-control-and-operating-modes)
10. [Transmit safety](#10-transmit-safety)
11. [Watches, recording and decoding](#11-watches-recording-and-decoding)
12. [Intel archive and notifications](#12-intel-archive-and-notifications)
13. [Location and time](#13-location-and-time)
14. [Diagnostics and documentation tools](#14-diagnostics-and-documentation-tools)
15. [Updates and migrations](#15-updates-and-migrations)
16. [Errors, logging and exit codes](#16-errors-logging-and-exit-codes)
17. [Testing architecture](#17-testing-architecture)
18. [Assumptions to verify](#18-assumptions-to-verify)

---

## 1. Architecture

```
Radio ──CAT/audio──► interface (e.g. DE19) ──USB──► laptop
                                                     ├─ /dev/rigwarden-cat  (udev symlink, uaccess)
                                                     │     └─► rigwarden-rigctld.service (user unit, started by udev)
                                                     │            └─ 127.0.0.1:4532 ◄── every app + rigwarden
                                                     └─ PipeWire node "rigwarden-radio" (low priority, never default)
                                                            ▲ capture / playback
      JS8Call · WSJT-X · fldigi/flmsg/flamp · Pat + ardopcf · (later: VARA, QSSTV, FreeDV, Direwolf, …)

      rigwarden CLI ──► rigctld (TCP), PipeWire (pw-dump, pw-record, wpctl), systemd, chronyc, gpsd, flac, jt9/wsprd
                    ──► local/ (git-ignored): station data, snapshots, baseline, recordings, intel
```

**Principles** (each traced to a decision):
1. **One owner per resource** (D-01). rigctld owns the CAT port; every application connects to it
   as *Hamlib NET rigctl* (model 2). PTT is a CAT command (D-02).
2. **Orchestrate, never reconfigure** (D-05). rigwarden tunes, starts and stops applications,
   records and collects. Application settings are made by hand from `SETUP.md` checklists.
3. **Declared and reversible** (D-06, D-07). Every system change is an action in the setup
   manifest with apply, check and undo.
4. **Safety by construction** (D-10). Unattended operation happens in a state where no path to
   the transmitter exists.
5. **Plain parts.** JSON data, Markdown docs, stdlib Python (D-03, D-04). No daemons of our own;
   systemd runs everything.

---

## 2. Repository and runtime layout

### 2.1 Repository
```
rigwarden/
  src/rigwarden/            the Python package (Section 3)
  profiles/radios/          radio profiles, e.g. x5105-de19.json (F-03)
  system/                   templates for installed system files + manifest.json (Section 7)
  templates/                starter local/ files: station.json, frequencies.json, … NOTES.md
  apps.json                 application registry (F-04)
  deps.json                 dependency registry (Section 8)
  docs/                     user docs: SETUP.md, OPERATING.md, TROUBLESHOOTING.md
  docs/dev/                 these developer docs
  extras/omarchy-widget/    optional status-bar widget (F-33, later)
  tests/                    pytest suite; tests/fixtures/ (pw-dump JSON, reference audio)
  tools/                    dev.py, private_data_guard.py, release_notes.py
  local/                    PRIVATE, git-ignored (Section 2.3)
```

### 2.2 Installed paths
All names are namespaced `rigwarden-*` so they never collide with distro-shipped units or rules
(D-09).

| Path | Purpose | Installed by |
|---|---|---|
| `~/.local/bin/rigwarden` | Launcher shim (Section 3.3) | setup |
| `~/.local/share/rigwarden/bin/` | Upstream binaries (Pat, ardopcf) | setup |
| `/etc/udev/rules.d/70-rigwarden.rules` | CAT symlink, uaccess, autosuspend off, starts rigctld | setup (sudo) |
| `~/.config/systemd/user/rigwarden-rigctld.service` | rigctld | setup |
| `~/.config/systemd/user/rigwarden-watch.{timer,service}` | Watch scheduler | setup |
| `~/.config/wireplumber/wireplumber.conf.d/51-rigwarden.conf` | Radio audio naming and priority | setup |
| `~/.config/pipewire/pipewire.conf.d/52-rigwarden-replay.conf` | `rigwarden-replay` virtual source | setup |
| chrony drop-in (path per distro, Section 6.5) | Time sources | setup (sudo) |
| `$XDG_RUNTIME_DIR/rigwarden/lock` | Radio lock (who holds the radio) | runtime |
| `$XDG_RUNTIME_DIR/rigwarden/listen-only` | Listen-only flag | runtime |

### 2.3 `local/` (private, `$RIGWARDEN_LOCAL` to relocate)
```
local/
  station.json  frequencies.json  locations.json  watch.json  NOTES.md
  baseline/          original system state + setup-log/ (Section 7)
  snapshots/         <UTC timestamp>/ copies of local data + app configs (F-11)
  versions.json      last known-good dependency versions (Section 8)
  recordings/        YYYY-MM-DD/<watch>/*.flac, kept/
  intel/             YYYY-MM-DD/<source>/…, DIGEST.md, state.json
  diag/              <UTC timestamp>/ bundles
  cache/             downloaded upstream binaries for offline reinstall
```

---

## 3. Code structure

### 3.1 Layering
```
cli.py ──► commands/<name>.py     parse arguments, call domain code, format output (thin)
              │
              ▼
           domain modules          pure logic, typed, unit-tested with fakes
              │
              ▼
           system.py, rig.py       the only places that touch processes and sockets
```
- **All external processes go through `system.Runner`** (one `run()` with timeout, logging and
  dry-run support). Tests substitute `FakeRunner`. Nothing else calls `subprocess`.
- **All time goes through `clock.Clock`**, and all filesystem roots through `paths.Paths`, so
  tests control both.
- Domain modules never print; commands do.

### 3.2 Modules
| Module | Responsibility | Safety-critical |
|---|---|---|
| `cli.py` | Parser, dispatch, top-level error handling | |
| `commands/*.py` | One module per subcommand | |
| `paths.py` | Repo, `local/`, XDG and installed paths | |
| `clock.py` | Real and fake clocks | |
| `system.py` | `Runner`, sudo handling, process helpers | |
| `store.py` | Load, default, validate and save JSON data files | |
| `schemas.py` | Typed records (dataclasses) + validators for every data file | |
| `migrations.py` | Forward migrations per file and version | |
| `profiles.py` | Radio profiles and merge order | |
| `apps.py` | Application registry access | |
| `rig.py` | rigctld client with capability-limited types (Section 9.1) | **yes** |
| `audio.py` | `pw-dump` parsing, node and profile lookup, profile switching | **yes** |
| `lock.py` | Radio lock file | |
| `listen_only.py` | Listen-only state machine (Section 10) | **yes** |
| `setup/manifest.py`, `setup/actions.py`, `setup/baseline.py` | Setup engine and undo | **yes** |
| `setup/identify.py` | Hardware identification | |
| `deps.py` | Distro detection, install, verify, drift | |
| `check.py`, `status.py` | Checks and status model | |
| `modes.py` | Operating mode start/stop | |
| `watch/schedule.py` | Slot computation from `watch.json` | |
| `watch/runner.py` | Slot lifecycle (Section 11.2) | **yes** |
| `watch/recorder.py` | Capture → FLAC segments + decode windows | |
| `watch/decoders.py` | jt9 / wsprd invocation and parsing | |
| `watch/retention.py` | Pruning (Section 11.6) | **yes** |
| `intel.py`, `notify.py` | Collection, digest, unread state, notifications | |
| `location.py`, `maidenhead.py` | Location sources, grid conversion | |
| `timesync.py` | chrony status and manual setting | |
| `diag.py`, `docs.py`, `update.py` | Diagnostics, docs reader/search/binder, updates | |
| `extras/meshtastic_read.py` | Runs **in the uv venv only**; prints JSON (Section 13.2) | |

Safety-critical modules are listed in `pyproject.toml` `[tool.rigwarden.dev] safety_critical`
as they are created: 100% branch coverage, no mypy relaxations (D-23).

### 3.3 Launcher shim
`setup` installs `~/.local/bin/rigwarden`, a tiny shell script:
1. If `<repo>/.venv/bin/python` exists, run `<repo>/.venv/bin/python -m rigwarden "$@"`.
2. Otherwise run `PYTHONPATH=<repo>/src python3 -m rigwarden "$@"`.

Step 2 is the recovery path (N-03): the runtime is stdlib-only, so a broken or missing venv
never stops the station. Only optional extras need the venv.

---

## 4. Data files
Every file has `schema_version` (integer). Records are dataclasses in `schemas.py`; validation is
hand-written (stdlib) and reports `file › location: problem (expected …)`, e.g.
`watch.json › [2].segment_minutes: must be a whole number from 1 to 60`. Syntax errors report
line and column. Unknown keys are errors (they're usually typos). Every record type accepts
`notes` (JSON has no comments).

**Merge order for settings:** built-in defaults < radio profile < `station.json`.

### 4.1 `station.json`
| Key | Default | Notes |
|---|---|---|
| `callsign` | `"N0CALL"` | Placeholder until set |
| `radio_profile` | `"x5105-de19"` | Name of a file in `profiles/radios/` |
| `rig.{hamlib_model, baud, civ_address}` | from profile | Profile supplies defaults |
| `rig.match` | `null` | Written by `setup identify`: `{vendor, product, serial}` or `{vendor, product, usb_path}` |
| `audio.match`, `audio.profile_duplex`, `audio.profile_input_only` | `null` | Written by `setup identify` |
| `rigctld.port` | `4532` | Always bound to 127.0.0.1 |
| `on_air_grid_chars` | `4` | 4 or 6 |
| `clock.warn_offset_s`, `clock.fail_offset_s` | `0.5`, `1.5` | |
| `location.sources` | `["gpsd", "meshtastic", "internet", "manual"]` | Order of `grid auto` |
| `location.internet_url` | `"https://ipinfo.io/json"` | D-15 |
| `meshtastic.{port, prefer}` | `null` | Optional |
| `recording.segment_minutes` | `10` | 1–60 |
| `recording.retention.{max_days, max_total_gb}` | `30`, `20` | Either may be `null`, not both |
| `recording.min_free_gb` | `5` | |
| `notifications.direct_messages` | `true` | Safety alarms can't be disabled |
| `snapshots.keep` | `20` | First snapshot kept forever as well |

### 4.2 Other `local/` files
- **`frequencies.json`**: list of `{name, freq_hz, mode, app?, tags?, notes?}`. `name` is unique,
  lowercase-with-dashes.
- **`locations.json`**: `{active, profiles: {<name>: {lat, lon, source, accuracy_m, updated}}}`.
  Grid squares are never stored (computed from lat/lon).
- **`watch.json`**: list of `{name, frequency, decode, days, start_utc, duration_min,
  segment_minutes?, enabled?, notes?}`. `frequency` names a `frequencies.json` entry. `decode` is
  `ft8 | ft4 | wspr | none`. `days` is `["daily"]` or weekday names.
- **`versions.json`**: `{verified_at, versions: {<dependency>: <version string>}}`.
- **`intel/state.json`**: per-source read offsets, item IDs, unread and notified sets.

### 4.3 Repository registries
- **Radio profile** (`profiles/radios/<name>.json`): `{name, description, status: tested|community,
  hamlib_model, default_baud, rigctld_conf: {…}, interface: {serial_hint, audio_hint},
  notes}`. `rigctld_conf` holds radio-specific `--set-conf` options (e.g. CI-V address).
- **`apps.json`**: per application: `{id, name, command, tier: core|optional, modes: [{name,
  frequency_tag}], config_files: [...], log_files: [...], outputs: [{path, kind, collect:
  tail|new-files}]}`. Paths use `~` and are expanded at runtime. `kind` selects a parser in
  `intel.py` (e.g. `js8-directed`, `pat-mailbox`, `fldigi-wefax-images`).
- **`deps.json`**: Section 8.1.
- **`system/manifest.json`**: Section 7.1.

### 4.4 `status --json` (version 1)
```json
{ "schema_version": 1,
  "radio": { "connected": true, "freq_hz": 7078000, "mode": "USB", "ptt": false },
  "holder": "mode:js8",
  "listen_only": false,
  "watch": { "running": null, "next": { "name": "wefax-morning", "start_utc": "2026-12-14T14:00:00Z" } },
  "grid": { "six": "AA00aa", "on_air": "AA00", "source": "manual" },
  "clock": { "offset_s": 0.04, "source": "ntp" },
  "check": "pass",
  "intel_unread": 3 }
```
Values the tool can't determine are `null`, never omitted. New keys may be added within version
1; renaming or removing keys requires version 2 (F-15).

---

## 5. Command-line contract
| Command | Summary | Req. |
|---|---|---|
| `setup [identify] [--dry-run] [--with X] [--deps-only]` | Install / converge; identify hardware | F-05, F-06, F-09 |
| `undo [--dry-run] [--keep-packages]` | Return to baseline | F-08 |
| `check [--quick]` | PASS/WARN/FAIL | F-14 |
| `status [--json]` | Live state | F-15 |
| `mode <name> [--force]` / `mode off` | Operate | F-16 |
| `tune <name\|Hz> [mode]`, `freqs [list\|show]` | Tuning | F-13 |
| `listen-only on\|off\|status` | Safety state | F-17 |
| `watch list\|run\|stop\|enable\|disable\|tick` | Watches (`tick` is for the timer) | F-18 |
| `decode <file> \| --pending \| --replay <file> --into <app>` | Decoding | F-21, F-22 |
| `recordings list\|usage\|prune [--dry-run]\|keep <file>` | Retention | F-23 |
| `intel list\|show\|digest\|play` | Archive | F-24 |
| `grid show\|auto\|set\|save` | Location | F-26 |
| `time status\|set\|sync meshtastic` | Time | F-28 |
| `deps list\|verify [--ci]` | Dependencies | F-10 |
| `backup`, `restore [local\|<app>] [--from <snapshot>]` | Snapshots | F-11 |
| `update [--to <version>]` | Tool update | F-12 |
| `diag` | Diagnostics | F-29 |
| `docs [open <words>\|search <words>\|binder]` | Docs | F-30, F-31 |

Common flags: `--dry-run` (state-changing commands), `--yes` (skip confirmations), `--json`
(where noted). Output is human-readable by default.

---

## 6. System integration

### 6.1 udev rule (`70-rigwarden.rules`)
Rendered from `station.json` `rig.match`:
- `SUBSYSTEM=="tty"`, matched on vendor/product plus serial number, or plus USB path when the
  chip has no serial number (common USB-serial chips are shared by many devices, so vendor/product
  alone is never enough). Creates `SYMLINK+="rigwarden-cat"`.
- `TAG+="uaccess"`: logind grants the active local user access; no group changes (D-08). The
  file is numbered below 73 so the tag is applied.
- `TAG+="systemd", ENV{SYSTEMD_USER_WANTS}="rigwarden-rigctld.service"`: starts rigctld on plug-in.
- A second rule on the parent USB device sets `ATTR{power/control}="on"` (no autosuspend).

**Consequence of uaccess (D-08):** device access exists only while the user has an active local
session. Watches therefore run while logged in (screen may be locked), not after logout.

### 6.2 rigctld unit (`rigwarden-rigctld.service`)
```
[Unit]
BindsTo=dev-rigwarden\x2dcat.device
After=dev-rigwarden\x2dcat.device
ConditionPathExists=!%t/rigwarden/listen-only
[Service]
ExecStart=rigctld -m <model> -r /dev/rigwarden-cat -s <baud> -T 127.0.0.1 -t <port> <--set-conf …>
Restart=on-failure
```
`ConditionPathExists` makes systemd skip any start while listen-only is active, whatever
triggered it (Section 10).

### 6.3 Audio (`51-rigwarden.conf`, WirePlumber ≥ 0.5 SPA-JSON)
- `monitor.alsa.rules` matching the radio's audio device (from `audio.match`): sets
  `node.name = "rigwarden-radio"` (with `-in`/`-out` suffixes per direction), a clear
  `node.description`, and very low `priority.session` and `priority.driver`, so the radio is
  never chosen as default (S-04).
- Card profiles are switched by rigwarden with `wpctl set-profile` (Section 10); the profile
  names come from `setup identify`.
- `52-rigwarden-replay.conf` creates the `rigwarden-replay` virtual source for replay (F-22).

### 6.4 Idle and suspend
`mode` and `watch` run their work under
`systemd-inhibit --what=idle:sleep:handle-lid-switch --who=rigwarden --why=<activity>`.
This works on any systemd desktop and is honoured by common idle daemons (including hypridle).

### 6.5 chrony
- Setup disables `systemd-timesyncd` and enables chronyd (previous states recorded).
- It installs a drop-in containing: NTP pool servers, `refclock SHM 0 refid GPS` (gpsd),
  `driftfile`, `rtcsync` and `manual`.
- Distros differ in whether the main `chrony.conf` includes a drop-in directory. Setup checks;
  if no include exists, it adds a single `confdir` line to the main file (recorded in the
  baseline like every file change). See V9.

### 6.6 gpsd
Enabled with the distro's USB hotplug defaults and no fixed device. rigwarden reads it on
`127.0.0.1:2947`.

---

## 7. Setup engine and undo

### 7.1 Manifest
`system/manifest.json` is an ordered list of actions. Each has an `id`, a `type`, parameters,
and optional `when` conditions (distro family, `--with` extras).

| Type | Apply | Check (is it already done?) | Baseline record | Undo |
|---|---|---|---|---|
| `package` | Install via the distro adapter | Command check from `deps.json` passes | Installed before? | Remove only if setup installed it (asks) |
| `binary` | Download, verify sha256, install, cache | File exists with right checksum | Absent | Delete |
| `file` | Render template, write (sudo if system path) | Content identical | Original copied to `baseline/files/…`, or "absent" | Restore original or delete |
| `line` | Append one line to a file | Line present | Original file copied | Restore original |
| `service` | enable/disable/start/stop (system or user) | State matches | Previous enabled + active states | Restore states |
| `venv` | `uv sync` with requested extras | Venv imports succeed | Absent | Delete `.venv` |
| `symlink` / `shim` | Install launcher | Content identical | Absent or previous content | Restore |
| `reload` | `udevadm control --reload` / `systemctl daemon-reload` / restart WirePlumber | — | — | Re-run after undo |

Templates use `string.Template` (`${name}`) with values from the merged settings. Rendering is
pure, so `--dry-run` produces exact diffs.

### 7.2 Algorithm
1. Load settings and manifest; select actions by `when`.
2. **Baseline (first run only):** for every selected action, record the "before" state into
   `local/baseline/` and write `baseline/baseline.json`. Never rewritten afterwards.
3. For each action: `check`; if not done, show what will change and `apply`; re-`check` to
   confirm.
4. Append a run record (time, version, actions applied) to `baseline/setup-log/`.
5. Run migrations (Section 15) and take a snapshot.

**Undo** walks the baseline in reverse order and restores each recorded state. Actions added by
later tool versions (not in the baseline) are recorded in the setup log with their own "before"
state the first time they are applied, so undo covers them too.

### 7.3 Privilege
rigwarden never runs as root (N-07). System-path actions call `sudo` per command (`sudo install
-m 0644 …`, `sudo systemctl …`). The command is printed before it runs. In `--dry-run`, nothing
runs.

### 7.4 Hardware identification (`setup identify`)
1. Ask the user to unplug the radio interface; snapshot USB serial devices
   (`/sys/class/tty/*/device`, udev properties) and audio devices (`pw-dump`).
2. Ask the user to plug it in; snapshot again; the difference is the interface.
3. Pair the serial port and audio card that share a USB parent (V10).
4. Record the most specific stable match (serial number, else USB path), and the audio card's
   duplex and input-only profile names. Show everything; write `station.json` on confirmation.

---

## 8. Dependencies

### 8.1 `deps.json`
```json
{ "schema_version": 1,
  "dependencies": {
    "hamlib": { "check": ["rigctld", "--version"], "version_regex": "Hamlib (\\S+)",
                "packages": { "arch": "hamlib", "debian": "libhamlib-utils", "fedora": "hamlib" },
                "tested_with": "4.6.x", "required": true },
    "pat":    { "check": ["pat", "version"], "upstream": { "version": "…", "url": "…", "sha256": "…" },
                "tested_with": "…", "required": true } } }
```
(Package names are illustrative; they are filled in and verified per distro during development.)

### 8.2 Install
- Distro family from `/etc/os-release` `ID` / `ID_LIKE` → `arch`, `debian` or `fedora` adapter
  (`pacman`, `apt-get`, `dnf`). Packages are installed in one transaction per run.
- Arch AUR packages: `paru` or `yay` if present (run as the user); otherwise print commands.
- Upstream binaries: download over HTTPS, verify sha256, install to
  `~/.local/share/rigwarden/bin/`, copy to `local/cache/`. With the file cached and the network
  down, install from cache.

### 8.3 Verify and drift
`deps verify` runs functional tests (F-10):

| Dependency | Test |
|---|---|
| Hamlib | Start `rigctld -m 1` (dummy rig) on a free port; round-trip frequency, mode and PTT through `rig.RigOperator` |
| PipeWire | Create a temporary null sink; `pw-record` 1 s from its monitor at 12 kHz mono; check the stream format |
| flac | Encode a reference WAV to FLAC and back; bit-identical |
| jt9, wsprd | Decode `tests/fixtures/audio/` reference files; compare with expected decodes |
| Pat, ardopcf, uv | sha256 matches; runs and reports the expected version |
| chrony, gpsd | `chronyc -c tracking` parses; gpsd socket answers (WARN only if absent) |
| notify-send | Present (WARN only) |
| Extras | Each installed extra imports in the venv at its locked version |

On success, versions go to `local/versions.json`. `check` compares current versions (from each
`check` command) with it and WARNs on drift. `--ci` skips tests that need a user session.

---

## 9. Radio control and operating modes

### 9.1 rigctld client (`rig.py`)
Plain TCP to `127.0.0.1:<port>`, using rigctld's **extended response protocol** (commands
prefixed with `+`), whose replies always end in `RPRT <n>`. That gives unambiguous parsing
and error codes. Timeouts on every call. No `rigctl` binary in the code path.

Capabilities are separated **by type**, so code can only do what it is handed:

| Class | Methods | Used by |
|---|---|---|
| `RigReader` | `frequency()`, `mode()`, `ptt()` | status, check |
| `RigTuner(RigReader)` | `+ set_frequency()`, `set_mode()` | tune, mode, **watch** |
| `RigOperator(RigTuner)` | `+ unkey()`, `set_ptt()` | `mode off` (unkey), `deps verify` (dummy rig only) |

The `watch` package may import only `RigTuner`; a test checks the imports of `watch/` and fails
if `RigOperator` or the raw protocol is used there (S-02).

### 9.2 Lock
`$XDG_RUNTIME_DIR/rigwarden/lock` holds `{holder: "mode:<name>" | "watch:<name>", pid, since}`.
Acquired with `fcntl.flock` on the file plus the JSON contents for display. A stale lock (PID gone)
is cleared automatically. `mode` stops a running watch (sends it SIGTERM and waits for a clean
exit) before taking the lock.

### 9.3 Operating mode flow (`mode <name>`)
1. `check --quick`; refuse on FAIL unless `--force`.
2. Stop a running watch; take the lock.
3. Find other processes with streams on the radio node (`pw-dump`); list them; offer to close.
4. Tune via `RigTuner` and read back.
5. Start the application from `apps.json` under `systemd-inhibit`, as a transient user unit
   (`systemd-run --user --unit rigwarden-mode-<name>`), so it is tracked and logged.
6. `mode off`: stop the unit, `RigOperator.unkey()`, release the lock, collect intel, snapshot.

### 9.4 Checks (`check`)
| Check | PASS | WARN | FAIL | Quick |
|---|---|---|---|---|
| Radio device | `/dev/rigwarden-cat` exists | | missing | ✓ |
| rigctld | answers a frequency read | | down / no answer | ✓ |
| Radio audio | capture node present (+ playback unless listen-only) | | missing | ✓ |
| Not default | radio isn't the default sink or source | | is default (S-04) | ✓ |
| Listen-only | off, or on and held by a running watch | on with no watch running | | ✓ |
| Clock | offset < warn | warn ≤ offset < fail | ≥ fail, or unsynchronised | ✓ |
| Location | active profile set | | none | ✓ |
| Radio profile | tested | community | missing | ✓ |
| Dependencies | all present, no drift | drift, optional missing | required missing | |
| Storage | under 90% of limits | ≥ 90% of size cap or near free floor | below free floor | |
| Setup drift | installed files match rendered templates | differ | | |

---

## 10. Transmit safety

### 10.1 Software paths to the transmitter
There are exactly two: **(a)** a PTT command over CAT, and **(b)** audio sent to the radio
(which could trigger VOX). Listen-only removes both, for every process at once (S-01).

### 10.2 Listen-only state machine (`listen_only.py`)
```
          enter()                                      leave()
 NORMAL ─────────► ENTERING ──verified──► ACTIVE ──────────────► LEAVING ──► NORMAL
                      │                     │  monitor every 2 s
                      │ verify fails        │  verify fails / re-apply fails
                      ▼                     ▼
                   FAILED_SAFE ◄────────────┘   (flag stays; alarm; no transmit path)
```
**enter()** (caller has already tuned):
1. Write the flag `$XDG_RUNTIME_DIR/rigwarden/listen-only` (`{holder, since}`).
2. `systemctl --user stop rigwarden-rigctld.service` (the unit's condition now blocks restarts).
3. `wpctl set-profile <card> <input-only profile>`: the radio's playback node disappears.
4. **Verify all:** the unit is inactive; nothing listens on the rigctld port; the radio card has
   no playback node; no process has `/dev/rigwarden-cat` open (scan `/proc/*/fd`).
5. Any failure → `FAILED_SAFE`: the flag stays, a safety alarm is raised (S-05), the caller aborts.

**monitor()** (during a watch): re-verify every 2 s. If the card reappears with its duplex
profile after a USB drop, set input-only again. rigctld can't come back in the meantime because
of the unit condition, so there is no transmit path even during that window.

**leave()**: set the duplex profile → remove the flag → start rigctld → `check --quick`.

**Crash or power loss:** the flag remains, so rigctld can't start and the radio stays unable to
transmit (S-03). `$XDG_RUNTIME_DIR` is cleared at logout and reboot, which returns the station to
a clean normal state. `status` and `check` report a flag with no running watch.

### 10.3 Hazard analysis
| # | Hazard | Mitigations | Verified by |
|---|---|---|---|
| H1 | An application keys PTT over CAT during a watch | rigctld stopped and blocked by unit condition | F-17 [HW] TUNE/TX test; unit tests of enter/verify |
| H2 | An application sends audio to the radio during a watch (VOX) | Input-only profile: no playback node exists | F-17 [HW]; `pw-dump` fixture tests |
| H3 | Radio replug restarts rigctld mid-watch | `ConditionPathExists` on the unit | F-17 [HW] replug test |
| H4 | Radio replug restores the duplex profile | Monitor re-applies input-only; H3 still holds meanwhile | F-17 [HW] replug test; unit tests |
| H5 | A program opens the serial port directly, bypassing rigctld | `/proc` scan at enter and every monitor pass → alarm; documented residual risk | F-17 [HW]; unit tests |
| H6 | rigwarden crashes or power is lost mid-watch | Flag persists; fails safe | F-17 [HW] kill test |
| H7 | Watch code itself sends PTT | Watch gets `RigTuner` only; import-checking test | Unit test (CI) |
| H8 | Desktop sounds transmitted during attended operation | Radio audio never default (priority rule); `check` FAILs if it is | F-07, F-14 [HW] |
| H9 | Replay audio reaches the radio | Replay only in listen-only (no playback node) | F-22 [HW]; unit tests |
| H10 | Stuck PTT during attended operation | `mode off` unkeys; `OPERATING.md` emergency procedure | F-16, F-32 |
| R1 | Radio microphone or front-panel PTT | Out of software scope; documented | — |

---

## 11. Watches, recording and decoding

### 11.1 Scheduling
- `rigwarden-watch.timer`: `OnCalendar=*:*:00`, `AccuracySec=1s`, `Persistent=false`.
- It starts `rigwarden-watch.service` (`Type=simple`) running `rigwarden watch tick`.
- `tick` computes due slots from `watch.json`. A slot is due if
  `start ≤ now < start + grace` (grace 2 minutes). If none is due it exits at once. Otherwise it
  runs the slot to completion in the same service. While a slot runs, the timer can't start the
  service again, so slots never overlap.
- `watch run <name>` starts a slot by hand (same lifecycle). `watch stop` sends SIGTERM to the
  service; the runner leaves cleanly.

### 11.2 Slot lifecycle (`watch/runner.py`)
```
PREFLIGHT ──► TUNE ──► LISTEN_ONLY.enter ──► RECORD (+ live decode, monitor) ──► LISTEN_ONLY.leave ──► POST
   │ lock held / foreign stream / disk < floor → SKIPPED (logged)
   │ enter fails → ABORTED_SAFE (listen-only stays on, alarm)
   │ disk < floor during RECORD → stop recording, leave, alarm
   │ SIGTERM (mode takes over / watch stop) → stop recording, leave, exit
POST: deferred decode (C1) → intel collection → digest → notifications → retention
```
The whole slot runs under `systemd-inhibit`.

### 11.3 Recording (`watch/recorder.py`)
- `pw-record --target <radio capture node> --rate 12000 --channels 1 --format s16` writing raw
  PCM to stdout (V8), read by the runner in blocks. Each block is timestamped on arrival.
- **Segments:** raw PCM is piped into `flac` (`--force-raw-format --endian=little --sign=signed
  --channels=1 --bps=16 --sample-rate=12000`), one process per segment, writing
  `recordings/YYYY-MM-DD/<watch>/<start UTC>.flac`. Segment boundaries fall on UTC minutes that are
  multiples of `segment_minutes` (default 10; per-watch override).
- **Decode windows:** for `decode` = ft8/ft4/wspr, blocks are also cut at UTC protocol boundaries
  (15 s / 7.5 s / even 2 min), using block arrival times so sound-card clock drift never
  accumulates. Each window is written as a temporary WAV in `$XDG_RUNTIME_DIR/rigwarden/` and
  queued for decoding.

### 11.4 Decoders (`watch/decoders.py`)
- `jt9` (FT8 `-8`, FT4 `-5`) and `wsprd` (with the dial frequency) run on each window, in a
  per-window temporary directory (they write scratch files). A worker thread runs them so
  recording never blocks.
- Output lines are parsed into `intel/YYYY-MM-DD/<watch>/decodes.jsonl` records:
  `{utc, mode, dial_hz, audio_hz, snr_db, dt_s, message, segment, decoder, decoder_version}`.
- A window that fails or times out is marked pending for C1 (F-21).
- **Deferred (C1):** `decode --pending` expands a FLAC segment to WAV (`flac -d`), cuts windows
  by the segment's start time and decodes them the same way.

### 11.5 Replay (C2, `decode --replay <file> --into <app>`)
1. `listen_only.enter()` (S-06).
2. `pw-play --target rigwarden-replay <file>`.
3. Find the running application's capture stream (`pw-dump`) and move it to `rigwarden-replay`
   by setting its target (`pw-metadata` `target.object`). The application's config isn't
   touched (V4).
4. When playback ends: move the stream back, `listen_only.leave()`.

### 11.6 Retention (`watch/retention.py`)
Inputs: recording tree (excluding `kept/`), decode state, clock, free-disk value.
1. Delete segments older than `max_days`.
2. While total size > `max_total_gb`: delete the oldest *decoded* segment; if none remain, the
   oldest of any kind, with a WARN per undecoded segment deleted.
3. Report. `--dry-run` computes the same list and deletes nothing.
Runs after each slot and once a day (from the first tick after 00:00 UTC). The free-disk floor
is checked separately in preflight and while recording.

---

## 12. Intel archive and notifications

### 12.1 Collection (`intel.py`)
- For each `outputs` entry in `apps.json`: `tail` sources (e.g. JS8Call `DIRECTED.TXT`) are read
  from the last saved byte offset; `new-files` sources (Pat mailbox, fldigi images) copy files
  not seen before (tracked by path and size + mtime).
- Items go to `intel/YYYY-MM-DD/<source>/`; each gets a stable ID in `intel/state.json`.
- Each `kind` has a small parser that extracts `{utc, from, to, summary}` and flags
  **direct messages**: addressed to the station callsign (JS8, FT8/FT4 decodes) or new inbound
  mail (Pat).

### 12.2 Digest
`intel digest` (also run after each slot) writes `intel/YYYY-MM-DD/DIGEST.md`: counts per source,
direct messages, the latest messages and links to new images and recordings.

### 12.3 Notifications (`notify.py`)
`notify-send --app-name=rigwarden`, with `--urgency=critical` for safety alarms. Direct messages
notify once (tracked in `state.json`) if `notifications.direct_messages` is true. Safety alarms
always notify. If `notify-send` is missing or fails, log and continue.

---

## 13. Location and time

### 13.1 Sources (`location.py`)
Each source returns a `Fix {lat, lon, accuracy_m, source, utc?}` or "unavailable" within a short
timeout:

| Source | How | Timeout | Accuracy label |
|---|---|---|---|
| `gpsd` | TCP `127.0.0.1:2947`, `?WATCH={"enable":true,"json":true}`, first TPV with `mode ≥ 2` | 5 s | from `eph`, else "GPS" |
| `meshtastic` | Run `<repo>/.venv/bin/python -m rigwarden.extras.meshtastic_read [--port P]`; parse its JSON | 20 s | "GPS (Meshtastic)" |
| `internet` | HTTPS GET `location.internet_url` with stdlib `urllib`; accepts `{"loc": "lat,lon"}` or `{"latitude": …, "longitude": …}` | 5 s | "approximate (city-level)" |
| `manual` | Prompt for coordinates, grid square or profile name | — | from input precision |

`grid auto` tries them in `location.sources` order, shows the first result, and saves on
confirmation. The internet source states that the provider sees the public IP address.

### 13.2 Meshtastic extra
`extras/meshtastic_read.py` imports the `meshtastic` library, which is only available in the
venv, so the core never imports third-party code (N-03). It finds a node (preferred port, else
known Meshtastic USB IDs, never `/dev/rigwarden-cat`), reads the local node's position and GPS
time, closes the port, and prints one JSON object. Precision is checked during the build (V2).

### 13.3 Grid squares (`maidenhead.py`)
Standard Maidenhead conversion; 4- and 6-character output; decoding a grid square to its center
for `grid set`. On-air grid = `on_air_grid_chars` characters.

### 13.4 Time (`timesync.py`)
- `time status`: parse `chronyc -c tracking` (offset, reference, stratum, leap status).
- `time set HH:MM:SS`: combine with today's UTC date, confirm, run
  `sudo chronyc settime "<date> <time>"` (requires `manual` in chrony config, Section 6.5).
- `time sync meshtastic`: read GPS time from the extra and set it the same way (whole-second
  precision).

---

## 14. Diagnostics and documentation tools

### 14.1 `diag`
Writes `local/diag/<UTC timestamp>/` with: full `check` output; versions and drift; the last
2 hours of `journalctl --user` for `rigwarden-*` units; kernel USB/tty messages
(`journalctl -k`); filtered `pw-dump` of radio nodes; `chronyc tracking`; log tails from
`apps.json`; installed system files vs rendered templates (diff); tool version and `git status`.

**Summary rules** produce findings such as "radio disconnected 3 times in the last hour → USB
drops (RF or autosuspend)", each with a `TROUBLESHOOTING.md` heading. Callsign and coordinates
(values from `local/`) are replaced with `<callsign>` / `<location>` in `summary.txt`.

### 14.2 `docs`
- **Index:** Markdown files (`README.md`, `docs/*.md`, `local/NOTES.md`) are split into sections
  at headings. Words are lowercased; punctuation is ignored.
- **search:** sections containing *all* query words; ranked by matches in the heading first, then
  by count. Output: `file › heading (line n)` and one context line. No regex syntax (D-21).
- **open:** best-matching heading, shown in `$PAGER` (default `less`) at that line.
- **Troubleshooting references:** errors carry a heading string; a test asserts every referenced
  heading exists (F-01).
- **binder:** concatenate the docs in a fixed order, then: `pandoc` + `typst` → PDF with TOC and
  a footer (date, version, commit). If typst is missing → pandoc standalone HTML. If pandoc is
  missing → one Markdown file with a generated TOC. The output says which tools would enable PDF.

---

## 15. Updates and migrations

### 15.1 `update`
1. Refuse if the lock is held, listen-only is active, or `git status` shows modified tool files.
2. `git fetch --tags`; choose the highest `vX.Y.Z` tag (or `--to`).
3. Show `CHANGELOG.md` sections between current and target; confirm.
4. Snapshot (`pre-update-<from>-to-<to>`); `git checkout <tag>`; `rigwarden setup`;
   `rigwarden deps verify`.
5. On failure, print the exact rollback (`rigwarden update --to <from>`).

### 15.2 Migrations
`migrations.py` holds one function per file and version step (`station_v1_to_v2`, …). They are
pure (dict in, dict out). `store.load()` migrates forward in memory, and `setup` writes the
migrated file after a snapshot. Rollback to a version with an older schema restores the
pre-update snapshot; there are no reverse migrations (D-25).

---

## 16. Errors, logging and exit codes
- Domain errors derive from `RigwardenError(message, troubleshooting: str)`. The CLI prints
  `error: <message>` and `→ rigwarden docs open <troubleshooting>`.
- **Exit codes:** `0` success; `1` failure (including any `check` FAIL); `2` usage error; `3`
  refused (safety, lock held, or confirmation declined).
- **Logging:** stdlib `logging`. Under systemd (`INVOCATION_ID` set) messages go to stdout,
  i.e. the journal. Interactively, warnings and errors go to stderr; `-v` shows info.

---

## 17. Testing architecture
- **Fakes:** `FakeRunner` (scripted process results, records calls); `FakeRigctld` (a TCP server
  speaking the extended protocol, with scriptable faults); `FakeClock`; `pw-dump` JSON fixtures
  for card and node states (duplex, input-only, replugged, radio-as-default).
- **Filesystem:** `tmp_path` with a fake `Paths` (repo, `local/`, XDG dirs).
- **Reference audio:** short FT8 and WSPR WAV files with known decodes in `tests/fixtures/audio/`,
  used by CI and `deps verify`. Recorded during development where existing samples can't be
  redistributed.
- **Safety tests:** state-machine tests for every transition and failure in Section 10.2; the
  import check for `watch/` (H7); retention tests with a fake clock and fake disk.
- **Hardware tests:** `@pytest.mark.radio`, excluded by default, run by the release checklist.
- **Docs tests:** every troubleshooting reference in code exists; every command in the CLI table
  has `--help`.

---

## 18. Assumptions to verify
Each assumption names what depends on it and the fallback if it proves false. The implementation
plan schedules a spike for each.

| ID | Assumption | Affects | If false |
|---|---|---|---|
| V1 | JS8Call's bundled decoder can decode WAV files from the command line | F-20, F-21 | JS8 stays on replay decoding (F-22) |
| V2 | Meshtastic's local serial API returns full-precision position | F-27 | Label Meshtastic fixes with their real precision |
| V3 | The DE19 card offers an input-only PipeWire profile, and switching is reliable across replug | F-17 | Alternative: disable the playback node itself (`wpctl`/node rule), same verification |
| V4 | A running app's capture stream can be re-targeted with `pw-metadata` | F-22 | Document the apps' own WAV playback instead |
| V5 | Hamlib model, CI-V address and baud for the X5105 + DE19 | F-03 | Determined on hardware; recorded in the profile |
| V6 | A headless PipeWire runs in the CI containers | CI for F-10 | Skip that test in CI; covered by the VM check |
| V7 | `ipinfo.io/json` stays free without a token for occasional use and keeps its format | F-26 | Switch the default URL (format already handles two shapes) |
| V8 | `pw-record` can stream raw PCM to stdout | F-19 | Capture through `pw-cat` raw mode or rolling WAV files |
| V9 | How each distro's chrony config includes drop-ins | F-07 | The `line` action adds a `confdir` include |
| V10 | The DE19's serial port and audio codec share a USB parent | F-05 | Identify serial and audio separately |
