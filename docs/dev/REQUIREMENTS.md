# rigwarden: Requirements

> **What rigwarden must do.** Each requirement has an ID that the design, the implementation
> plan, issues, tests and the release checklist refer to. Acceptance criteria live **only here**.
> How things work is in [`DESIGN.md`](DESIGN.md); why they were chosen is in
> [`DECISIONS.md`](DECISIONS.md).
>
> Changes to this file are rare and deliberate: add new IDs, never renumber, and mark removed
> requirements as *Withdrawn* rather than deleting them.

## 1. Purpose
rigwarden turns a Linux laptop into an HF station that is easy to operate, works fully offline,
and can listen unattended **without any possibility of transmitting**. One background service
owns the radio, every application shares it, and a single command (`rigwarden`) sets up, checks,
operates and maintains the station.

Any Hamlib-supported radio with USB audio and CAT control is in scope. The **Xiegu X5105 with
the DE19 data interface** is the reference (tested) configuration.

## 2. Conventions
- **Priority:** *Must* (required for its target release), *Should* (planned for its target, may
  slip), *Could* (only if time allows).
- **Target:** `1.0` (part of the first stable release) or `Later` (after 1.0).
- Acceptance criteria are written to be testable. Those needing real hardware are marked
  **[HW]** and run from the release checklist (radio into a dummy load). The rest run in CI.

## 3. Scope

### 3.1 Users
- Licensed amateur radio operators who use Linux, from comfortable beginners to experienced.
- Preparedness-minded operators who need the station to work and be repairable with no internet.

### 3.2 Non-goals
- Supporting old or niche platforms (see N-02), or non-systemd / non-PipeWire systems.
- Replacing the operating applications (JS8Call, WSJT-X, fldigi, Pat, …). rigwarden orchestrates
  them.
- Bundling an offline reference library (Kiwix/ZIM). The README recommends it; users choose.
- Running a local AI assistant, mirroring source code or packages, or steering the clock from
  on-air decodes.

## 4. Safety requirements
These outrank every other requirement. Any conflict is resolved in favour of safety.

| ID | Requirement |
|---|---|
| **S-01** | While the **listen-only state** is active, the station must have no software path to the transmitter: no program can send a CAT command, and no program can send audio to the radio. This must hold regardless of how any application is configured. |
| **S-02** | Every unattended watch runs entirely in the listen-only state. The code that runs watches must have no ability to key the transmitter. |
| **S-03** | **Fail safe:** any failure while entering, holding or leaving listen-only (crash, power loss, USB drop, failed verification) must leave the station *unable* to transmit, never the reverse. |
| **S-04** | During normal (attended) operation, the radio's audio device must never become the default audio output, so desktop sounds can't be transmitted. |
| **S-05** | Safety alarms (listen-only verification failure, a foreign process holding the CAT port, a watch stopped for low disk) are always raised and can't be disabled. |
| **S-06** | Replay decoding (playing a recording into an application) happens only in the listen-only state. |

