# Archived: Plan v2 (planning document, December 2026)

> **Frozen historical record.** This is the planning document the developer docs were derived
> from. It is kept for context only and is **not maintained**. Where it disagrees with
> `REQUIREMENTS.md`, `DESIGN.md` or `DECISIONS.md`, those documents win.
>
> Changes made when archiving: none to the content, except that 6-character grid-square
> examples were replaced with the placeholder `AA00aa` to pass the private-data guard.
> Names used here were later changed: the `radio` command became `rigwarden`; `xiegu-*` device
> and node names became `rigwarden-*`; `RADIO_LOCAL` became `RIGWARDEN_LOCAL`; `uv run dev check`
> became `uv run tools/dev.py check`; the default branch is `master`, not `main`.

---

# Plan v2: Linux HF station toolkit for the Xiegu X5105 + DE19

> Supersedes `can-you-help-me-snappy-lighthouse.md` (v1, kept for reference).
> v2 goal: the same core capabilities, with far less custom machinery. The toolkit should work on most modern Linux distros and stay easy to understand and maintain for years.
> Decisions, open items and things to verify during the build are collected in Part 14.

---

## 0. What changed from v1

| Area | v1 | v2 |
|---|---|---|
| Custom tooling | ~13 bash/Python scripts, ~25 subcommands | One `radio` command in Python (stdlib only) |
| Data files | TOML, generated app configs | JSON. The tool **never edits other apps' config files**. |
| Source of truth | inventory.md + golden copies + snapshots + changelog | One git repo. Private data lives in a git-ignored `local/` folder. An idempotent `radio setup` can undo itself back to the original system state. |
| Docs | ~40 pages, HTML/ZIM export, ranked regex search | 4 Markdown manuals + station notes; plain-word search; binder PDF export |
| Time and location | Phone NMEA, Meshtastic script, `radio-timesync` | Fallback chain: internet → USB GPS (gpsd) → Meshtastic → manual |
| Watch mode | 4 watch types, VOX-based receive-only profiles | A system-wide **listen-only state**: no CAT server and no audio output to the radio, so no app profiles are needed. Record everything; decode headlessly, live or afterwards. |
| Packages | pacman `IgnorePkg`, yay, Snapper, `radio-update` | Distro packages + a few checksummed upstream binaries; no pinning; version-change detection + functional dependency self-test; Python extras in uv-managed virtual environments |
| Desktop | Hyprland config, QML widget | `systemd-inhibit`; `radio status --json` + optional thin Omarchy widget |
| Dropped | — | Local LLM, Kiwix/ZIM library, source/package mirrors, Mercury, flrig, flwrap, CQRLOG, HamClock, pythonprop, HTML/ZIM docs, `radio-timesync`, `radio-freqs generate` |

---

## 1. Goals and scope

The toolkit turns a Linux laptop into a control and operating station for a Xiegu X5105 with the DE19 data interface. Over one USB cable, the DE19 provides a USB sound card (audio) and a USB serial port (CI-V/CAT control).

**Goals**
- Operate the common HF digital modes and nets (JS8Call, FT8/WSPR, fldigi/NBEMS, Winlink) from one consistent setup.
- Gather information unattended (scheduled watches) with **zero possibility of transmitting**.
- Work fully offline once installed, and be fixable offline from local docs.
- Run on most modern Linux distros. Stay small and readable.

**Non-goals**
- Supporting old or niche distros, or non-systemd/non-PipeWire systems.
- Replacing the operating apps themselves.
- Bundling an offline reference library. The README recommends Kiwix/ZIM; the user decides.

**Supported platforms (target)**
- Requirements: systemd, PipeWire with **WirePlumber ≥ 0.5**, **Python ≥ 3.13**, x86_64.
- Expected to work on:
  - Arch and derivatives (Omarchy, EndeavourOS, CachyOS);
  - current Fedora;
  - Debian 13+;
  - Ubuntu 25.10+ / 26.04 LTS. Ubuntu 24.04 ships WirePlumber 0.4 and Python 3.12, so it is out of scope.
- Test on at least: Arch (Omarchy), Fedora, Debian or Ubuntu.

---

## 2. Design principles

1. **One owner per resource.** rigctld owns the serial port. The radio's PipeWire node is never the default audio device. Every app talks to rigctld at `127.0.0.1:4532` (Hamlib model 2, "NET rigctl").
2. **The tool orchestrates; it never reconfigures other apps.** It tunes the radio, starts and stops apps, records audio and collects output. Each app's own settings are entered by hand, following `SETUP.md`, and backed up as whole files.
3. **Git is the source of truth.** Every change the tool makes to the system is declared in the repo. Private, station-specific data lives in the git-ignored `local/` folder and is protected by snapshots (3.1). Everything can be rolled back.
4. **Idempotent and reversible setup.** `radio setup` can be run any number of times. `radio undo` returns the system to exactly what it was before the first setup.
5. **Safety by construction, not by convention.** In watch mode the station is put in a listen-only state where no path to the transmitter exists, whatever any app does (Part 7).
6. **Plain files.** JSON for data, Markdown for docs, Python stdlib for code. No daemons of our own; systemd runs everything.
7. **Fail loudly and helpfully.** Every error names the `TROUBLESHOOTING.md` section to read.

---

## 3. Architecture

```
X5105 ──ACC/CI-V──► DE19 ──USB──► laptop
                                   ├─ /dev/xiegu-cat (udev symlink, uaccess)
                                   │      └─► rigctld (systemd user unit, started/stopped by udev)
                                   │             └─ 127.0.0.1:4532 ◄── every app + `radio`
                                   └─ PipeWire node "xiegu-radio" (low priority, never default)
                                          ▲ capture / playback
         JS8Call · WSJT-X · fldigi/flmsg/flamp · Pat+ardopcf · (optional: VARA, QSSTV, FreeDV, Direwolf, voacapl, GridTracker2)

         `radio` CLI ──► rigctld, PipeWire (pw-cli/pw-record), chronyc, gpsd, systemd
                    ──► ~/radio/local/ (git-ignored): your JSON data, app-config snapshots, intel archive
```

### 3.1 One repository, with a private `local/` folder
The rule is simple: **everything in `local/` is yours and private; everything else is the tool.** The repo can be shared or published without leaking your location or station details.

```
~/radio/                    git repo (shareable)
  radio/                    Python package (the `radio` command)
  bin/radio                 entry-point shim
  system/                   templates for system files + manifest.json (the inventory)
  templates/                starter copies of the local/ JSON files and NOTES.md
  apps.json                 registry of supported apps: commands, config/log/output paths
  deps.json                 dependencies per distro, upstream binaries + sha256, tested-with versions
  docs/                     README, SETUP, OPERATING, TROUBLESHOOTING
  tests/                    pytest suite + reference fixtures (fake rigctld, sample recordings)
  tools/                    dev.py (`uv run dev check`), private-data guard
  extras/omarchy-widget/    optional bar widget
  .github/                  CI and release workflows, Dependabot config
  pyproject.toml, uv.lock   Python project (version lives here) + locked dev/optional dependencies
  CHANGELOG.md, CONTRIBUTING.md
  .gitignore                contains: local/
  local/                    ── PRIVATE, git-ignored ──
    station.json  frequencies.json  locations.json  watch.json  NOTES.md
    baseline/               original system state, written once by the first `radio setup`
    snapshots/              timestamped copies of local/*.json + app configs (`radio backup`)
    versions.json           last known-good dependency versions
    intel/  recordings/  diag/  cache/
```

