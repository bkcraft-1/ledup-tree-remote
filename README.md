# LEDUP tree remote

[![tests](https://github.com/bkcraft-1/ledup-tree-remote/actions/workflows/tests.yml/badge.svg)](https://github.com/bkcraft-1/ledup-tree-remote/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Control a LEDUP Bluetooth Christmas tree from any Linux machine with a Bluetooth adapter, from the command line or from a small web app on your phone. No ESP32 needed.

<p align="center">
  <img src="docs/img/main.png" alt="The main page: power, and one button per mode" width="300">
  &nbsp;&nbsp;
  <img src="docs/img/lab.png" alt="The Lab page: all 256 command numbers, with a filter bar and a legend" width="300">
</p>

Press and hold a code in the Lab to open its note sheet: [screenshot](docs/img/lab-note.png).

## What you get

* A command-line sender: power, modes by name, any raw command number, and a dry run that prints what it would send.
* A web app with a button for every mode, a power guess you can correct, and a daily on/off schedule.
* A **Lab** page with all 256 command numbers: tap one to send it, keep a verdict and a note for each, see the last six you sent, and export the notes.
* A **listener** that hears what the stock phone app sends and decodes it, so you can map a tree model that is not known yet.
* A codec for both radio forms, with a self-test, and a documented packet format.
* Tests that run anywhere (standard library only, no Bluetooth), and sample systemd units.

## How it works

The tree has no pairing and no connection. The phone app broadcasts Bluetooth LE advertisements and the tree acts on the ones it recognises; it never
answers. This tool broadcasts the same kind of advertisement with BlueZ, and its listener can hear the stock app doing it.

```mermaid
flowchart LR
    A[Stock phone app] -- BLE advertisement --> T((Tree))
    B[This tool: tree.py, web app, Lab] -- BLE advertisement --> T
    A -. heard by .-> L[Listener: tree_listen.py]
    L -- decoded command numbers --> M[settings/tree.json]
    M --> B
```

The format is in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Quick start

Requirements: Linux, the BlueZ command-line tools (`btmgmt`, `btmon`, `hcitool`; on Debian and Ubuntu the `bluez` package, and `script` from util-linux), a Bluetooth LE
adapter in range of the tree, root for the Bluetooth tools (see [Permissions](#permissions)), and Python 3.9 or newer. Nothing to install.

```bash
git clone https://github.com/bkcraft-1/ledup-tree-remote.git
cd ledup-tree-remote

python3 bin/ledup_codec.py                      # self-test of the codec
sudo btmgmt le on && sudo btmgmt power on       # once per boot: adapter on, LE enabled
python3 bin/tree.py --dry-run mode steady-ww    # prints the btmgmt commands, sends nothing
sudo python3 bin/tree.py mode steady-ww         # first real send
python3 bin/tree_app.py                         # web app on http://127.0.0.1:8772/
```

If you run the tool with `sudo`, the files it creates under `state/` belong to root, so keep running it the same way (or set up the sudoers option below and run it as yourself).

Open `http://127.0.0.1:8772/` for the buttons and `http://127.0.0.1:8772/lab` for the Lab. A send holds the advertisement for about three seconds.

If a send fails with "add-adv failed", the adapter is probably off or LE is off. The tool does not change adapter settings itself.

## Use it from your phone

The web app is a web page served on loopback (`127.0.0.1`). It has **no login**: anyone who can reach its port can switch your tree and, through the
Lab, send any command number. Whether to make it reachable from anywhere else is your choice. Neutral options:

* an ssh tunnel from your phone or laptop: `ssh -L 8772:127.0.0.1:8772 user@host`, then open `http://127.0.0.1:8772/`;
* a reverse proxy (nginx, Caddy) in front of it that adds authentication and TLS;
* a private VPN or mesh network that only your own devices are on.

Do not bind it to a public address (`--host 0.0.0.0`) without one of those. Once it opens on your phone, use "Add to Home Screen" in the browser's share
menu and it opens like an app (the Lab has its own icon).

## Map your own tree

Another LEDUP model may use different command numbers. Do not guess; listen.

The shipped table was mapped on a **Home Decorators Collection 9 ft Grand Duchess Balsam Fir LED Pre-lit Tree** (3,400 color-changing micro dot
lights, ten light functions on the box). If yours is that model, the table should work as it is.

1. Run `sudo python3 bin/tree_listen.py listen 90` (or tap **Listen 60 s** in the Lab) and press the stock app's buttons one at a time, writing the order down.
2. Put the command bytes it prints into the `commands` table in `settings/tree.json`.
3. Sweep the other numbers in the Lab, note what each does, and export the notes.

The full guide, including how to read the tree's faint acknowledgement flash, is [docs/MAPPING-YOUR-TREE.md](docs/MAPPING-YOUR-TREE.md).

## Commands

| command | does |
|---|---|
| `tree.py power` | toggle the tree (one power code) |
| `tree.py on` / `off` | best effort from the remembered state (`--force` sends anyway) |
| `tree.py mode NAME` | a mode by name; names are the keys under `commands` in `settings/tree.json` |
| `tree.py raw HEX [--arg HEX] [--param HEX] [--b HEX]` | any command number `00`-`FF` |
| `tree.py list` | modes, style, power guess, kill switch |
| `tree.py set-state on\|off\|unknown` | correct the remembered guess without sending |
| `tree.py --dry-run ...` | print the `btmgmt` commands, send nothing |
| `tree.py --style published ...` | the 36 published packets for this one send |
| `tree_app.py [--port N] [--host H]` | the web app (`--check` prints what the page would show) |
| `tree_listen.py listen SECONDS` | hear and decode the stock app (5 to 300 s) |
| `tree_schedule.py tick` | the schedule runner; run it every minute |
| `ledup_codec.py` | codec self-test; `decode HEX` decodes one advertisement |

Exit codes of `tree.py`: 0 ok, 1 send failed, 2 bad mode, 3 kill switch on, 4 another send in progress. Create an empty file `state/DISABLED` to stop every send at once.

Two send styles exist (`"style"` in `settings/tree.json`). `phone` (default) copies the plaintext the stock iPhone app sends, with a counter that goes up by one per send. `published` uses the
36 packets from the original sketch (power and five modes). Some commands are ignored in the published style, so keep `phone` unless you have a reason.

## What we know and do not know

A sweep of all 256 command numbers on one tree found twelve stock buttons, a few extra codes (a demo cycle on `1E`, and a mysterious group at `BA` to `BC`),
and that almost everything else gives only a faint acknowledgement flash. What was seen, what was not tried and what is still a mystery is in
[docs/FINDINGS.md](docs/FINDINGS.md). It is all from one tree.

## Safety and limits

* The radio link is **one-way**. Nothing is paired and nothing is read back; the tree cannot tell you what it did.
* **Power is a toggle**, and there is no feedback, so the tool's on/off state is a guess and can be wrong. The web app lets you correct it.
* **Timers** exist: a timer-like command may switch the tree off or on later. Try those when you can wait and watch, and send power to fix the state.
* Use it on **your own tree only**. Advertisements reach everything in radio range, so a neighbour with the same model could react to yours.
* Do not share raw scan logs: they contain other people's devices.

## Permissions

`btmgmt`, `btmon` and `hcitool` need root. Run the tool as root, or let it call `sudo -n` (it never prompts; it fails instead). If you want passwordless sending on a machine only you use,
one option is a sudoers drop-in (edit with `visudo`):

```
# /etc/sudoers.d/ledup-tree     (replace youruser; check the path with `command -v btmgmt`)
youruser ALL=(root) NOPASSWD: /usr/bin/btmgmt
```

That covers sending (`tree.py`, the schedule, the Lab's send buttons). `btmgmt` gives full control of the adapter, so think before adding it. The listener also uses `btmon`, `hcitool` and `timeout`;
allowing `timeout` through sudo is effectively allowing any command as root, so run the listener as root from a terminal instead on a shared machine.

## Run as services

Sample units are in [`systemd/`](systemd/): the web app, a minute-by-minute schedule timer, and a system unit that powers the adapter with LE on when it appears.

```bash
mkdir -p ~/.config/systemd/user
cp systemd/tree-app.service systemd/tree-schedule.service systemd/tree-schedule.timer ~/.config/systemd/user/
# edit the paths to where you cloned the repo, then:
systemctl --user daemon-reload
systemctl --user enable --now tree-app.service tree-schedule.timer
```

User units need the sudoers option above, or run the same units as root units. The schedule sends a time once a day and never more than 30 minutes late, on this machine's clock.

## Tests

```bash
for t in tests/test_*.py; do python3 -B "$t"; done
python3 bin/ledup_codec.py
```

The tests stub Bluetooth, sudo and time. They never touch hardware and keep state in a temporary folder. GitHub Actions runs them on Python 3.9 and 3.12 for every push.

## Contributing

The most useful contribution is a report for a tree model that is not mapped yet: the model name, the listener output and the Lab notes export. See
[CONTRIBUTING.md](CONTRIBUTING.md). Never post raw scan logs.

More notes: [docs/PROTOCOL.md](docs/PROTOCOL.md) (the packet format), [docs/HOW-IT-WAS-BUILT.md](docs/HOW-IT-WAS-BUILT.md) (how this came about, wrong turns included).

## Thanks

**[ottoxgam](https://github.com/ottoxgam/LEDUP-Christmas-Tree)** published the original packet captures and an ESPHome sketch that replays them from an ESP32. This work started from those captures. Without
them the packet format would not have been decoded: they were the only data at the start, and every later step was checked against them. The 36 packets are kept here, credited, as test vectors and as the
optional `published` style table in `settings/tree.json`. If you would rather drive a tree from an ESP32, that repository is the place to start.

**[NicoIIT/ha-ble-adv](https://github.com/NicoIIT/ha-ble-adv)** (MIT) documents the whitening and CRC family this kind of device belongs to. That pointed to the right kind of scheme; only facts were used, and no code was copied.

**[StableEnough/ledup](https://github.com/StableEnough/ledup)** (MIT) rebuilt the encoder from the Android app's own code. It names the fields this project could only observe, lists all 16 products the app
supports, and its key table for this tree matches the one mapped here by listening. See [docs/PROTOCOL.md](docs/PROTOCOL.md), section 2a. It also has a Home Assistant integration.

## License

[MIT](LICENSE). The 36 packets from ottoxgam's repository are data from that project, credited above.

Not affiliated with the maker of the trees or their app. Use at your own risk, on your own tree.