Residual risks outside software control (the radio's own microphone/front-panel PTT, and a
program deliberately configured to bypass rigctld) are documented, detected where possible, and
not claimed as covered.

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| **N-01 Offline** | Everything works with no network except: tool updates, dependency installation, the dependency vulnerability audit (developers only), and the internet location source. |
| **N-02 Platforms** | Runs on Linux with systemd, PipeWire with WirePlumber ≥ 0.5, and Python ≥ 3.13 on x86_64. Supported distributions: Arch and derivatives, current Fedora, Debian 13+, Ubuntu 25.10+ / 26.04 LTS. |
| **N-03 Lean runtime** | The installed tool uses only the Python standard library. Optional features that need third-party Python packages run out of process from a uv-managed environment. `python3 -m rigwarden` works even if that environment is missing. |
| **N-04 Privacy** | Personal data (callsign, locations, recordings, intel, baseline) lives only in the git-ignored `local/` folder. The tool sends nothing about the user anywhere, except the public IP address implied by an IP-location lookup, which only happens when that source is used. Shareable outputs (the `diag` summary) redact personal data. |
| **N-05 Hands off other apps** | rigwarden never edits another application's configuration files. The only write to them is an explicit, user-requested restore of a whole file from the user's own snapshot. |
| **N-06 Reversible** | Everything `setup` changes can be undone, back to the exact original state of the system. |
| **N-07 Not root** | rigwarden never runs as root. Each privileged action is a separate, visible `sudo` call. |
| **N-08 Helpful** | Every command has `--help`. Every state-changing command supports `--dry-run`. Every error names the `TROUBLESHOOTING.md` section to read. Closing other applications or deleting data asks first, unless `--yes` is given. |
| **N-09 Single sources** | Each kind of knowledge lives in exactly one place: system changes in the setup manifest, application knowledge in `apps.json`, dependencies in `deps.json`, frequencies in `frequencies.json`, radio specifics in radio profiles. |
| **N-10 Quality** | The code meets the quality gates in `CONTRIBUTING.md` (strict typing, coverage thresholds, 100% branch coverage of safety-critical modules, lint, secret and private-data scans). |
| **N-11 Performance** | Live decoding keeps up in real time on a mid-2010s laptop. Status queries return in under 1 second. |

## 6. Feature requirements

### 6.1 Foundation

#### F-01 Command-line interface
*Must · 1.0*
A single `rigwarden` command with subcommands, installed for the user without root.
- `rigwarden --help` lists every subcommand; every subcommand has `--help`.
- `rigwarden --version` prints the version from `pyproject.toml`.
- `python3 -m rigwarden` behaves identically, with no virtual environment present.
- Exit codes are consistent and documented (success, failure/FAIL, usage error, refused for
  safety or lock reasons).
- Every error message names a troubleshooting section, and a test confirms each named section
  exists in `TROUBLESHOOTING.md`.

#### F-02 Station data files
*Must · 1.0*
User data lives in JSON files under `local/` (or `$RIGWARDEN_LOCAL`), created from templates.
- First `setup` creates `local/` from `templates/` and never overwrites existing files.
- Every key has a built-in default; files only need values the user wants to change, plus
  hardware values.
- Invalid files are rejected with an error naming the file, the location within it (or the
  line and column for syntax errors) and what was expected. No partial or silent fallback.
- Every file carries a `schema_version`.
- `git status` never shows anything under `local/`.

#### F-03 Radio profiles
*Must · 1.0*
Radio-specific facts live in profiles (`profiles/radios/*.json`), selected in `station.json`.
- A profile for the X5105 + DE19 exists and is marked *tested*.
- A user can add a profile for another Hamlib radio without code changes. Profiles not verified
  on real hardware are marked *community* and `check` says so.
- Station values override profile values; profile values override built-in defaults.

#### F-04 Application registry and setup checklists
*Must · 1.0*
Knowledge about each supported application (launch command, config, log and output paths,
message formats) lives only in `apps.json`.
- Core applications are registered: JS8Call, WSJT-X, fldigi, flmsg, flamp, Pat, ardopcf.
- `SETUP.md` has a settings checklist for each core application: Hamlib NET rigctl at
  `127.0.0.1:4532`, the radio audio device, callsign and grid, with the reason for each.
- Adding an application needs an `apps.json` entry and a checklist, and no code changes unless it
  produces a new output format.

### 6.2 Setup and lifecycle

#### F-05 Hardware identification
*Must · 1.0*
`rigwarden setup identify` finds the radio's serial port and audio device and records them.
- Guided unplug/replug detection identifies the serial and audio devices that appeared, without
  the user knowing vendor or product IDs.
- It records the most specific stable match available (serial number, otherwise USB path) and
  the audio card's full-duplex and input-only profiles.
