# LEDUP Christmas-tree remote: the radio protocol

What follows was worked out in November 2026 from published captures and from listening to a phone running the stock app. Nothing is
official: no vendor documentation was used. Where a statement rests on one tree and one phone, it says so. The reference implementation is
[`bin/ledup_codec.py`](../bin/ledup_codec.py); `python3 bin/ledup_codec.py` runs a self-test that decodes and re-encodes all 36
published packets byte for byte.

The remote is one-way: the app (or this tool) broadcasts Bluetooth LE advertisements and the tree listens. There is no pairing,
no connection and no reply.

## 1. Two transports, one payload

Every command is a 16-byte plaintext (section 2). It reaches the tree inside a Bluetooth LE advertisement in one of two forms.

### Android / published form (manufacturer data)

| bytes | value | meaning |
|---|---|---|
| 0-2 | `02 01 02` | AD flags (BlueZ's `btmgmt add-adv -g` adds these itself) |
| 3 | `13` | AD length (19) |
| 4 | `ff` | AD type: manufacturer specific data |
| 5-6 | `f0 ff` | company id `0xFFF0`, little endian |
| 7-22 | 16 bytes | the plaintext, whitened with **seed `0x76`** |

The 23 bytes are what the published ESPHome sketch sends; the Linux tool passes the 20 bytes after the flags to `btmgmt`.

### iPhone form (a list of 16-bit service UUIDs)

| bytes | value | meaning |
|---|---|---|
| 0-2 | `02 01 1a` | AD flags |
| 3-4 | `1b 03` | AD length (27), type `03`: complete list of 16-bit service UUIDs |
| 5-20 | 16 bytes | the plaintext, whitened with **seed `0x0b` after skipping the first 7 key-stream bytes** |
| 21-30 | `10 11 12 13 14 15 16 17 18 19` | padding (the "UUIDs" carry the data; the last bytes are a fixed ramp) |

The 26 bytes after the type form 13 little-endian "UUIDs". Whether the tree accepts this form from a non-Apple sender was not tested: the Linux
tool only listens for it and sends the Android form, which the tree accepted.

### Whitening

Both forms XOR the plaintext with a key stream from a 7-bit linear-feedback shift register (taps x^7 + x^4 + 1). Per byte, shift the register
8 times; each time the top bit (bit 7) is set, XOR the register with `0x11` and set that bit of the key byte. Mask the register to 7 bits.
Encoding and decoding are the same operation.

```
state = seed
for each byte v:
    k = 0
    for j in 0..7:
        state <<= 1
        if state & 0x80:
            state ^= 0x11
            k |= 1 << j
        state &= 0x7f
    out.append(v ^ k)
```

Android form: seed `0x76`, start at the first plaintext byte. iPhone form: seed `0x0b`; run 7 zero bytes through first and discard those 7 key
bytes, then whiten the plaintext.

Worked example (a Demo press, command `aa`, A `37`, B `01`, ident `00 00 00`), plaintext
`a2 1f 5a 08 00 5a 00 00 00 37 08 aa ff 01 88 dd`:

```
Android form, after the flags:  13 ff f0 ff 6d b6 43 64 5d 16 04 92 e5 2a f6 12 ae fb a2 69
iPhone form, whole advertisement: 02 01 1a 1b 03 f9 08 49 89 64 23 87 3f 6e a3 b6 a0 12 38 bd 5e 10 11 12 13 14 15 16 17 18 19
```

## 2. The 16-byte plaintext

| byte | name | value | notes |
|---|---|---|---|
| 0 | | `a2` | fixed in every capture |
| 1-2 | | `1f 5a` | fixed; probably a device/remote id (never varied in anything seen) |
| 3-5 | | `08 00 5a` | fixed. The app's encoder address `5a 00 10`, byte order reversed and each byte bit-reversed (section 2a) |
| 6-8 | **ident** | `ff ff ff` or `00 00 00` | `ff ff ff` in all 36 published Android captures; `00 00 00` from the one iPhone that was listened to. May identify the remote or the tree model; unknown |
| 9 | **A** | counter | the app's **packet ID** (section 2a). iPhone: goes up by one per press (the app restarted at `02` once). Published captures: random-looking values, spread within a command |
| 10 | param | `08` | the **product page**: which tree model the packet is for (section 2a). `08` in every capture from this model |
| 11 | **command** | see section 4 | the app's **key** number |
| 12 | arg | `ff` | in every capture; fixed `ff` in the app's code |
| 13 | **B** | usually `01` on the iPhone | in the Android app, that key's **click counter**; see below |
| 14-15 | CRC | little endian | over bytes 0-13 |

### B

* **Published Android captures:** `B = A - K(command) mod 256`, with K = `01` (power), `57` (steady warm white), `bf` (steady multicolor), `07`
  (twinkle warm white), `2c` (slow fade warm white), `47` (slow fade multicolor). The rule behind those six numbers is not known, so this only helps
  for those six commands.
* **iPhone:** `01` for every button except Dimmer. A Dimmer packet carries a count of Dimmer presses: six presses in a row in a freshly
  started app were heard as A `02` to `07` with B `01` to `06`, one higher each press, and after many earlier presses and holds single
  Dimmer packets carried `0x24` and `0x36`. Separately, in one listening session B went from `01` to `02` after a second Timer press and
  stayed `02` on the command after it; after the app was restarted it was `01` again with A back at `02`. So B looks like state the app
  carries (a Dimmer press count, a Timer step), not a constant. What the tree does with it is not known: on the tree these notes come
  from, the Dimmer has no visible effect at any count.

### 2a. What the Android app's own code says

Everything above was worked out from the radio side. [StableEnough/ledup](https://github.com/StableEnough/ledup) (MIT) came at it from the other
side: it rebuilt the encoder from the LEDUP 3.7 Android app and checked it byte for byte against the app's native library. Its
[PROTOCOL.md](https://github.com/StableEnough/ledup/blob/main/PROTOCOL.md) is the fuller reference. Read against this page, it names the fields
(compared on paper; the two encoders were not run against each other here):

| this page | in the app's code |
|---|---|
| bytes 3-5 `08 00 5a` | a fixed encoder address `5a 00 10`, not a device address and not selectable |
| bytes 6-8 ident | three fixed `ff` bytes at the start of the body (Android). The iPhone app sends `00 00 00` there; that project covers Android only |
| byte 9, **A** | the packet ID: starts at 1, up by one per press of any key, wraps 255 to 1 |
| byte 10, param | the product **page**: one number per product the app supports |
| byte 11, command | the **key** number, from that product's own key table |
| byte 12, arg | fixed `ff` |
| byte 13, **B** | that key's click counter: starts at 0, up by one per press of that key, low byte only |

**Products and pages.** The app has 16 products, each with its own page and key table. The tree these notes come from is `nctr010f`, page 8, and
that is the product ID the online manuals for the Home Decorators Collection Grand Duchess trees say to enter in the app (this one is model
21LE31010).

| product ID | page | | product ID | page |
|---|---|---|---|---|
| wtrtd200f | 1 | | nptr043fm | 9 |
| ptr043f | 2 | | nctr015f | 10 |
| ptr002m | 3 | | ctr016f | 11 |
| wtr116f | 4 | | ctr018f | 12 |
| ptrs052f | 5 | | nctr016f | 13 |
| ctr015f | 6 | | wtr136f | 253 |
| ctr010f | 7 | | wtr005b | 254 |
| nctr010f | 8 | | ctr003b | 255 |

So a different model most likely needs a different byte 10 as well as different key numbers. That project's `commands.json` lists every
product's keys; `tree.py raw` takes `--param` for the page. Only page 8 has been tried on a tree here.

**The key table matches.** Its 13 keys for `nctr010f` are the 13 commands in section 4, number for number (it labels `0e` "Clock"). The demo
cycle `1e` found by sweeping is not in the app's table.

**This probably explains the K table under B.** If both counters rise by one on each press of the same key, then B minus A stays the same for
that key within a session, which is the `B = A - K(command)` pattern in the published captures. That is an inference from the two descriptions,
not something measured. The iPhone does not fit it: there B stayed `01` for most buttons.

That project states its encoding has not been tried on real lights. The observations in section 5 here are from a real tree, so the two fill
each other's gaps.

### CRC

Take plaintext bytes 0-13. Reverse the bit order inside each byte. Run CRC-16/CCITT over them (polynomial `0x1021`, no reflection, **initial value
`0x838F`**, no final XOR); in Python that is `binascii.crc_hqx(data, 0x838F)`. Reverse all 16 bits of the result and store it low byte first
at bytes 14-15. This verified on all 36 published packets and on every packet heard from the iPhone.

## 3. Repeats

An app press is repeated on air for a few seconds (three to six copies were heard per press). The tree appears to ignore a packet identical to
the one it last saw, which is why the published table has six variants per command and why the iPhone changes A on every press. The Linux tool
increments A on every send.

## 4. Command table (stock app, one tree)

Heard from the stock iPhone app, one button at a time:

| button | command | notes |
|---|---|---|
| Demo | `aa` | worked at first, later stopped on the tree it was tried on, see [FINDINGS.md](FINDINGS.md) |
| Dimmer | `11` | see observations: no visible dimming on this tree |
| Timer | `0e` | hours not mapped |
| Steady WW (warm white) | `16` | |
| Steady MLT (multicolor) | `13` | |
| Twinkle WW | `0c` | |
| Slow Fade WW | `19` | |
| Slow Fade MLT | `14` | |
| Slow Color Variable | `0a` | |
| Fast Flip | `18` | |
| Slow Flip | `06` | |
| Slow Fade | `07` | |
| Power | `10` | taken from the published captures; not pressed in the listening session. A toggle |

The other 243 command numbers were not seen from the app. A full sweep on one tree is in [FINDINGS.md](FINDINGS.md) (it found `1e` as a demo cycle). Your model may use a different map: see [MAPPING-YOUR-TREE.md](MAPPING-YOUR-TREE.md).

## 5. What was observed on one tree

* **Every well-formed packet makes the tree give a faint flash.** This includes command numbers that do nothing else, so the flash means
  "packet received and parsed" (the CRC was good), not "command understood". An acknowledgement, not a command.
* **Fast Flip (`18`) and Slow Flip (`06`) only worked when the packet copied the phone's style**: ident `00 00 00`, a counter in A, B `01`. In the
  published style (ident `ff ff ff`, A random, B = A) with a wrong B they were ignored, while several other commands (the published power and modes, `0a` and `07`)
  worked in both styles. So the tree is sensitive to some of these fields for some commands. Which field matters (ident, B, or A)
  was not isolated.
* **The Dimmer button only produces the faint flash** on this tree, also in the stock app. This model appears not to dim.
* **Timer** (`0e`): the tree flashes; the stock timer's hours are not mapped, and a timer command may switch the tree off later.
* **Power** is a toggle and the tree reports nothing back, so any "on/off" state held by a remote is a guess.

## 6. Unknown

* Why B on the iPhone is usually `01` when the Android app counts clicks there (section 2a), and what the tree does with it.
* What bytes 0-2 are in the app's terms (section 2a covers 3-13), and whether a tree of another product accepts anything but its own page in byte 10.
* Whether the ident bytes select a tree or a remote, and whether a second tree needs its own.
* The Timer's hours, and what the Dimmer does on a model that dims.
* Everything about command numbers not seen from the stock app.
* Whether the tree accepts the iPhone transport from a non-Apple radio.
* Whether other models use the same whitening seeds and CRC (the family looks shared; the details here are from one tree).

## Sources and licenses

Protocol **facts** only; no code was copied from any of them.

* **[ottoxgam/LEDUP-Christmas-Tree](https://github.com/ottoxgam/LEDUP-Christmas-Tree)**: the 36 published Android packets in the ESPHome sketch
  `ledup_bridge.yaml`, which this work started from. Only the data (the packet bytes) is used here, as test vectors and as the optional
  `published` style table in `settings/tree.json`; nothing else from that repository is included.
* **NicoIIT/ha-ble-adv** (MIT license): documents the family this tree belongs to: the `F0 FF 6D B6 43` header, the 7-bit LFSR whitening with
  `0x11` feedback, and the "bit-reversed CCITT, bit-reversed result, little endian" CRC scheme. The seeds, CRC initial value, field layout and
  command numbers here are different and were found independently.
* **[StableEnough/ledup](https://github.com/StableEnough/ledup)** (MIT license): the field names in section 2a, the product and page table, and the
  confirmation of the key table come from its PROTOCOL.md and `commands.json`. Found after the work above was done; nothing here was derived from
  its code.
* Everything else is from listening to the stock app on one phone and trying packets on one tree.