- `radio setup` creates `local/` from `templates/` on first run. It never overwrites existing files.
- **History for private data:** `local/` isn't in git, so `radio backup` (run automatically by `setup`, by `mode off`, and before any `restore`) writes a timestamped snapshot to `local/snapshots/`. It keeps the first one forever and the last N (configurable). `radio restore` can roll back to any snapshot.
- `local/` can be moved to another disk with `RADIO_LOCAL=/path`. This is useful for large recording archives.
- `README.md` warns never to run `git clean -x` in the repo, because it would delete `local/`.

---

## 4. System layer (installed by `radio setup`)

All files below live as templates in `system/`. Each is listed in `system/manifest.json`, which is the single inventory of everything the tool touches.

### 4.1 Device access and naming: `/etc/udev/rules.d/70-xiegu.rules`
- Creates the symlink `/dev/xiegu-cat`, matched on the DE19 serial chip's vendor/product ID (and serial number if present). The IDs come from `station.json` and are found during hardware identification.
- `TAG+="uaccess"` gives the logged-in user access on any systemd distro, with **no `uucp`/`dialout` group membership needed**. The file is numbered below 73 so `uaccess` takes effect.
- `TAG+="systemd", ENV{SYSTEMD_USER_WANTS}="rigctld.service"` starts rigctld when the radio is plugged in.
- `ATTR{power/control}="on"` on the DE19's USB device disables autosuspend, so long watches don't drop the device.

### 4.2 CAT service: `~/.config/systemd/user/rigctld.service`
- `rigctld -m <model> -r /dev/xiegu-cat -s <baud> -T 127.0.0.1 -t 4532 --set-conf=civaddr=<addr>`. The values are rendered from `station.json`.
- `BindsTo=` the device unit, so rigctld stops when the radio is unplugged. `Restart=on-failure`.
- Bound to localhost only.
- `ConditionPathExists=!%t/radio/listen-only`: while the listen-only flag file exists, systemd **refuses to start rigctld** from any trigger, including a udev replug (Part 7.1).

### 4.3 Audio: `~/.config/wireplumber/wireplumber.conf.d/51-xiegu.conf` (WirePlumber 0.5 syntax)
- Renames the DE19 nodes to `xiegu-radio`, gives them a clear description, and sets very low `priority.session`/`priority.driver` so they **never become the default device**. Otherwise desktop sounds would go out on air.
- The DE19 card's PipeWire **profiles** are recorded during hardware identification:
  - the normal duplex profile (input + output);
  - an **input-only** profile.
  Switching to input-only removes the radio's playback node, which is how listen-only mode works (Part 7.1).
- `~/.config/pipewire/pipewire.conf.d/52-radio-replay.conf` adds one virtual source, `radio-replay`, used only for attended replay decoding (Part 7.3, C2).
- Levels are set by hand (procedure in `SETUP.md`). WirePlumber remembers volumes per node by itself.

### 4.4 Time: chrony
- Disable `systemd-timesyncd` and enable `chronyd`. Both previous states are recorded for undo.
- Add a chrony drop-in (the path differs per distro; the manifest handles it) with:
  - NTP pool (used automatically when online);
  - `refclock SHM 0` from gpsd (used automatically when a USB GPS is attached);
  - `driftfile` + `rtcsync`, so the clock stays close offline;
  - `manual`, to allow `radio time set`.

### 4.5 gpsd
- Enabled, with USB hotplug (the distro default) and no fixed device, so any USB GPS is picked up when plugged in.

### 4.6 Idle and suspend
- `radio mode` and `radio watch` run their apps under `systemd-inhibit --what=idle:sleep:handle-lid-switch`.
- This works on any systemd distro and is honoured by hypridle and other idle daemons. No Hyprland config is needed.

### 4.7 RF hygiene (documented only, in `SETUP.md`)
- Ferrite chokes on the USB cable and a common-mode choke at the antenna feedpoint.
- Run from battery or a clean 12 V supply.

---

## 5. Applications (tiers)

| Tier | App | Purpose | Radio control |
|---|---|---|---|
| **Core** | Hamlib (`rigctld`) | Owns the radio | — |
| Core | JS8Call | Keyboard-to-keyboard nets, store-and-forward (S2 Underground-style) | Hamlib NET rigctl |
| Core | WSJT-X (+ `jt9`, `wsprd`) | FT8/FT4/WSPR, propagation awareness | Hamlib NET rigctl |
| Core | fldigi + flmsg + flamp | Olivia/MFSK/Thor/PSK/RTTY nets, ICS-213, multicast files, WEFAX/NAVTEX | Hamlib NET rigctl |
| Core | Pat + ardopcf | Winlink email over HF (native) | Pat → rigctld for PTT |
| Optional | VARA HF under Wine | Faster Winlink (licensed) | Pat → rigctld for PTT |
| Optional | QSSTV, FreeDV, Direwolf, voacapl, GridTracker2 | SSTV, digital voice, HF APRS, propagation forecasting, maps | Hamlib NET rigctl |
| **Dropped** | flrig, flwrap, CQRLOG, HamClock, pythonprop | Redundant or low value | — |
| Out of scope | Mercury | Experimental P2P modem. Can be used alongside the tool (5.1) | Hamlib NET rigctl |

### 5.1 Why flrig isn't needed, and using other apps alongside the tool
- rigctld accepts **several clients at once**. Any app with Hamlib support can share the radio by choosing *Hamlib NET rigctl, 127.0.0.1:4532*. This works whether or not the `radio` tool launched the app.
  - That includes Mercury, which supports Hamlib PTT (confirm in its current docs at setup time). No flrig is needed.
- flrig opens the serial port itself, so it can't run alongside rigctld. It is only needed for an app that supports flrig but not Hamlib, which is rare. In that case, stop rigctld first (`systemctl --user stop rigctld`).
- The same rule applies to any app that insists on opening the serial port directly. `TROUBLESHOOTING.md` covers this ("port busy").
- Apps outside the tool are still covered by watch protection:
  - watch skips its slot if any other stream is using the `xiegu-radio` node (Part 7.2);
  - during a slot, the listen-only state cuts every app off from CAT and from radio audio output (Part 7.1).

### 5.2 Per-app configuration
- `SETUP.md` gives a short settings checklist for each app: rig = NET rigctl, audio = `xiegu-radio`, callsign, grid. There is **one normal profile per app**; watch mode needs no special profiles.
- `apps.json` in the repo is the **only place app knowledge lives**: launch command, config file paths (for backup), log paths (for diag), and output paths (for the intel archive).

---

## 6. The `radio` command

### 6.1 Code conventions
- **Python ≥ 3.13, standard library only** for everything in core. `tomllib` is not needed, since the data is JSON. External programs are called with `subprocess`: `pw-record`, `pw-dump`, `chronyc`, `systemctl`, `systemd-inhibit`, `jt9`, `wsprd`.
- **rigctld is reached over a plain TCP socket** from Python, using its simple text protocol. The `rigctl` binary is not needed in the code path.
- Layout: `radio/` package with one module per subcommand, plus shared modules:
  - `rig.py` (rigctld client),
  - `audio.py` (PipeWire queries),
  - `store.py` (JSON load/validate/save),
  - `lock.py`,
  - `paths.py`.