- It shows what it found and writes `station.json` only after confirmation.
- **[HW]** On the reference radio, the recorded match survives a reboot and a replug into the
  same port.

#### F-06 Setup engine
*Must · 1.0*
`rigwarden setup` makes every system change declared in the setup manifest.
- Running it twice in a row changes nothing the second time.
- `--dry-run` prints every file, service and package change it would make, as a diff, and
  changes nothing.
- The first run records the original state of everything it touches (the **baseline**) in
  `local/baseline/`; later runs never overwrite it.
- Each privileged step is shown before it runs. The tool itself never runs as root.
- `--with <extra>` installs optional extras (e.g. `meshtastic`).

#### F-07 System integration
*Must · 1.0*
Setup installs the system pieces the station needs.
- A stable device name for the radio's CAT port, accessible to the logged-in user with no group
  membership changes, with USB autosuspend disabled for the radio interface.
- A user service for rigctld that starts when the radio is plugged in, stops when it is
  unplugged, listens only on localhost, and can't start while listen-only is active.
- An audio rule that gives the radio's audio device a stable name and keeps it from ever being
  the default device (S-04).
- A virtual audio source for replay decoding.
- chrony as the time service, with NTP, a GPS reference clock and manual time setting enabled.
- gpsd enabled for hotplugged USB GPS receivers.
- One user timer for scheduled watches.
- **[HW]** With the radio plugged in: rigctld runs and answers; desktop sounds do not reach the
  radio. With it unplugged: rigctld stops.

#### F-08 Undo
*Must · 1.0*
`rigwarden undo` returns the system to the baseline.
- After `setup` then `undo` on a fresh VM, `/etc` and `~/.config` are byte-for-byte identical to
  before, and every service is back in its original state.
- Packages that setup installed are removed only after confirmation; `--keep-packages` keeps them.
- `--dry-run` shows what would be restored.

#### F-09 Dependency installation
*Must · 1.0*
Setup installs what the station needs, using each distro's own package manager.
- Supported distros are detected from `/etc/os-release`.
- On Arch, AUR-only packages are built with an installed AUR helper (`paru` or `yay`); without
  one, setup prints the exact commands.
- Applications not packaged by distros (Pat, ardopcf) are downloaded at the version in
  `deps.json`, verified against its checksum, installed for the user and cached in `local/cache/`
  so they can be reinstalled offline.
- A dependency counts as present if its *command* works, however it was installed.
- `setup --deps-only` installs dependencies and nothing else (used by CI).

#### F-10 Dependency verification and drift
*Must · 1.0*
`rigwarden deps verify` proves the dependencies work with rigwarden, with no radio and no network.
- It exercises what rigwarden actually uses: a rigctld round trip with Hamlib's dummy rig, a
  short PipeWire recording, a FLAC round trip that must be bit-identical, decoding of bundled
  reference recordings with the expected results, and checksums of upstream binaries.
- On success it records every dependency's version as the last known-good set.
- `rigwarden deps list` shows installed, last known-good and tested-with versions side by side.
- `check` warns when any version differs from the last known-good set.

#### F-11 Snapshots
*Must · 1.0*
`rigwarden backup` and `rigwarden restore` protect `local/` data and application configs, which
are not in git.
- A snapshot contains the `local/*.json` files, `NOTES.md` and every application config file
  listed in `apps.json`.
- Snapshots are taken automatically by `setup`, by `mode off`, before `restore` and before
  `update`.
- The first snapshot is kept forever; otherwise the newest N are kept (configurable).
- `restore` can restore all of `local/` data or one application's config, refuses while that
  application is running, and snapshots first.

#### F-12 Tool update and schema migrations
*Must · 1.0*
`rigwarden update` moves the tool to the latest release or to any given release.
- It refuses while a watch or operating mode is active, or if the tool's files have local
  modifications.
- It shows the changelog between versions and asks before proceeding.
- It snapshots `local/`, switches version, runs `setup` (which migrates data files forward) and
  runs `deps verify`. If any step fails, it prints the exact rollback command.
