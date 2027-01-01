# SpaceTrend

> Status: tested on Ubuntu 22.04 but not yet on a TerraMaster NAS. See
> [What has not been tested](#what-has-not-been-tested).

## Overview

SpaceTrend tells you why a volume grew and when it may be full. Once a day it
reads the names, sizes and dates in the shared folders you allow, keeps a history
of folder sizes, and shows what changed. It never opens, changes or deletes files.

## Features

- Growth of folders over 1, 7 and 30 days, always with the two real scan dates.
- The large files behind each change: new, copied or moved in, grew, removed, moved.
- Growth that no scanned folder explains is shown openly instead of being hidden.
- An estimate per volume of when it fills up, always as a range. With less than 14
  days or fewer than 10 daily scans it says "Not enough data yet"; without steady
  growth it says "No clear trend" or "Not filling up". If the pace changed lately it
  says so and uses the last two weeks.
- A warning inside the app when fewer days are left than you chose (default 30), by the
  estimate or at the recent pace.
- A note when the last scan failed or was interrupted, or when readings are out of date.
- English and Simplified Chinese page.

Not included: email or TOS notifications, a treemap, deleting files.

Two other TOS apps are related. Storage Lens shows the largest files and compares two
scans; Storage Map shows a treemap. SpaceTrend is about the course over time: daily
scans, fixed 1/7/30-day windows, causes, unexplained growth and a fill-date range.

## Installation

1. Requirements: TOS 7.0 or later, x86_64 or aarch64. Python 3.10 is part of TOS 7.
2. Install the package for your architecture from the TOS App Center.
3. In TOS open Control Panel > Shared Folder > Edit > Permissions > Application user
   and give `spacetrend` **Read-only** access to the shared folders you want to watch.
   SpaceTrend never changes permissions itself.
4. Open SpaceTrend, open Settings, tick the folders, and choose "Save and scan now".

## Usage

- Access: the SpaceTrend icon on the TOS desktop. There is no separate address or login.
- Until enough scans exist, a comparison says when it will become possible.
- Click a folder to see the files behind its change.
- One scheduled scan per day. It may wake sleeping disks. If the NAS was off at the
  scan time, one scan runs after the next start and the gap stays visible in the dates.
  If a scan needs longer than a day, the next one waits for the next scan time after it
  ended, and the page says so.

### How the numbers are made

- **Sizes** are the space used on disk. A file with several hard links is counted once per
  shared folder. If its links lie in several shared folders it counts in each of them, so
  their sum can be larger than the use of the volume, and "Not explained" below zero.
  Compressed or shared (copy-on-write) data can make folder sums differ from volume use.
- **Folders** are recorded three levels below the share; deeper content is included in
  the totals. A change is shown at the folder where most of it happened, and "everything
  else in it" is the remainder, so the rows of a share always add up. If more than 60,000
  folders changed, the deepest levels are left out of the comparison to limit memory.
- **Large files** start at 100 MB by default. Files from a quarter of that size are
  remembered, so a file that grew from there past the limit is reported as "grew". A file
  that was smaller before cannot be told from a new one, nor one that is smaller now from
  a removed one. Hence the labels "New, or small before" and "Removed, or small now".
- **Copied or moved in** means: the path is new, but the file was last modified before
  the earlier scan.
- **Not compared**: a share that was first scanned later, or whose readable part changed,
  is listed separately. Newly visible files are not growth.
- **Fill estimate**: the median pace of all pairs of days (Theil-Sen) over up to 90 days.
  The range also covers the pace of the earlier and later half, the recent pace and the
  scatter of the daily changes, and is never narrower than 10 % each way. It is not a
  guarantee: it assumes that the future resembles the recorded days.
- **Recent pace**: the middle one of three medians: whole period, last 14 days, last 7 days.
  If it is more than three times faster or slower than the pace before, the estimate uses
  the last 14 days only. This takes about a week to show; one big copy does not cause it.
- Days left are counted from now. There is no estimate if the latest reading is more than
  3 days old. The calculation restarts when the volume size changes; a single odd
  reading is ignored.
- Volume readings are kept even if the scan is interrupted; folder figures are not.
- Not scanned: symbolic links, other file systems mounted inside a share; directly on the
  volume, names starting with `@` or `.`; directly on the volume or in a share, names
  starting with `@`, `#recycle`, `DockerAppData`, `lost+found`. Folders starting with `.`
  inside a share are scanned.

### Privacy

The full policy is [PRIVACY.md](PRIVACY.md): what is recorded, for how long, your rights,
security, sharing (none) and deletion. Settings shows a summary and has a button that deletes
all history and settings.

By default only administrators can open SpaceTrend. The app cannot tell users apart:
**everyone** who may open it can change the settings, tick any shared folder that the app
user can read, start a scan, and see folder and file names from it, even if they cannot
open that folder themselves. The names of unticked shared folders are listed in Settings.
So give the app user access only to folders whose names all users of the app may see.

## Permissions

| Permission | Justification |
|---|---|
| Network: none | No TCP port and no outbound connections; the page is served through the TOS platform socket. The service may only create Unix sockets (`RestrictAddressFamilies=AF_UNIX`) |
| File system: `/usr/local/spacetrend/data`, `/usr/local/spacetrend/logs` | History database and runtime data |
| File system: `/var/api/spacetrend.sock` | Platform proxy socket |
| User: `spacetrend` (system user, non-root, created by TOS) | Isolated service execution; no extra capabilities. The app user owns only `data` and `logs` (mode 700); program, page and unit belong to root |
| Root, for one short command before each start (`ExecStartPre=+`) | Creates `data`, `logs` and a missing `/tmp/api`, gives the first two to the app user, removes a leftover socket. The service itself never runs as root |
| Shared folders: only those the administrator grants (read-only) | Reads names, sizes and timestamps; never opens file contents. Listing a folder can update its access time |

TOS decides who is signed in and who may open the app. SpaceTrend additionally refuses
every data request without the TOS session cookie and a matching `X-Csrf-Token`.

### Runtime files

| Path (below `/usr/local/spacetrend/`) | Purpose | Format | Created When | Growth Bound / Rotation | Lifecycle |
|---|---|---|---|---|---|
| `data/spacetrend.db` | History and settings | SQLite | First start | Scans kept 180 days, daily volume figures 800 days; oldest scans are dropped above 200 MB. During a scan it can temporarily be larger | Kept on upgrade, deleted on removal |
| `data/spacetrend.db-wal`, `-shm` | SQLite working files | SQLite | While running | Truncated after every scan | Normally removed by SQLite when the service stops |
| `index.html`, `app.js`, `styles.css` | Page (the same files are in `webui.bz2`) | Text | Installation | Fixed | Deleted on removal |
| `logs/` | Reserved, stays empty; messages go to the systemd journal, without file or folder names | - | Installation | Empty | Deleted on removal |
| `/var/api/spacetrend.sock` | Platform proxy socket | Unix socket | Start | - | Removed on stop |

Nothing else is written to `/tmp`; on TOS `/var/api` is a link to `/tmp/api`. The package
puts nothing into `/etc`; systemd creates its usual start-up link there.

## Configuration

| Setting | Default |
|---|---|
| Shared folders to scan | none |
| Daily scan at | 03:00 |
| Large file, from | 100 MB |
| Warn when fewer days are left than | 30 |

## Ports

| Port | Protocol | Purpose |
|---|---|---|
| none | - | The app opens no port |

## Development

Python standard library only. No dpkg is needed to build.

```bash
python3 -m unittest discover -s tests   # tests
tests/ubuntu_install.sh                 # real installation; for a CI runner only
tests/ubuntu_tos.sh                     # situations that may exist on TOS; CI runner only
python3 build.py                        # dist/*.deb and dist/*.sha256
python3 tools/demo.py                   # local page with simulated data
```

Before a release, replace the `CHANGE-ME` values in `packaging/app.json`, update this
README and the changelog, and run `python3 build.py --release`. It refuses to build while
any of these is unfinished. The app ID can never change after registration; to use
another one, change `id` there (the package follows) and the paths in this README.
Packages built twice with the same Python/liblzma are byte-identical; set
`SOURCE_DATE_EPOCH` to change the timestamps inside.

### Expected lintian deviations

`lintian` on Ubuntu 22.04 reports only these tags:

- `dir-in-usr-local`, `file-in-usr-local`, `file-in-unusual-dir`: TOS requires every app below `/usr/local/<id>/`.
- `no-copyright-file`, `no-changelog`: the TOS guide forbids files outside the app folder,
  so nothing can be placed in `/usr/share/doc`. The license is `LICENSE` in the app folder.
- `maintainer-script-calls-systemctl`: the scripts follow the TOS guide.

### What has been tested on Ubuntu 22.04

`.github/workflows/ubuntu-test.yml` runs on x86_64 and aarch64 with Python 3.10 and systemd 249:
unit tests, installation with dpkg, `systemd-analyze verify`, start, scans, a comparison over
a day, restart, upgrade, removal, reinstallation and purge. It runs once with a plain app
folder and once with links like those described for TOS. The test itself creates the app user
and registers the service unit, which TOS is documented to do.

`.github/workflows/tos-situations.yml` starts, stops and removes the package when `/tmp/api` is
missing as after a restart, the unit is not registered, the user is created late, `config.ini`
is private, or the user number changed. It runs the published 1.0.0 the same way for comparison,
and the official self-test tool (`-c`), which passes both versions.

### What has not been tested

- Anything on TOS: installation, start, upgrade, removal, the proxy, login expiry, the
  read-only grant, reading Btrfs volumes, the icon and start after a real reboot. If App
  Center updated an app by removing it first, the history would be lost.
- A large scan under the 256 MB memory limit. On macOS, comparing two scans in which 150,000
  large files and 150,000 folders were renamed peaked at about 50 MB.
- The installation mode of the official self-test tool; it needs TOS.
- The App Center texts were translated by machine and not reviewed by native speakers.

## Support

- Issue tracker: https://github.com/spacetrend-app/spacetrend/issues

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