- Entry point: `bin/radio` → `python3 -m radio`. `radio setup` symlinks it into `~/.local/bin`.
- `argparse` subcommands. Every command has `--help`. Commands that change state support `--dry-run`.
- Tests use **pytest** (a dev-only dependency; the shipped code stays stdlib-only), with a **fake rigctld** test server and fixture `pw-dump` output, so all logic is tested without a radio.
- JSON validation gives friendly errors (file, line, column, what was expected). JSON can't hold comments, so every record type allows a `"notes"` field.
- **Virtual environments with uv:**
  - The repo is a standard `pyproject.toml` project, with dependencies locked in `uv.lock`.
  - `uv` creates and manages the project venv (`.venv/`, git-ignored). It holds the dev tools and the optional extras, such as `meshtastic`, declared as optional dependency groups and installed only on request (`radio setup --with meshtastic`).
  - The core stays stdlib-only, so `radio` still runs from the system `python3` if the venv is missing or broken. This is a deliberate recovery path.
  - `uv` itself is listed in `deps.json` (distro package where available, otherwise the upstream static binary with a checksum).

- Every `local/*.json` file carries a `schema_version`. When a tool update changes a schema, `radio setup` migrates the file forward automatically, after taking a snapshot (Part 15.3).
- The development toolchain, CI and release lifecycle are in **Part 15**.

### 6.2 Subcommands

| Command | What it does |
|---|---|
| `radio setup [--dry-run] [--with meshtastic,vara]` | Idempotent install: dependencies, uv venv, system files, user units, `local/` from templates. Records the baseline on first run (Part 8). |
| `radio undo [--keep-packages]` | Returns the system to the recorded baseline. |
| `radio check [--quick]` | Go/no-go: PASS/WARN/FAIL lines; non-zero exit on FAIL. |
| `radio status [--json]` | Live state: frequency, mode, PTT, lock owner, grid, clock offset, watch state, unread intel. |
| `radio mode <name>` / `radio mode off` | Pre-flight check → take the lock → close other apps using the radio (asks first) → tune → launch the app under `systemd-inhibit`. |
| `radio tune <freq-name or Hz> [mode]` | Tune through rigctld. |
| `radio freqs [list\|show <name>]` | Read `frequencies.json` (it is edited by hand). |
| `radio grid [show\|auto\|set <lat,lon\|grid\|profile>\|save <name>]` | Location with the fallback chain (Part 9). |
| `radio time [status\|set <HH:MM:SS>\|sync <source>]` | Clock status and manual or Meshtastic correction (Part 9). |
| `radio watch [list\|run <name>\|stop\|enable\|disable]` | Scheduled receive-only watches (Part 7). |
| `radio listen-only [on\|off\|status]` | Enter or leave the listen-only state by hand (Part 7.1). Watch does this automatically. |
| `radio decode [<recording>\|--pending\|--replay <recording> --into <app>]` | Headless decoding of recordings, or attended replay into a running app (Part 7.3). |
| `radio update [--to <version>]` | Update the tool to the latest release, or roll back to any earlier one (Part 15.3). |
| `radio deps [list\|verify]` | Dependency status and the functional self-test (Part 8.3). `radio check` runs the quick version. |
| `radio intel [list\|show\|digest\|play <item>]` | Browse the collected archive under `local/intel/`. |
| `radio recordings [list\|usage\|prune [--dry-run]\|keep <file>]` | Inspect recording storage, apply the retention policy now, or exempt a recording from pruning (7.3). |
| `radio backup` / `radio restore [<app>\|local] [--from <snapshot>]` | Snapshot or restore `local/` data and whole app config files (`local/snapshots/`). Restore refuses while the app is running. |
| `radio diag` | Diagnostics bundle + a summary of suspicious findings, each pointing to a troubleshooting section. |
| `radio docs [open <topic>\|search <words>\|binder]` | Read, search and print the docs (Part 10). |

### 6.3 Station data files (`local/`, edited by hand)
Sketches; the final schemas belong in the design doc.

`station.json`: identity and hardware.
```json
{
  "callsign": "N0CALL",
  "rig": { "hamlib_model": null, "baud": 19200, "civ_address": null,
           "usb_vendor": null, "usb_product": null, "usb_serial": null },
  "rigctld": { "host": "127.0.0.1", "port": 4532 },
  "audio": { "node": "xiegu-radio", "profile_duplex": null, "profile_input_only": null },
  "on_air_grid_chars": 4,
  "clock": { "warn_offset_s": 0.5, "fail_offset_s": 1.5 },
  "location_sources": ["gpsd", "meshtastic", "internet", "manual"],
  "internet_location_url": "https://<ip-geolocation-provider>/json",
  "recording": {
    "segment_minutes": 10,
    "retention": { "max_days": 30, "max_total_gb": 20 },
    "min_free_gb": 5
  },
  "notifications": { "direct_messages": true },
  "snapshots": { "keep": 20 }
}
```
All keys have sane defaults in code. `local/station.json` only needs the values you want to change, plus the hardware values.

`frequencies.json`: the single frequency list, used by `radio mode`, `tune` and `watch` only.
```json
[
  { "name": "js8-40m", "freq_hz": 7078000, "mode": "USB", "app": "js8call",
    "tags": ["js8", "net"], "notes": "JS8 standard dial frequency" }
]
```

`locations.json`: saved positions stored as lat/lon. The 6- and 4-character grids are always computed from them, never stored twice.
```json
{ "active": "home",
  "profiles": { "home": { "lat": 0.0, "lon": 0.0, "source": "manual", "updated": "2026-12-13" } } }
```

`watch.json`: the schedule. Each entry refers to a frequency by name.
```json
[
  { "name": "ft8-20m-afternoon", "frequency": "ft8-20m", "decode": "ft8",
    "days": ["daily"], "start_utc": "18:00", "duration_min": 60, "segment_minutes": 5 },
  { "name": "wefax-morning", "frequency": "wefax-nmc-8682", "decode": "none",
    "days": ["daily"], "start_utc": "14:00", "duration_min": 20, "notes": "decode later via replay into fldigi" }
]
```
`segment_minutes` (optional per watch) sets the length of each saved recording file. If omitted, it falls back to `station.json` → `recording.segment_minutes`, and then to the built-in default of 10 minutes.

---

## 7. Watch mode: receive-only by construction, plus decoding

### 7.1 The listen-only state (system-wide, no app profiles)
There are only two software paths to the transmitter: **a PTT command over CAT**, and **audio sent to the radio**, which could trip VOX. Listen-only removes both for *every* program at once. It doesn't depend on how any app is configured.

**Entering** (`radio listen-only on`; watch does this automatically after tuning):
1. Tune the radio (frequency and mode) through rigctld. This is the last CAT command of the slot.
2. Create the flag file `$XDG_RUNTIME_DIR/radio/listen-only` (JSON: owner, since).
3. **Stop rigctld.** Its `ConditionPathExists=!…listen-only` (4.2) then stops systemd from starting it again for any reason, including a udev replug. No program using Hamlib NET rigctl can send any CAT command, PTT included.
4. **Switch the DE19 card to its input-only PipeWire profile.** The radio's playback node no longer exists, so no program can send audio to the radio. That also means VOX can't be triggered from the PC.
5. **Verify before recording:**
   - rigctld is inactive and nothing is listening on port 4532;
   - the DE19 has no playback node;
   - no process holds `/dev/xiegu-cat` open (checked by scanning `/proc/*/fd`).
   If any check fails, the slot is aborted, listen-only **stays on**, and an alarm is logged and sent as a desktop notification.

