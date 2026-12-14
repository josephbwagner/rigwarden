# rigwarden: Decisions

> **Why rigwarden is the way it is.** One entry per decision: context, decision, consequences
> and the alternatives that were rejected. Entries are never rewritten. A decision that changes
> gets a new entry, and the old one is marked *Superseded by D-xx*.
>
> Before "simplifying" something that looks odd, look for it here; it may be deliberate.

**Format:** each entry has a status (*Accepted*, *Superseded*, *Withdrawn*) and a date.

| ID | Decision | Status |
|---|---|---|
| [D-01](#d-01-one-service-owns-the-radio) | One service (rigctld) owns the radio | Accepted |
| [D-02](#d-02-ptt-over-cat) | PTT over CAT, not VOX | Accepted |
| [D-03](#d-03-one-stdlib-only-python-command) | One stdlib-only Python command, Python ≥ 3.13 | Accepted |
| [D-04](#d-04-json-for-data-files) | JSON for data files | Accepted |
| [D-05](#d-05-never-edit-other-applications-config-files) | Never edit other applications' config files | Accepted |
| [D-06](#d-06-one-repository-with-a-private-local-folder) | One repository with a private `local/` folder | Accepted |
| [D-07](#d-07-idempotent-setup-with-a-recorded-baseline-and-full-undo) | Idempotent setup, recorded baseline, full undo | Accepted |
| [D-08](#d-08-device-access-through-udev-uaccess) | Device access through udev `uaccess` | Accepted |
| [D-09](#d-09-radio-agnostic-namespaced-integration) | Radio-agnostic, namespaced integration | Accepted |
| [D-10](#d-10-listen-only-state-for-unattended-safety) | Listen-only state for unattended safety | Accepted |
| [D-11](#d-11-headless-decoding-live-and-deferred) | Headless decoding, live and deferred | Accepted |
| [D-12](#d-12-flac-for-recordings) | FLAC for recordings | Accepted |
| [D-13](#d-13-recording-retention-by-age-and-size) | Recording retention by age and size | Accepted |
| [D-14](#d-14-notifications) | Notifications policy | Accepted |
| [D-15](#d-15-location-sources-and-on-air-grid) | Location sources and on-air grid | Accepted |
| [D-16](#d-16-meshtastic-through-its-python-library-out-of-process) | Meshtastic through its library, out of process | Accepted |
| [D-17](#d-17-time-through-chrony-no-on-air-clock-steering) | Time through chrony; no on-air clock steering | Accepted |
| [D-18](#d-18-dependencies-distro-packages-no-holds-drift-detection) | Dependencies: distro packages, no holds, drift detection | Accepted |
| [D-19](#d-19-application-tiers) | Application tiers | Accepted |
| [D-20](#d-20-out-of-scope-features) | Out-of-scope features | Accepted |
| [D-21](#d-21-user-documentation-set) | User documentation set | Accepted |
| [D-22](#d-22-platform-baseline) | Platform baseline | Accepted |
| [D-23](#d-23-development-toolchain) | Development toolchain | Accepted |
| [D-24](#d-24-ci-on-github-actions-with-a-distro-matrix) | CI on GitHub Actions with a distro matrix | Accepted |
| [D-25](#d-25-versioning-releases-updates-and-migrations) | Versioning, releases, updates, migrations | Accepted |
| [D-26](#d-26-developer-documentation-set) | Developer documentation set | Accepted |
| [D-27](#d-27-project-identity) | Project identity | Accepted |

---

### D-01 One service owns the radio
*Accepted · 2026-12-13*
- **Context:** On Windows each program opens the radio's serial port itself, so only one program
  can control the radio at a time, and switching between them is error-prone.
- **Decision:** rigctld (Hamlib) is the only process that opens the CAT port. Every application
  connects to it as *Hamlib NET rigctl* at `127.0.0.1:4532`, and so does rigwarden.
- **Consequences:** Several applications can share the radio. Any Hamlib-capable application
  works, even ones rigwarden doesn't know about. Applications that insist on opening the serial
  port directly can only run with rigctld stopped.
- **Rejected:** flrig as the owner (it also opens the port itself and adds a GUI dependency);
  letting each application own the port.

### D-02 PTT over CAT
*Accepted · 2026-12-13*
- **Context:** The transmitter can be keyed by a CAT command or by VOX (audio-triggered).
- **Decision:** Applications key the transmitter with CAT commands through rigctld. VOX stays off
  on the radio.
- **Consequences:** Keying is deterministic and visible in software, and listen-only can remove
  it (D-10). The radio's VOX setting is documented as "off" in `SETUP.md`.
- **Rejected:** VOX (audio glitches or desktop sounds could key the radio).

### D-03 One stdlib-only Python command
*Accepted · 2026-12-13*
- **Context:** The first plan had about 13 separate bash and Python scripts. The owner prefers
  Python for readability and fewer pitfalls.
- **Decision:** A single `rigwarden` command with subcommands, written in Python ≥ 3.13 using only
  the standard library at runtime. Third-party packages are allowed only for optional extras, run
  out of process from the uv venv. rigctld is reached over TCP from Python, not via the `rigctl`
  binary.
- **Consequences:** One language, one entry point, one test suite. `python3 -m rigwarden` works
  without any venv, which is the recovery path. Some conveniences (e.g. JSON Schema libraries)
  are hand-written instead.
- **Rejected:** bash (pitfalls, no JSON); a mix of languages; runtime third-party dependencies.

### D-04 JSON for data files
*Accepted · 2026-12-13*
- **Context:** Data files must be readable by people and parseable by code with no extra
  libraries.
- **Decision:** All data files are JSON. Because JSON has no comments, every record type accepts
  a `notes` field.
- **Consequences:** Parsed by the stdlib; strict syntax gives clear errors.
- **Rejected:** TOML (needs care to write back); TSV and CSV (poor for nested data, less readable).

### D-05 Never edit other applications' config files
*Accepted · 2026-12-13*
- **Context:** The first plan generated frequency lists and grid settings inside JS8Call and
  WSJT-X config files, which store some settings as serialised Qt data. Editing them risks
  corruption and unanticipated behaviour.
- **Decision:** rigwarden never edits another application's configuration. Settings are entered
  by hand from checklists. Whole files are backed up and restored only on explicit request.
- **Consequences:** Some one-time manual setup per application. Watch safety had to be designed
  without per-application profiles (D-10).
- **Rejected:** Generating or patching application configs; tool-owned per-application profiles.

### D-06 One repository with a private `local/` folder
*Accepted · 2026-12-13*
- **Context:** The repository is public, but the station's data (callsign, locations, recordings)
  is private.
- **Decision:** One repository. Everything private lives in the git-ignored `local/` folder
  (relocatable with `RIGWARDEN_LOCAL`). Because `local/` isn't in git, `backup` snapshots provide
  its history. A pre-commit private-data guard blocks leaks.
- **Consequences:** Simple to install and understand. `git clean -x` would delete `local/`, so
  the docs warn against it. Undo must run before deleting the repository (the baseline is in
  `local/`).
- **Rejected:** A separate private station repository (more to manage); committing private data.

### D-07 Idempotent setup with a recorded baseline and full undo
*Accepted · 2026-12-13*
- **Context:** The station must be rebuildable, and every change must be reversible back to the
  original system.
- **Decision:** Every system change is an action in `system/manifest.json` with apply, check and
  undo. The first `setup` records the original state; `undo` restores it.
- **Consequences:** The manifest is the inventory of everything rigwarden touches. Setup can run
  any number of times; `--dry-run` shows exact diffs.
- **Rejected:** One-off install scripts; relying on filesystem snapshots (not available on every
  distro).

### D-08 Device access through udev `uaccess`
*Accepted · 2026-12-13*
- **Context:** Serial ports belong to `uucp` on Arch and `dialout` on Debian and Fedora; group
  changes need a re-login and differ per distro.
- **Decision:** The udev rule tags the radio's CAT port with `uaccess`, so logind grants the
  logged-in local user access. No group membership is changed.
- **Consequences:** Identical on every systemd distro. **Device access only exists while the user
  has an active local session**, so watches run while logged in (the screen can be locked) and
  not after logout.
- **Rejected:** Adding the user to `uucp`/`dialout` (distro-specific; grants access to every
  serial device; would be needed again for audio to run logged out).

### D-09 Radio-agnostic, namespaced integration
*Accepted · 2026-12-13*
- **Context:** The project should work for anyone with a Hamlib-supported radio, not only the
  X5105, and must not collide with files the distro ships (e.g. a packaged `rigctld.service`).
- **Decision:** Radio specifics live in radio profiles (`profiles/radios/`), with the X5105 +
  DE19 as the reference, *tested* profile. All installed names are generic and namespaced:
  `/dev/rigwarden-cat`, the `rigwarden-radio` audio node, `rigwarden-*` units, `70-rigwarden.rules`.
  Devices are matched by serial number or USB path, never by vendor/product alone.
- **Consequences:** New radios need a profile, not code. Profiles not verified on hardware are
  marked *community*.
- **Rejected:** X5105-specific names; generic unit names such as `rigctld.service`.

### D-10 Listen-only state for unattended safety
*Accepted · 2026-12-13*
- **Context:** Unattended watches must never transmit. Two software paths reach the transmitter:
  PTT over CAT and audio to the radio (VOX). Per-application "receive-only" profiles would be
  numerous, manual and easy to get wrong.
- **Decision:** A system-wide listen-only state: tune first, then stop rigctld (and block its
  restart with a systemd condition on a runtime flag file), switch the radio's audio card to an
  input-only profile, and verify. It fails safe: any failure leaves it on. Watches run entirely in
  this state, and watch code only receives a tuning-capable rig client.
- **Consequences:** Holds for every application, configured any way, including ones started
  outside rigwarden. No live CAT during a slot (tuning happens before). A crash leaves the station
  unable to transmit until `listen-only off`, logout or reboot.
- **Rejected:** Per-application receive-only profiles (hand-made, unverifiable at scale); a
  filtering rigctld proxy (a daemon of our own, still leaves the audio path); relying on radio VOX
  being off.

### D-11 Headless decoding, live and deferred
*Accepted · 2026-12-13*
- **Context:** Recordings must be decoded with as little friction as possible, without GUI
  applications running during watches.
- **Decision:** Every watch records. FT8/FT4/WSPR are decoded live with WSJT-X's command-line
  decoders (`jt9`, `wsprd`); anything not decoded live is decoded automatically afterwards from
  the recording. Modes without a command-line decoder are decoded by attended replay into the
  running application, in listen-only.
- **Consequences:** No GUI during watches. JS8 and fldigi modes need attended replay unless a
  command-line decoder proves usable (DESIGN V1).
- **Rejected:** Running GUI applications during watches in special profiles.

### D-12 FLAC for recordings
*Accepted · 2026-12-13*
- **Context:** Recordings should be as small as possible while remaining fully usable for
  decoding.
- **Decision:** All recordings are FLAC (lossless) via the `flac` command-line tool. Temporary WAV
  is used only as decoder input.
- **Consequences:** Typically 30–50% smaller than WAV with identical decoding; one extra, widely
  packaged dependency; one storage format for all modes.
- **Rejected:** WAV (larger); Opus (lossy, could hurt weak-signal decoding).

### D-13 Recording retention by age and size
*Accepted · 2026-12-13*
- **Context:** Unattended recording can fill the disk.
- **Decision:** Configurable segment length (default 10 min, 1–60). Retention by `max_days`
  (default 30) and `max_total_gb` (default 20), whichever is reached first, plus a `min_free_gb`
  floor (default 5) that stops watches. Decoded segments are pruned before undecoded ones;
  recordings can be exempted with `keep`.
- **Consequences:** Disk use is bounded and predictable; decoded text and images are kept
  indefinitely.
- **Rejected:** Age-only or size-only retention.

### D-14 Notifications
*Accepted · 2026-12-13*
- **Decision:** Desktop notifications (libnotify) for direct messages are on by default and can be
  turned off. Safety alarms always notify and can't be disabled.
- **Consequences:** Works on any desktop with a notification daemon; degrades silently without
  one.

### D-15 Location sources and on-air grid
*Accepted · 2026-12-13*
- **Context:** Location should be easy to obtain without dedicated hardware, but accurate when a
  GPS is present, and precise location shouldn't be broadcast.
- **Decision:** `grid auto` tries USB GPS (gpsd) → Meshtastic → internet → manual. The internet
  source is IP geolocation over HTTPS, default `https://ipinfo.io/json` (no key, configurable),
  labelled approximate. Every result is confirmed before use. Locations are stored as
  coordinates; grid squares are computed. The on-air grid defaults to 4 characters.
- **Consequences:** The provider sees the user's public IP address when (and only when) that
  source is used; the docs say so.
- **Rejected:** Internet first (less accurate when a GPS is attached); Wi-Fi-based lookup (sends
  nearby access-point IDs, needs scanning tools); broadcasting 6-character grids by default.

### D-16 Meshtastic through its Python library, out of process
*Accepted · 2026-12-13*
- **Decision:** Position and time come from a USB-connected Meshtastic node via the `meshtastic`
  Python library, installed only on request into the uv venv and run as a separate process that
  prints JSON. The port is released immediately after reading.
- **Consequences:** Works with any GPS-equipped node; the core stays stdlib-only.
- **Rejected:** Node serial module in NMEA mode read by gpsd (only some devices expose it over USB,
  and it takes over the USB console).

### D-17 Time through chrony; no on-air clock steering
*Accepted · 2026-12-13*
- **Decision:** chrony manages the clock: NTP online, a gpsd reference clock when a USB GPS is
  present, drift tracking offline, and manual setting (`time set`, or `time sync meshtastic`).
- **Consequences:** No custom time daemon. JS8Call's own drift correction absorbs small errors.
- **Rejected:** Steering the system clock from the time offsets of on-air decodes (depends on other
  stations' clocks; complex).

### D-18 Dependencies: distro packages, no holds, drift detection
*Accepted · 2026-12-13*
- **Context:** Dependency management must be simple and dependable across distros.
- **Decision:** Distro packages for almost everything (per-family names in `deps.json`); upstream
  binaries only where distros don't package them (Pat, ardopcf), pinned by version and sha256 and
  cached for offline reinstall; Python extras locked by uv. **No package holds.** Instead,
  `deps verify` functionally tests what rigwarden uses and records the last known-good versions,
  and `check` warns on drift. Recovery from a bad update uses the distro's own tools.
- **Consequences:** Nothing to babysit. A distro update can still break something, but it is
  detected and diagnosable.
- **Rejected:** Holding packages (on rolling distros like Arch this is an unsupported partial
  upgrade that itself causes breakage); a pinned container with all applications (an extra layer
  that complicates device and audio access and debugging).

### D-19 Application tiers
*Accepted · 2026-12-13*
- **Decision:** Core: Hamlib, JS8Call, WSJT-X, fldigi + flmsg + flamp, Pat + ardopcf. Optional
  (later): VARA HF under Wine, QSSTV, FreeDV, Direwolf, voacapl, GridTracker2. Dropped: flrig
  (D-01), flwrap (covered by flamp), CQRLOG (applications log ADIF themselves), HamClock (little
  offline value), pythonprop. Mercury is out of scope but works alongside rigwarden through
  rigctld.
- **Consequences:** A small core to support well; Winlink works natively (ardopcf) without Wine.

### D-20 Out-of-scope features
*Accepted · 2026-12-13*
- **Decision:** Not part of rigwarden: a local LLM assistant, a bundled Kiwix/ZIM library (the
  README recommends Kiwix for offline preparedness; users choose ZIMs), source-code and package
  mirrors, an HTML/ZIM build of the docs (a static site is a *later* option), GPS from a phone over
  NMEA.
- **Consequences:** Far less to maintain. Each can be revisited with a new decision.

### D-21 User documentation set
*Accepted · 2026-12-13*
- **Decision:** Four Markdown manuals: `README.md`, `docs/SETUP.md`, `docs/OPERATING.md`,
  `docs/TROUBLESHOOTING.md` (by symptom), plus the private `local/NOTES.md`. `docs search` is
  plain-word, all-words matching with no pattern syntax. `docs binder` exports one printable
  document (pandoc + typst for PDF, with fallbacks).
- **Consequences:** Everything readable with `less`; printable as a binder.
- **Rejected:** Dozens of per-component pages; regex search; an HTML site first.

### D-22 Platform baseline
*Accepted · 2026-12-13*
- **Decision:** systemd, PipeWire with WirePlumber ≥ 0.5, Python ≥ 3.13, x86_64. Supported: Arch
  and derivatives, current Fedora, Debian 13+, Ubuntu 25.10+ / 26.04 LTS.
- **Consequences:** Ubuntu 24.04 (WirePlumber 0.4, Python 3.12) and older distros are excluded.
- **Rejected:** Supporting older or non-systemd distros.

### D-23 Development toolchain
*Accepted · 2026-12-13*
- **Decision:** uv (environments, locking), ruff (lint + format, including security rules),
  mypy `--strict`, pytest + pytest-cov (branch coverage ≥ 85% overall, 100% on safety-critical
  modules), pip-audit, gitleaks, a private-data guard, pre-commit, and `tools/dev.py check` as the
  single command that runs everything CI runs.
- **Consequences:** mypy strictness can be relaxed only per module, with a written reason, and
  never for safety-critical modules. Tool versions come only from `uv.lock` (pre-commit runs them
  through uv).
- **Rejected for now:** Hypothesis, docs spell-check, CodeQL.

### D-24 CI on GitHub Actions with a distro matrix
*Accepted · 2026-12-13*
- **Decision:** A quality job runs `tools/dev.py check`. A parallel test matrix runs in Arch,
  Fedora, Debian 13 and Ubuntu 26.04 containers on GitHub's Ubuntu runners, each with the distro's
  own Python. Actions are pinned to commit SHAs; Dependabot updates them and `uv.lock` weekly.
- **Consequences:** udev, systemd user units, real audio and the radio can't be tested in CI; the
  release checklist covers them with VM and hardware tests.

### D-25 Versioning, releases, updates and migrations
*Accepted · 2026-12-13*
- **Decision:** Semantic Versioning; version only in `pyproject.toml`; hand-written
  `CHANGELOG.md`; tag-driven releases. `rigwarden update` moves to any release with a snapshot
  first. Data files carry `schema_version` and migrate forward only; going back restores a
  snapshot.
- **Consequences:** Users can always return to a previous release. Reverse migrations are never
  written.

### D-26 Developer documentation set
*Accepted · 2026-12-13*
- **Decision:** Four developer documents, each the single source for its kind of truth:
  `REQUIREMENTS.md` (what, with acceptance criteria), `DESIGN.md` (how, kept current),
  `DECISIONS.md` (why, append-only) and `IMPLEMENTATION-PLAN.md` (build order; temporary,
  archived at 1.0). Work status lives only in GitHub issues and the GitHub Project, never as
  checkboxes in these documents. The original planning document is archived in `archive/`.
- **Consequences:** Nothing is written twice; documents link to each other by ID.

### D-27 Project identity
*Accepted · 2026-12-13*
- **Decision:** The project and command are named `rigwarden`. It is released into the public
  domain under the Unlicense. The default branch is `master`.