- Moving to an older release restores the matching pre-update snapshot when the data format
  changed.
- Every migration is tested against example files in the old format.

### 6.3 Operating

#### F-13 Tuning and the frequency list
*Must · 1.0*
`frequencies.json` is the single list of named frequencies.
- `rigwarden freqs list` and `freqs show <name>` display it.
- `rigwarden tune <name | Hz> [mode]` tunes the radio and confirms by reading the frequency back.
- **[HW]** `tune` moves the radio; changing frequency in any application shows in `status`.

#### F-14 Pre-flight check
*Must · 1.0*
`rigwarden check` reports PASS / WARN / FAIL lines and exits non-zero on any FAIL.
- Covers at least: radio device present; rigctld answering; radio audio device present and not
  the default; listen-only state; clock offset (WARN and FAIL thresholds); active location set;
  dependencies present and version drift; recording storage and free disk.
- `--quick` runs only the fast checks and finishes in under 1 second.
- **[HW]** All PASS with the radio connected. The expected FAIL lines appear with the radio
  unplugged, and with the radio's audio forced to be the default device.

#### F-15 Status
*Must · 1.0*
`rigwarden status` shows the live station state; `--json` gives a stable, versioned format for
status bars and scripts.
- Includes: radio connection, frequency, mode, PTT, who holds the radio (mode or watch),
  listen-only state, next and running watch, grid (6- and 4-character) and its source, clock
  offset and source, check summary, unread intel count.
- The JSON format is documented, carries a schema version, and changes only compatibly within a
  major version.

#### F-16 Operating modes
*Must · 1.0*
`rigwarden mode <name>` prepares the station for one activity (e.g. JS8, FT8, Winlink) and
starts its application; `mode off` ends it.
- Runs `check --quick` first and refuses on FAIL unless `--force`.
- Takes the radio lock; a running watch is stopped first.
- Offers to close other applications using the radio (asks first).
- Tunes the radio, then starts the application with idle sleep and lid-close suspend inhibited.
- `mode off` stops the application, releases the lock, makes sure the transmitter is unkeyed,
  and takes a snapshot.
- Mode definitions (which app, which frequency) come from `apps.json` and `frequencies.json`.

### 6.4 Unattended watch

#### F-17 Listen-only state
*Must · 1.0 · Safety-critical*
`rigwarden listen-only on|off|status` enters, leaves or reports the state required by S-01.
- Entering: tune first, then remove all CAT access and all audio output to the radio, then
  verify both are gone and no other process holds the CAT port. Any failed verification leaves
  listen-only on and raises an alarm.
- While active, rigctld can't be started by any trigger, including a radio replug.
- Leaving restores full operation and runs `check --quick`.
- The state survives a crash of rigwarden (S-03) and is cleared by logout or reboot.
- **[HW]** With listen-only on and JS8Call, WSJT-X and fldigi running in their normal profiles,
  pressing TUNE/TX in each does not key the radio.
- **[HW]** `systemctl --user start` of the rigctld service is refused while listen-only is on.
- **[HW]** Unplugging and replugging the radio while listen-only is on: rigctld stays down and
  audio output is removed again within seconds.
- **[HW]** A process holding the CAT port open makes `listen-only on` abort with an alarm.

#### F-18 Watch scheduling
*Must · 1.0*
Watches defined in `watch.json` run automatically at their scheduled times.
- One systemd user timer drives all watches; no per-watch units are generated.
- A slot starts within a few seconds of its start time, or skips if it can't start within a short
  grace period (e.g. after suspend). Missed slots are never replayed later.
- A slot is skipped, with the reason logged, if the radio lock is held, any other program is using
  the radio's audio, or free disk is below the floor.
- A manual `mode` always takes over from a running watch cleanly.
- `rigwarden watch list|run <name>|stop|enable|disable` manage watches by hand.
- Watches run while the user is logged in; the screen may be locked.