**During the slot:** a monitor loop re-runs the checks every few seconds. It re-applies the input-only profile if the card reappears after a USB drop, since a replug restores the default profile. rigctld stays blocked throughout, so even during that brief window nothing can key the radio.

**Leaving** (`radio listen-only off`, or the end of the slot): restore the duplex profile → remove the flag → start rigctld → `radio check --quick`.

**Fails safe:** if the tool crashes or the laptop loses power mid-slot, the station is left *unable to transmit*. The flag lives in `$XDG_RUNTIME_DIR`, so it is cleared on logout or reboot, and normal operation resumes from a clean state. `radio status`/`check` show "listen-only active". `radio listen-only off` or `radio mode …` restores normal operation.

**Code-level layer:** the watch module's rig client only has read and tune methods, so no PTT command exists in that code path. A unit test asserts this.

**Residual risk (documented, out of scope):**
- the radio's own mic/front-panel PTT;
- a program deliberately set up to bypass rigctld and open the serial port directly. This is detected at slot start and by the monitor loop. It is a misconfiguration, not a normal state.

> Operating note in `OPERATING.md`: JS8Call auto-reply/relay and heartbeats transmit, so use them only while attended. Unattended collection is done by watch, which can't transmit.

### 7.2 Coordination
- The lock file `$XDG_RUNTIME_DIR/radio/lock` holds JSON: owner, PID, since.
- A manual `radio mode` always wins: it stops a running watch.
- A watch **skips** its slot (and logs why) if the lock is held, **or if any other app has a stream on the `xiegu-radio` node**. That catches apps started outside the tool.
- Scheduling uses **one** systemd user timer (`radio-watch.timer`, every minute or on boundaries, `Persistent=false`), which runs `radio watch tick`. The tick reads `watch.json` and starts any slot that is due. No timers are generated.

### 7.3 Recording and decoding (decided: A + C; no GUI decoding during watches)
No apps run during a watch. **Every watch records**, and decoding is headless.

**Recording**
- One `pw-record` capture stream from `xiegu-radio` (12 kHz, mono, 16-bit, which is what `jt9`/`wsprd` expect) is piped into the `radio` watch process.
- That process writes **segment files** under `local/recordings/YYYY-MM-DD/<watch>/`.
- **The segment length is configurable, with a sane default:**
  - `segment_minutes` can be set per watch in `watch.json`;
  - otherwise `recording.segment_minutes` in `station.json` applies;
  - otherwise the built-in default of **10 minutes** applies.
  - Valid range: 1–60 whole minutes. Segments are aligned to UTC minute boundaries, so FT8/FT4 cycles are never split across files. For even-minute lengths, WSPR periods aren't split either. The default of 10 satisfies both.
- Decode windows are fixed by each protocol (FT8 15 s, FT4 7.5 s, WSPR 2 min) and are independent of the segment length.
- **Storage format: FLAC** (decided). It is lossless, so decoding quality is identical to WAV, and it is smaller.
  - At 12 kHz mono 16-bit, WAV is about 86 MB/hour. FLAC is typically 30–50% smaller. The exact ratio depends on signal level and band noise, and will be measured during the build to set the default `max_total_gb`.
  - Encoding and decoding use the `flac` command-line tool, which is small and packaged by every target distro.
  - Live decoding (A) never waits on FLAC: it decodes short temporary WAV windows in `$XDG_RUNTIME_DIR`.
  - Replay and re-decode (C1, C2) expand a FLAC segment to a temporary WAV first.
  - One format for everything (digital modes, voice, broadcasts) keeps the code to one path.

**A. Live, headless:** for watches with `decode` = `ft8`, `ft4` or `wspr`.
- The watch process cuts protocol windows from the live stream and runs `jt9`/`wsprd` on each.
- Decodes are appended to `intel/YYYY-MM-DD/<watch>/decodes.jsonl` within seconds.
- No GUI, and it works with the screen locked.

**C1. Afterwards, headless (automatic):** `radio decode --pending` runs after each slot ends.
- It decodes any saved segment whose live decode failed, fell behind, or wasn't requested. It can also re-decode at a deeper setting.
- It runs faster than real time.
- `radio decode <recording>` does the same on demand.

**C2. Afterwards, attended replay (on demand):** for modes with no command-line decoder, such as Olivia/MFSK/PSK, WEFAX, NAVTEX, and JS8 unless the check below succeeds.
- `radio decode --replay <recording> --into <app>`:
  1. turns on listen-only;
  2. plays the recording into the `radio-replay` virtual source;
  3. **re-points the running app's audio input to it through PipeWire routing** (no app config is edited);
  4. puts everything back afterwards.
- Replay runs in real time.
- Simpler alternative, documented: fldigi and WSJT-X can open WAV files themselves (fldigi: *File → Audio → Playback*; WSJT-X: *File → Open*).

**[VERIFY]** Whether JS8Call's bundled decoder (derived from `jt9`) can decode WAV files from the command line. If it can, JS8 moves into A and C1 and becomes fully headless.

**Voice and broadcast recordings:** watches with `decode` = `none` produce the same FLAC segments, for listening with `radio intel play` (through `pw-play`). No transcription; out of scope.

**Retention (user-configurable in `station.json` → `recording`):**

| Setting | Default | Meaning |
|---|---|---|
| `retention.max_days` | 30 | Recordings older than this are deleted |
| `retention.max_total_gb` | 20 | When all recordings together exceed this, the oldest are deleted until they're under it |
| `min_free_gb` | 5 | Safety floor: a watch won't start, and a running one stops cleanly, if free disk space drops below this |

- **Both limits apply; whichever is hit first wins.** Setting either one to `null` disables it. At least one must be set, which config validation enforces.
- **Pruning order when over the size cap:** oldest *already-decoded* segments first. If it is still over the cap, the oldest of any kind are deleted, with a WARN logged that undecoded audio was removed.
- **When pruning runs:** after every watch slot, once a day from the watch timer, and on demand with `radio recordings prune` (`--dry-run` shows what would be deleted).
- **Exemptions:** `radio recordings keep <file>` moves a recording into `local/recordings/kept/`, which retention never touches. Kept recordings still count toward `radio recordings usage`.
- **Not subject to retention:** decodes, messages and images in `local/intel/`. They are small text and image files, kept indefinitely.
- `radio check` WARNs when recordings are above 90% of `max_total_gb` or free disk is near `min_free_gb`.

### 7.4 Intel archive
- When a slot finishes (or a mode session closes), output is collected from the paths in `apps.json` into `local/intel/YYYY-MM-DD/<source>/`. The sources include JS8Call, fldigi/flmsg/flamp received files, the Pat mailbox, WEFAX images and decodes.
- `radio intel digest` writes or updates `intel/YYYY-MM-DD/DIGEST.md`: counts, the latest messages and new images.
- Unread state is a simple JSON file. The unread count shows in `radio status`.

