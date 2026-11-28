# Contributing

The most useful contribution is a report for a tree model that is not mapped yet. The steps are in
[docs/MAPPING-YOUR-TREE.md](docs/MAPPING-YOUR-TREE.md). When you open an issue, include:

* the **model name** (from the box or the phone app) and what the app's buttons are called;
* the **listener output**: the decoded lines `bin/tree_listen.py` prints (command, A, B, arg, param, ident);
* the **Lab notes export** (`/lab/notes.txt` or `/lab/notes.json`).

**Never post raw scan logs or `btmon` captures.** They contain other people's devices, with names and addresses. The decoded lines and
the notes export are enough.

Code changes: keep it Python 3.9 compatible and standard library only, and run `for t in tests/test_*.py; do python3 -B "$t"; done`
before you send a pull request. The tests stub Bluetooth, so no hardware is needed.