#### F-19 Recording
*Must · 1.0*
Every watch records the radio's received audio to FLAC segment files.
- Segment length is configurable per watch and station-wide, from 1 to 60 whole minutes, with a
  default of 10. Invalid values are rejected by validation.
- Segments are aligned to UTC minute boundaries.
- **[HW]** A 10-minute watch with 5-minute segments produces two aligned segment files.

#### F-20 Live decoding
*Must · 1.0*
FT8, FT4 and WSPR are decoded during the watch, with no GUI.
- Decodes are written to the intel archive within seconds of each protocol window ending.
- Decoding the bundled reference recordings produces the expected messages (CI).
- **[HW]** A live 20 m FT8 watch produces decodes during the slot.

#### F-21 Deferred decoding
*Must · 1.0*
`rigwarden decode` decodes saved recordings with no radio access.
- After each slot, any segment whose live decode failed, fell behind or wasn't requested is
  decoded automatically.
- `rigwarden decode <recording>` decodes on demand; `--pending` decodes everything outstanding.

#### F-22 Attended replay decoding
*Should · 1.0*
`rigwarden decode --replay <recording> --into <app>` plays a recording into a running
application for modes with no command-line decoder (JS8 unless F-20 can cover it, Olivia, MFSK,
PSK, WEFAX, NAVTEX).
- Replay enters listen-only first (S-06) and restores everything afterwards.
- The application's own settings are not changed.
- **[HW]** A recorded WEFAX or Olivia segment is decoded by fldigi through replay.

#### F-23 Recording retention
*Must · 1.0*
Recording storage is bounded by user-configurable limits.
- `max_days` (default 30) and `max_total_gb` (default 20): whichever is reached first applies.
  Either may be disabled; validation requires at least one.
- When over the size limit, already-decoded segments are deleted oldest first, before any
  undecoded ones (which logs a warning).
- `min_free_gb` (default 5): a watch won't start below it, and a running watch stops cleanly with
  an alarm.
- `rigwarden recordings keep <file>` exempts a recording; kept recordings are never pruned.
- `rigwarden recordings list|usage|prune [--dry-run]`; `--dry-run` deletes nothing.
- Pruning runs after every slot and daily. Decodes, messages and images are never pruned.

#### F-24 Intel archive and digest
*Must · 1.0*
Received information is collected into one dated archive.
- After each slot and each `mode off`, new output from registered applications (JS8 messages,
  fldigi/flmsg/flamp files, Pat mail, WEFAX images, decodes) is copied into
  `local/intel/YYYY-MM-DD/<source>/`. Nothing is collected twice.
- `rigwarden intel digest` writes a daily summary (`DIGEST.md`).
- `rigwarden intel list|show|play` browse items and play recordings; unread counts appear in
  `status`.

#### F-25 Notifications
*Must · 1.0*
Desktop notifications for messages addressed to the user and for safety alarms.
- On by default for direct messages (a JS8 message to the user's callsign, new Winlink mail, an
  FT8/FT4 decode calling the user), and can be turned off in `station.json`.
- Each message notifies once.
- Safety alarms always notify (S-05).
- With no notification service available, nothing fails; the information is still in `status`,
  the digest and the log.

### 6.5 Location and time

#### F-26 Location
*Must · 1.0*
`rigwarden grid` determines, stores and shows the station location.
- `grid auto` tries sources in a configurable order, default: USB GPS → Meshtastic → internet →
  manual. Unavailable sources are skipped quickly.
- Every result shows its source and estimated accuracy and is saved only after confirmation
  (`--yes` to skip). Internet results are labelled approximate.
- `grid set` accepts coordinates, a 4- or 6-character grid square, or a saved profile name;
  `grid save <name>` stores a profile.