### 7.5 Notifications
- Desktop notifications use `notify-send` (libnotify). This works on any desktop with a notification daemon, including Omarchy's.
- **Direct messages: on by default.** Disable with `station.json` → `notifications.direct_messages: false`. A notification fires when collected intel contains:
  - a JS8 message addressed to your callsign;
  - new Winlink mail in Pat's inbox;
  - an FT8/FT4 decode that calls your callsign.
  Each fires once per message, tracked in the unread-state file, and shows the sender, time and the first line.
- **Safety alarms are always on** and can't be disabled: listen-only verification failures, a process holding the CAT port, and a watch stopped for low disk.
- With no notification daemon (e.g. headless), notifications are skipped silently. Everything is still in `radio status`, the digest and the log.

---

## 8. Setup, rollback and dependencies

### 8.1 Setup manifest and baseline
`system/manifest.json` lists every action. Each action type knows how to **apply**, **check** and **undo**:

| Action type | Baseline record (first run only) | Undo |
|---|---|---|
| `file` (udev rule, units, WirePlumber/PipeWire/chrony drop-ins) | Original file copied to `local/baseline/files/…`, or "absent" | Restore the original or delete |
| `service` (enable/disable, system or user) | Previous enabled/active state | Restore the state |
| `package` | Whether each package was already installed | Remove only the packages setup installed (asks; `--keep-packages` skips) |
| `binary` (upstream download) | Absent | Delete |
| `venv` (uv project environment + extras) | Absent | Delete |
| `symlink` (`~/.local/bin/radio`) | Absent or previous target | Restore |

- The **baseline is written once**, to `local/baseline/`, on the first `radio setup`. It is never overwritten.
- Each later run appends a record to `local/baseline/setup-log/`.
- `radio undo` must be run **before** deleting the repo. `README.md` and `radio --help` say so.
- `radio setup --dry-run` prints exactly which files, services and packages would change, as a diff.
- Root-owned changes are made through individual `sudo` calls, which the tool shows as it runs them. The tool itself never runs as root, so no root-owned files end up in `$HOME`.

### 8.2 Rollback levels
| To undo… | Do |
|---|---|
| A station data change (frequency, location, watch) | `radio restore local --from <snapshot>` |
| An app config change | `radio restore <app> --from <snapshot>` |
| A tool update | `radio update --to <previous-version>`: checks out that tag, then runs `radio setup`, which converges the system to that version's manifest. `local/` is untouched by git; if the schema has changed, the pre-update snapshot of `local/` is restored too. |
| **Everything, back to the original system** | `radio undo`. Then optionally delete the repo. |

Verification includes `radio setup` → `radio undo` on a fresh VM with a diff of `/etc` and `~/.config` before and after. The result must be identical (Part 12).

### 8.3 Dependencies (decided)
Goal: as few moving parts as possible, with nothing the user has to babysit.

1. **Distro packages for almost everything.** `deps.json` maps each *logical* dependency to the package name per distro family (arch / debian / fedora), plus the **command that proves it works**:
   ```json
   { "wsjtx": { "check": "jt9 --help", "arch": "wsjtx", "debian": "wsjtx", "fedora": "wsjtx" } }
   ```
   - `radio setup` reads `/etc/os-release` (`ID`, `ID_LIKE`) and installs with the native package manager.
   - On Arch, packages only in the AUR (e.g. JS8Call, flmsg, flamp) use `paru` or `yay` if present. Otherwise setup prints the exact commands.
2. **Upstream binaries only where distros don't package them.** For now that is Pat and ardopcf; both ship single prebuilt Linux binaries.
   - `deps.json` records each one's version, URL and **sha256**.
   - Setup downloads it, verifies it, installs it to `~/.local/share/radio/bin/`, and keeps a copy in `local/cache/` for offline reinstall.
   - These are pinned by nature: they change only when `deps.json` changes, through a tool commit.
3. **Python dependencies through uv.** Dev tools and optional extras such as `meshtastic` are locked in `uv.lock` and installed into the project venv. Their exact versions are reproducible and change only through a commit.
4. **No package pinning (holds) on distro packages.** On rolling distros like Arch, holding hamlib or wsjtx while their libraries update is an unsupported partial upgrade and *causes* breakage. Fixed-release distros already keep versions stable.
5. **Detect instead of pin.** After a successful `radio deps verify`, the versions of every dependency are recorded in `local/versions.json` as the **last known-good set**.
   - The next `radio check` WARNs when any of them changed ("hamlib 4.6.2 → 4.7.0 since last known-good; run `radio deps verify`").
   - Recovering from a bad update uses the distro's own tools: Snapper or Timeshift snapshot, or a package-cache downgrade. These steps are documented in `TROUBLESHOOTING.md` and are not automated.
6. The tool checks for **commands, not package names**. If you install WSJT-X some other way and `jt9` works, that is accepted.

**Verifying that dependencies work together: `radio deps verify`.** This is a functional self-test that needs no radio and no internet. It tests what the tool actually uses, not just whether something is installed:

| Dependency | Functional test |
|---|---|
| Hamlib | Start a throwaway `rigctld` with Hamlib's built-in **dummy rig** on a spare port, then round-trip set/read frequency, mode and PTT through the tool's own rig client |
| PipeWire | Create a temporary null sink, record 1 s from its monitor with `pw-record` at 12 kHz mono, and check the WAV format |
| flac | Encode a reference WAV to FLAC and back; the result must be **bit-identical** |
| libnotify | `notify-send` is present (WARN only, since notifications are optional) |
| WSJT-X decoders | Decode bundled **reference recordings** (`tests/fixtures/`: a known FT8 window and a WSPR period) with `jt9`/`wsprd`, and compare against the expected decodes |
| Pat, ardopcf, uv | Checksum matches `deps.json`; the binary runs and reports the expected version |
| chrony, gpsd | Daemon reachable; `chronyc tracking` parses |
| Python extras | Each venv package imports at its locked version |

- `deps.json` also records a **tested-with** version set: the versions the tool was last developed and verified against.
- `radio deps list` shows three columns per dependency: *installed / last known-good / tested-with*. Drift is visible at a glance.
- `radio check` runs only the quick checks (presence + version drift). The full `radio deps verify` runs after setup, on demand, and whenever drift is detected.
- The test fixtures are small and checked into the repo. Where samples can't be redistributed because of their license, recordings made during the build are used instead.

---

## 9. Location and time

### 9.1 Location: `radio grid auto` fallback chain (order decided; internet method open, see O2)
Sources are tried in the order set in `station.json` (default below). The first success is shown with its **source and estimated accuracy**, and it is saved as the active profile only after you confirm (`--yes` skips the prompt).

Decided order: **most accurate local source first, internet only when no device is attached, then manual.**

