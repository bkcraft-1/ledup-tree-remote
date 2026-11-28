# Findings from a full sweep of one tree

These are observations on **one tree**: a pre-lit LEDUP tree with warm-white and multicolor LEDs, driven from the stock iPhone app. Another
model may behave differently. The tools used are the Lab page and the listener in this repository; see
[MAPPING-YOUR-TREE.md](MAPPING-YOUR-TREE.md) to repeat this on yours and [PROTOCOL.md](PROTOCOL.md) for the packet format.

## The stock buttons

The twelve buttons of the stock app and power, with the command byte each one sends (heard with the listener):

| button | command | button | command |
|---|---|---|---|
| Power (a toggle) | `10` | Slow Color Variable | `0a` |
| Steady warm white | `16` | Fast Flip | `18` |
| Steady multicolor | `13` | Slow Flip | `06` |
| Twinkle warm white | `0c` | Slow Fade (colors) | `07` |
| Slow Fade warm white | `19` | Demo | `aa` |
| Slow Fade multicolor | `14` | Dimmer | `11` |
| | | Timer | `0e` |

## The sweep

227 of the 256 command numbers were sent in the phone style (the plaintext the stock iPhone app sends) and the tree was watched after each one.

* **Almost all of them give only the faint acknowledgement flash**, the one the tree gives for any well-formed packet. It means the packet arrived,
  not that the number does anything.
* **Extra codes that do something:**
  * `1E`, `22`, `23` and `27` start the demo cycle.
  * `28` is another fast flip.
  * `BA`, `BB` and `BC` form a group. They answer with a short burst of the colored lights only when you **move between** them: `BA` and `BC`
    flash twice, `BB` once. Pressing the same one twice does nothing, and `BD` does nothing. It looks like a two-state setting whose meaning is
    unknown.
* **Timer** (`0E`): the stock Timer button answers with a white flash when it switches the timer on and a colored flash when it switches it off.
* **Dimmer** (`11`): only the faint flash on this tree, in the stock app too. Its packets carry a counter in B that goes up by one per press.
* **Power** brought the tree back on in demo mode.
* **Demo** (`AA`) worked earlier and later stopped working, in the stock app as well. The cause is unknown; it may be a state set by timer-like codes.
  `1E` still starts the demo cycle, which is why the app has a **Demo cycle** button next to **Demo (stock code)**.
* **`17` in the published style** cycled the effects, but did nothing in the phone style.
* **No twinkle-multicolor or other hidden effect was found** among the numbers tried.

## Not yet tried in the phone style

22 command numbers were not sent in the phone style: `00 01 02 03 04 05 08 09 0d 0f 12 15 1a 1b 1c 1f 20 24 25 26 2a 2b`.

## Receive-only

Nothing unidentified was heard advertising near the tree, so it appears to be receive-only. It cannot report its state, which is why on/off in
this tool is a guess.