- Locations are stored as coordinates; grid squares are always computed from them.
- `grid show` prints the 6-character grid and the on-air grid (4 characters by default).
- **[HW]** With each source removed in turn, `grid auto` falls through to the next.

#### F-27 Meshtastic source
*Should · 1.0*
A USB-connected Meshtastic node with GPS can supply position and time.
- Installed only on request (`setup --with meshtastic`).
- Reads the node's own position and time, then releases its serial port immediately.
- Works with any GPS-equipped node; a preferred node can be configured when several are attached.
- Never confuses a Meshtastic node with the radio's serial port.
- **[HW]** Works with a Heltec V4 and a RAK WisBlock node.

#### F-28 Time
*Must · 1.0*
`rigwarden time` shows and corrects the clock.
- `time status` shows the offset and its source.
- `time set HH:MM:SS` sets the clock manually (e.g. against WWV/WWVH/CHU).
- `time sync meshtastic` sets the clock from a Meshtastic node's GPS time (requires F-27).
- **[HW]** With the network off and the clock 3 s wrong, a manual or Meshtastic correction brings
  FT8 time offsets back within ±1 s.

### 6.6 Support

#### F-29 Diagnostics
*Must · 1.0*
`rigwarden diag` collects everything needed to diagnose a fault into one folder, offline.
- Includes check results, versions, recent logs of rigwarden's services, USB and audio device
  state, clock state, application log excerpts, and differences between installed system files
  and what setup expects.
- Ends with a summary of suspicious findings, each naming a troubleshooting section.
- The summary is safe to share: callsign and coordinates are redacted.

#### F-30 Documentation reader and search
*Must · 1.0*
`rigwarden docs` reads and searches the documentation offline, in the terminal.
- `docs` opens the README; `docs open <words>` opens the best-matching document section.
- `docs search <words>` finds sections containing all the words, case-insensitive, with no
  pattern syntax. Results show file, heading and line.
- Searches the user docs and `local/NOTES.md`.

#### F-31 Binder export
*Must · 1.0*
`rigwarden docs binder` builds one printable document from all user docs plus `local/NOTES.md`.
- Produces a PDF with a table of contents and the date and version on every page when `pandoc`
  and `typst` are installed; otherwise a single printable HTML or Markdown file, saying which
  tools would enable PDF output.

#### F-32 User documentation
*Must · 1.0*
The user documentation set exists and is maintained with the code.
- `README.md` (start here, architecture, key commands, glossary, offline-preparedness note
  recommending Kiwix), `docs/SETUP.md`, `docs/OPERATING.md` (including the stuck-PTT emergency
  procedure and the warning that JS8Call auto-reply transmits), `docs/TROUBLESHOOTING.md`
  (organised by symptom: symptom → likely cause → check → fix).
- Every fault met during development is recorded in `TROUBLESHOOTING.md`.
- **[HW]** A fault introduced during an offline drill is fixed using only the documentation.

### 6.7 Later

#### F-33 Omarchy status widget
*Could · Later*
An optional Omarchy bar widget that shows `status --json` as an icon (disconnected, idle, watch
running, transmitting) with an unread badge, and whose buttons only run `rigwarden` commands.
- Installed only with `setup --with omarchy-widget`; holds no state; owns no devices.

#### F-34 Optional-tier applications
*Could · Later*
Registry entries and checklists for VARA HF (under Wine), QSSTV, FreeDV, Direwolf, voacapl and
GridTracker2.

#### F-35 Documentation site
*Could · Later*
`rigwarden docs site` builds a static, offline HTML site from the same Markdown files.

## 7. End-to-end acceptance (release gate for 1.0)
- **[HW]** Network unplugged, reboot, `rigwarden mode js8`: the station comes up and operates.
- **[HW]** A full listen-only safety suite run (F-17 criteria) passes on the reference radio.
- `setup → check → undo` passes on fresh Arch, Fedora and Debian or Ubuntu VMs (F-08).
- CI passes on every supported distro (N-02, N-10).