1. **USB GPS through gpsd** (if attached and it has a fix). Reads the fix from gpsd's local socket (stdlib JSON over TCP). Best accuracy, no dependencies beyond gpsd.
2. **Meshtastic node over USB** (if attached and it has a GPS fix). Reads the node's own position.
   - **Method:** the `meshtastic` Python library, installed by `radio setup --with meshtastic` into the uv venv.
     - It opens the node's USB serial port, reads the local node's position and GPS time, then **releases the port right away**, so other Meshtastic clients aren't blocked.
     - It works on any GPS-equipped node, with no firmware changes.
   - **Your devices:**
     - **Heltec V4** (ESP32-S3);
     - **RAK WisBlock**, most likely the RAK4631 nRF52840 core with a GPS module.
     Both show up as USB serial devices (usually `/dev/ttyACM*`) and are supported by the library.
   - **Multiple nodes:** `station.json` can name a preferred node (`"meshtastic": {"port": null, "prefer": null}`). Otherwise the first node with a valid fix wins.
   - **Device detection:** a Meshtastic node is told apart from the DE19 by USB ID. The DE19 always has its own `/dev/xiegu-cat` symlink, so the two can't be confused.
   - **[VERIFY] position precision:** confirm that the local serial API returns full-precision coordinates. Meshtastic's per-channel *position precision* setting limits what is *broadcast* on the mesh; check that it doesn't also truncate the local readout.
   - **Rejected alternative:** the serial module's NMEA output read directly by gpsd. It only reaches USB on some devices (e.g. the SenseCAP T1000-E) and takes over the USB console, so it isn't general.
3. **Internet: IP geolocation** (decided).
   - A single HTTPS request with stdlib `urllib` to the endpoint in `station.json` → `internet_location_url`. Changing provider is a config edit, and the default provider is chosen in the design doc.
   - It needs no API key and no extra dependency, and has a short timeout so offline use never stalls.
   - The result is labelled **"approximate (city-level)"**. It is often good enough for the 4-character on-air grid, but rarely for the 6-character grid. It can be badly wrong behind a VPN, mobile hotspot or satellite internet; the confirmation prompt says so.
   - Privacy: the provider sees your public IP address and nothing else. `README.md` states this.
   - This source is used only when no GPS device is attached.
4. **Manual / saved.** `radio grid set 38.9,-77.0`, `radio grid set AA00aa`, or `radio grid set <profile>`. This always works and is the offline fallback.

- Apps get the grid from you, following the `SETUP.md` checklist; the tool never writes app configs.
- `radio grid show` prints the 6-character grid (for propagation tools) and the **4-character on-air grid** (OPSEC), ready to paste.

### 9.2 Time: chrony does the work
- **Online:** NTP, automatic.
- **USB GPS:** gpsd SHM refclock, automatic (NMEA time is about ±0.1 s, fine for FT8/JS8).
- **Meshtastic:** `radio time sync meshtastic` does a one-shot `chronyc settime` from the node's GPS time. This is coarse (whole seconds), but good enough to get FT8/JS8 decoding again.
- **Manual:** `radio time set HH:MM:SS`, timed against WWV/WWVH/CHU by ear.
- Between corrections, chrony's drift file keeps the clock close for days offline, and JS8Call's built-in drift correction absorbs small errors.
- `radio check` reports the offset and its source.

---

## 10. Documentation

### 10.1 Files
In `docs/`, generic and shareable:

| File | Contents |
|---|---|
| `README.md` | Start here: what it is, architecture diagram, the 10 commands you need, design decisions (why rigctld owns the radio, why CAT PTT, why the 4-character grid on air, why no pinning, why watch can't transmit), glossary, and an **Offline preparedness** note recommending Kiwix with ZIMs of your choice (ArchWiki, Amateur Radio Stack Exchange, etc.) |
| `SETUP.md` | Hardware identification, `radio setup`, a per-app settings checklist (one normal profile per app), level setting, RF hygiene. Each setting comes with its *reason*. |
| `OPERATING.md` | Net procedures (JS8 @groups, relay), message forms (ICS-213), Winlink, WEFAX, watches, band conditions, phonetics and Q-codes, emergency stuck-PTT procedure |
| `TROUBLESHOOTING.md` | Organized **by symptom**. Each entry: *Symptom → Likely cause → Check (command + expected output) → Fix*. Seeded from real faults found during the build. |

In `local/` (private): `NOTES.md`, covering radio menu settings (CI-V address, baud, VOX off), local nets and schedules, and anything specific to your station.

### 10.2 `radio docs`
- `radio docs`: opens `README.md` in `$PAGER` (`less`).
- `radio docs open <topic>`: jumps to a file or heading, matched by plain words, e.g. `radio docs open cat not responding`.
- `radio docs search <words>`: **plain-word search, no regex.**
  - Case-insensitive; a section matches when it contains all the words.
  - Results are grouped as `file › heading`, with line numbers and a context line.
  - Searches `docs/` and `local/NOTES.md`.
- `radio docs binder`: builds one print-ready PDF from all the docs plus `NOTES.md`, with a table of contents and the date and git commit in the footer.
  - Uses `pandoc` with the `typst` PDF engine: two optional, widely packaged dependencies, and no LaTeX install.
  - Fallback: a single self-contained HTML file to print from a browser.
- **Later, only if needed:** `radio docs site`, a static localhost HTML site built from the same Markdown with pandoc.

### 10.3 Keeping docs current
- **Definition of done** for each build step: the `SETUP.md` section is written; any fault met is added to `TROUBLESHOOTING.md`; changes are committed.
- Error messages from `radio` name the troubleshooting heading, e.g. `FAIL: rigctld not answering → radio docs open cat not responding`.
- A unit test checks that every heading referenced in the code exists in the docs.
- **Paper:** a printed binder plus a laminated quick card (key frequencies, `radio mode` names, stuck-PTT procedure, `radio undo`).
- **Quarterly offline drill:** unplug the network, introduce a fault (wrong CI-V address, radio set as the default sink, clock 2 s off), fix it using only the docs, then improve the docs.

---

## 11. Status and desktop integration

`radio status --json` is the stable interface. Example:
```json
{ "radio": "connected", "freq_hz": 7078000, "mode": "USB", "ptt": false,
  "owner": "mode:js8", "watch": { "running": false, "next": "wefax-morning 14:00Z" },
  "grid": { "six": "AA00aa", "on_air": "AA00", "source": "manual" },
  "clock": { "offset_s": 0.04, "source": "NTP" },
  "check": "pass", "intel_unread": 3 }
```
- **Optional Omarchy widget** (`extras/omarchy-widget/`): a thin bar widget that polls `radio status --json` every few seconds and shows an icon state: dimmed / normal / accent (watch) / red (TX), plus an unread badge.
  - Its popup buttons only call `radio` commands.
  - It holds no state and owns no devices.
  - It is installed only on Omarchy, through `radio setup --with omarchy-widget`.
- Any other status bar (Waybar, etc.) can use the same JSON.

---

## 12. Execution order
0. **Skeleton:**
   - The repo with `pyproject.toml`/uv, the Python package, the `argparse` CLI, the fake-rigctld test harness, the docs skeleton and `radio docs`;
   - `templates/` and the `.gitignore`d `local/`;
   - the dev toolchain and CI from Part 15 (`uv run dev check`, pre-commit hooks, the GitHub Actions workflow), in place **before** any feature code, so every later step is held to the same checks.
1. **Hardware identification** (radio plugged in): find the USB IDs, serial port, audio card and **its duplex and input-only profiles**, CI-V address/baud and Hamlib model → fill in `local/station.json`.
2. **`radio setup` core:**
   - manifest engine with baseline and undo;
   - udev rule, rigctld unit, WirePlumber rule;
   - CAT read/set test, then PTT test **into a dummy load**.
3. **Audio levels** (`SETUP.md` procedure), then **`radio listen-only`** and its safety tests (Part 13).
4. **chrony + gpsd**, then `radio time` and `radio grid` (manual → gpsd → Meshtastic → internet).
5. **Core apps** through `deps.json`, plus **`radio deps list/verify`** with reference fixtures. Configure each app by hand per `SETUP.md`, then `radio backup`.
6. **`radio check`, `radio status`, `radio tune`, `radio mode`.**
7. **`radio watch` + `radio decode` (A, C1, then C2) + `radio intel`.**
8. **`radio diag`, `radio docs search/binder`**, then the troubleshooting seeding pass.
9. Optional Omarchy widget; optional-tier apps (VARA, QSSTV, FreeDV, Direwolf, voacapl, GridTracker2).
10. **Cross-distro test:** `setup → check → undo` on fresh Fedora and Debian/Ubuntu VMs, plus Arch.
11. First offline drill. Fix the gaps it reveals. Print the binder.

## 13. Verification
- **CAT and PTT:**
  - `radio tune js8-40m` moves the radio. Changing frequency in any app is reflected in `radio status`.
  - PTT keys and unkeys from JS8Call and fldigi into a dummy load.
  - A desktop notification sound does **not** reach the radio.
- **Plug/unplug:** rigctld starts and stops with the DE19. No group membership is needed.
- **Listen-only safety** (dummy load attached, all tests with `radio listen-only on`):
  - JS8Call, WSJT-X and fldigi left running in their **normal** profiles: pressing TUNE/TX in each does **not** key the radio. CAT fails to connect, and no radio output device exists.
  - `systemctl --user start rigctld` is refused while the flag exists.
  - Unplugging and replugging the DE19 mid-slot: rigctld stays down, and the input-only profile is re-applied within seconds.
  - Killing the watch process mid-slot leaves the station listen-only (fails safe). `radio listen-only off` restores normal operation and a passing `radio check`.
  - A process holding `/dev/xiegu-cat` open makes `radio listen-only on` abort with an alarm.
  - Starting `radio mode` during a watch takes over cleanly. Starting an external app on the radio node makes the next watch slot skip, with a logged reason.
- **Recording and decoding:**
  - A 10-minute test watch on 20 m FT8 with `segment_minutes: 5` produces two UTC-aligned FLAC segment files and live decodes in `intel/` within seconds.
  - With no `segment_minutes` set anywhere, the 10-minute default applies. An invalid value (0, 61, 2.5) is rejected with a clear validation error.
  - `radio decode --pending` decodes a segment whose live decode was disabled.
  - A recorded WEFAX/Olivia segment is decoded through `--replay --into fldigi`.
- **Retention** (unit-tested with fake file trees and an injected clock and disk-free value, then checked once for real):
  - Files older than `max_days` are pruned.
  - Exceeding `max_total_gb` prunes decoded segments oldest-first before any undecoded ones.
  - `kept/` is never touched.
  - `prune --dry-run` deletes nothing.
  - Dropping below `min_free_gb` stops a running watch cleanly and raises an alarm.
- **Notifications:**
  - A JS8 directed message or an FT8 decode calling your callsign produces exactly one desktop notification.
  - With `notifications.direct_messages: false` there are none, but safety alarms still appear.
- **Dependencies:**
  - `radio deps verify` passes offline with no radio attached: dummy-rig round-trip, null-sink recording, reference FT8/WSPR decodes, checksums.
  - After a distro update changes hamlib's version, `radio check` WARNs, and `radio deps verify` re-establishes the known-good set.
- **Location:** `radio grid auto` falls through gpsd → Meshtastic (Heltec V4, then the RAK) → internet → manual as each one is removed, showing the source each time. The Meshtastic port is released after each read.
- **Time:** with the network off and the clock shifted 3 s, `radio time set` or a Meshtastic sync brings the FT8 DT back within ±1 s.
- **Check:**
  - all PASS when connected;
  - the expected FAIL lines with the DE19 unplugged, or with the radio forced to be the default sink;
  - `radio mode` refuses on FAIL unless `--force`;
  - a version change triggers the WARN.
- **Rollback:**
  - `radio setup` is idempotent: a second run changes nothing.
  - `radio undo` on a fresh VM restores `/etc` and `~/.config` byte-for-byte, and the services to their prior state.
  - `git status` never shows anything under `local/`, and a `git checkout` of an older tag leaves `local/` untouched.
- **Docs:**
  - `radio docs search hamlib error` finds the relevant troubleshooting entry.
  - `radio docs binder` produces a PDF.
  - A drill fault is fixed using only the docs.
- **Offline:** unplug the network, reboot, `radio mode js8`: everything comes up.
- **Tests and quality:**
  - `uv run dev check` passes locally with no radio attached;
  - the GitHub Actions matrix passes on all four distros;
  - coverage meets the Part 15.1 targets, including 100% branch coverage on the safety-critical modules.

---

## 14. Decisions log and remaining open items

### Decided
| # | Decision |
|---|---|
| D1 | One repo. Private data lives in the git-ignored `local/` folder, protected by snapshots (3.1). |
| D2 | Watch safety through a system-wide **listen-only state**: rigctld stopped and blocked, DE19 switched to its input-only profile. No per-app profiles (7.1). |
| D3 | flrig dropped. rigctld serves every Hamlib-capable app, including ones run outside the tool (5.1). |
| D4 | Dependencies: distro packages + checksummed upstream binaries + uv-locked Python extras. No holds. Version-drift detection + `radio deps verify` functional self-test (8.3). |
| D5 | Decoding: A (live, headless) + C (afterwards: headless automatic, or attended replay). No GUI decoding during watches. Recording segment length configurable (7.3). |
| D6 | Location order: USB GPS → Meshtastic → internet → manual (9.1). Meshtastic through the Python library; devices: Heltec V4 and RAK WisBlock. |
| D7 | The tool never edits other apps' config files. Docs are Markdown with plain-word search and binder export. Kiwix/ZIM is left to the user, with a recommendation in the README. |
| D8 | Internet location uses IP geolocation through a configurable HTTPS endpoint. It is labelled approximate and always confirmed before use (9.1). |
| D9 | All recordings are stored as FLAC (lossless, smaller than WAV) through the `flac` command-line tool. Temporary WAV is used only for decoding (7.3). |
| D10 | Recording length is configurable, default 10 min. Retention is controlled by `max_days` and `max_total_gb` (whichever is hit first), plus a `min_free_gb` safety floor (7.3). |
| D11 | Desktop notifications for direct messages are on by default and can be turned off. Safety alarms are always on (7.5). |
| D12 | Python ≥ 3.13 (1, 6.1). |
| D13 | Dev toolchain: uv, ruff, mypy (`--strict` to start; any relaxation is per-module and recorded with a reason), pytest + pytest-cov, pip-audit, gitleaks, private-data guard, pre-commit, `uv run dev check` (15.1). |
| D14 | CI on GitHub Actions: distro matrix (Arch, Fedora, Debian, Ubuntu) run in parallel as container jobs (15.2). |
| D15 | Semantic versioning, git tags, hand-written `CHANGELOG.md`, `radio update` with rollback, schema migrations for `local/` (15.3). |

### Still open
- **O2. Default IP geolocation provider** (design doc): HTTPS, no API key, stable response format.

### To verify during the build
- **V1.** Whether JS8Call's bundled decoder can decode WAV files from the command line (it would make JS8 fully headless).
- **V2.** Whether the Meshtastic local serial API returns full-precision position on both nodes.
- **V3.** The DE19's PipeWire input-only profile exists, and switching profiles is reliable across a USB replug.
- **V4.** Re-pointing a running app's input stream through PipeWire routing works for fldigi and JS8Call (attended replay, C2).
- **V5.** Hamlib model, CI-V address and baud for the X5105 with the DE19.
- **V6.** A headless PipeWire can be started inside the CI containers, so the PipeWire self-test runs in CI. If not, that test is skipped in CI and covered by the VM release check.

---

## 15. Development toolchain and lifecycle

### 15.1 Toolchain
All dev tools are uv-managed **dev dependencies**, locked in `uv.lock`. None of them ship to users; the runtime stays stdlib-only.

| Concern | Tool | Policy |
|---|---|---|
| Environments, locking, Python version | **uv** | `requires-python = ">=3.13"`; `.python-version` for local dev |
| Lint + format | **ruff** (lint + format) | A broad rule set, including `S` (security, the bandit rules), `B`, `UP` and `SIM`. Formatting is never debated. |
| Type checking | **mypy `--strict`** | Start strict. If a check proves unreasonable, relax it **per module** in `pyproject.toml`, with a comment giving the reason. **Safety-critical modules are never relaxed** (listen-only, rig client, retention, setup/undo). The relaxation list is reviewed at each minor release. |
| Tests | **pytest** | Fake rigctld server, `pw-dump` fixtures, an injected clock and disk-free values, reference FT8/WSPR recordings. Tests needing hardware are marked `@pytest.mark.radio` and excluded by default. |
| Coverage | **pytest-cov** | Branch coverage, at least **85% overall**. **100% branch coverage** on the safety-critical modules, enforced as a separate `coverage report --include=… --fail-under=100` step. |
| Dependency vulnerabilities | **pip-audit** (on `uv export` output) | Covers the dev dependencies and the optional extras (e.g. `meshtastic`) |
| Secrets | **gitleaks** | pre-commit hook and CI |
| Private data | **private-data guard** (small script in `tools/`) | Blocks commits that touch `local/`, or that contain coordinates or a callsign other than the template placeholders |
| Non-Python files | `systemd-analyze verify` (units); JSON template validation; docs-heading test | Catches mistakes outside the Python code |
| Hooks | **pre-commit** | ruff, mypy, gitleaks, private-data guard, fast tests |
| One command | **`uv run dev check`** (`tools/dev.py`) | Runs exactly what CI runs: lint, format check, types, tests with coverage gates, audits, file validators |

**Not adopted for now** (can revisit): Hypothesis property tests, docs spell-check, CodeQL.

Developer docs live in `CONTRIBUTING.md`: dev setup (`uv sync`), `dev check`, how to run hardware tests, and the release checklist (15.3).

### 15.2 CI: GitHub Actions
- **Workflow `ci.yml`**, triggered by pull requests and pushes to `main`. `main` is branch-protected: CI must be green before merging.
- **Job `quality`** (runs once, on `ubuntu-latest`): ruff, mypy, gitleaks, private-data guard, pip-audit, file validators.
- **Job `test`: a distro matrix that runs in parallel.**
  - GitHub's hosted Linux runners are Ubuntu only. Each distro therefore runs as a **container job** on those runners, using the official images: `archlinux:latest`, `fedora:latest`, `debian:trixie`, `ubuntu:26.04`.
  - The result is the same as native runners: one parallel job per distro.
  - Each job:
    1. installs that distro's packages through the tool's own `deps.json` logic (`radio setup --deps-only`, which dogfoods the real install path);
    2. runs `pytest` with the coverage gates;
    3. runs `radio deps verify --ci` (dummy-rig round-trip, reference FT8/WSPR decodes, the FLAC round-trip, upstream binary checksums, and the PipeWire test if V6 succeeds).
  - Tests run on **each distro's own Python** (uv set to prefer the system interpreter). This covers the 3.13 floor (Debian 13) up to the newest (Arch, Fedora).
  - CI installs only what the tests exercise (hamlib, wsjtx, flac, etc.). GUI apps and AUR-only packages aren't needed in CI.
- **What CI can't test:** udev, systemd user units, logind `uaccess`, real audio devices and the radio. These are covered by the **release checklist** (15.3): VM tests plus hardware tests.
  - Future option: automate the VM setup → undo test in Actions using KVM on the Linux runners.
- **Supply-chain hygiene:**
  - actions are pinned to commit SHAs;
  - Dependabot updates `uv.lock` and the action versions weekly, and each update goes through the same CI.
- **Workflow `release.yml`**, triggered by a `vX.Y.Z` tag: runs CI again, then creates a GitHub Release whose notes are that version's `CHANGELOG.md` section.

### 15.3 Versioning, releases and updates
**Semantic versioning.** The version is defined once, in `pyproject.toml`, and shown by `radio --version`.

| Bump | When |
|---|---|
| **MAJOR** | A breaking CLI change, or a `local/` schema change that can't be migrated automatically |
| **MINOR** | New features; schema changes that migrate automatically; dropping a distro release that is already end-of-life upstream |
| **PATCH** | Bug fixes and doc fixes only |

- **Changelog:** `CHANGELOG.md`, hand-written in Keep a Changelog style. Every user-visible change adds an entry in its PR.
- **Deprecations:** a renamed command or config key keeps working, with a warning, for the rest of that major version. It is removed in the next MAJOR.

**Release checklist** (in `CONTRIBUTING.md`):
1. CI green on `main`.
2. VM tests: `radio setup → check → undo` on fresh Arch, Fedora and Debian/Ubuntu VMs, with the byte-for-byte restore check (Part 13).
3. Hardware tests (`pytest -m radio`), radio into a dummy load: CAT, PTT, listen-only safety suite, one live FT8 watch.
4. Update the **tested-with** versions in `deps.json` from the hardware-test machine.
5. Finalize the `CHANGELOG.md` section, bump the version, and tag `vX.Y.Z`. Signed tags are recommended. `release.yml` publishes the release.

**User-side updates: `radio update`**
- It refuses to run while a watch or `radio mode` is active.
- Steps:
  1. fetch tags;
  2. show the changelog between the current and target versions and ask for confirmation;
  3. snapshot `local/`;
  4. check out the target tag;
  5. run `radio setup`, which migrates schemas and converges system files;
  6. run `radio deps verify`.
- If any step fails, it prints the exact rollback command.
- `radio update --to <version>` moves to any release, older or newer. Going back to a version with an older schema restores the matching pre-update snapshot of `local/`.

**Schema migrations**
- Each `local/*.json` carries a `schema_version`.
- Migrations are small, pure functions (`v1 → v2`, `v2 → v3`, …), each unit-tested against fixture files of the old format.
- They run only forward. Going backward always uses snapshots, never reverse migrations.

**Maintenance cadence**
- Weekly: Dependabot PRs for `uv.lock` and actions.
- Quarterly: review upstream releases (Hamlib, WSJT-X, JS8Call, fldigi, Pat, ardopcf) and the open `TROUBLESHOOTING.md` gaps. Refresh the tested-with versions.
- Yearly: review the supported distro list (Part 1) and remove releases that are end-of-life upstream.
- Branching: trunk-based, short-lived feature branches merged by PR into an always-releasable `main`.
