# Signoff record: 10 MHz layout

This record answers the review items on protocol behaviour, pin-level
regression, post-route timing and electrical violations. It applies to one
layout only:

| | |
| --- | --- |
| Commit | `d9026d8` on branch `protocol-timing-signoff` (later docs-only commits leave `src/` unchanged; check the hashes) |
| CI run | `gds` run 47375418006 (gds, gl_test, precheck all pass) |
| Flow | LibreLane 3.0.14 via `TinyTapeout/tt-gds-action@ttsky26d`, sky130A, `sky130_fd_sc_hd`, 6x2 tiles |
| `src/config.json` SHA-256 | `7b2382355c2c0c487e3957000b1c6d24c31e7626ee2d712295764b0d7f53a28d` |
| `command_decoder.sv` SHA-256 | `23bf9e2beb9021c97c0bcf49a4e5974834c12ed418d185cdd9454907964550ce` |
| Reports kept | `sta-reports` artifact of that run (90 days): per-corner `checks.rpt`, `max.rpt`, `min.rpt`, final `metrics.json`, `resolved.json`, final netlist |

Any other layout must be signed off again, including a ChipFoundry (Caravel)
build of the same RTL, where the I/O path runs through different pads and
the host timing below has to be re-derived.

## 1. Protocol behaviour (RTL change)

Two decoder behaviours did not match the documentation. Both were fixed in
`src/interface/command_decoder.sv`, not documented around. The new
behaviour is in `docs/info.md`.

| Case | Before | Now |
| --- | --- | --- |
| Command sent while the final reply byte waits (e.g. CLEAR_GEMM with `TX_READY=0` on the ID reply) | Executed, ERROR=0 | Discarded, ERROR=1, pending byte kept on `uo_out` |
| READ_C sent while busy, host stalls past run completion | Mix of old and new C, ERROR=1 | 32 x `0xFF` (each element `0xFFFF`, BF16 NaN), ERROR=1 |
| READ_C_ELEMENT opcode while busy, index after completion | Real element, ERROR=0 | `0xFFFF`, ERROR=1 |

A reply now lasts until the host has accepted its last byte (state `S_TX`,
the hand-over cycle, or a byte pending in `tx_byte_interface`). Reads are
judged when the opcode arrives. The cost is one extra flop (`rd_busy`).

## 2. Pin-level regression

`test/test_protocol.py` has 11 cases. Each drives only the TT pins and ends
with the next legal command, so it runs unchanged on RTL and on the routed
netlist.

| Run | Result |
| --- | --- |
| Old RTL (`150c733`), new cases only | 7 fail, 4 pass: reproduces both review findings |
| New RTL, local Icarus | 25/25 (14 existing + 11 new) |
| New RTL, CI `test` job | pass |
| Routed netlist of this layout, CI `gl_test` | 25/25 |

The gate-level job uses functional cell models with unit delay. It shows
that the netlist matches the RTL, not that it meets timing; timing is
covered by section 3.

## 3. Post-route timing at 10 MHz

The reference build was constrained at 20 ns (50 MHz), while `info.yaml`
advertises 10 MHz. Its worst setup slack was -0.695 ns at `max_ss`, and the
`gds` job on `main` (run 46061125104) fails on those setup violations. This
layout is constrained at the advertised clock:

- `CLOCK_PERIOD` = 100 ns (10 MHz).
- Host I/O: `IO_DELAY_CONSTRAINT` = 20 %, so every input (`ui_in`,
  `uio_in`, `rst_n`, `ena`) arrives up to 20 ns after the clock edge, and
  every output (`uo_out`, `uio_out`, `uio_oe`) must be valid 20 ns before
  the next edge. This is the assumed host contract. The real board and
  TT mux delays must fit inside it.
- Clock uncertainty, transition, driving cell and output load are the
  sky130A PDK defaults of the flow.

| Corner | Setup WS (ns) | Hold WS (ns) | Setup / hold violations | Max slew | Max cap | Max fanout |
| --- | ---: | ---: | :---: | ---: | ---: | ---: |
| `min_tt_025C_1v80` | +74.29 | +0.318 | 0 / 0 | 6 | 0 | 132 |
| `min_ss_100C_1v60` | +69.18 | +0.847 | 0 / 0 | 1911 | 0 | 132 |
| `min_ff_n40C_1v95` | +76.31 | +0.109 | 0 / 0 | 0 | 0 | 132 |
| `nom_tt_025C_1v80` | +74.07 | +0.324 | 0 / 0 | 65 | 0 | 132 |
| `nom_ss_100C_1v60` | +68.79 | +0.852 | 0 / 0 | 2526 | 0 | 132 |
| `nom_ff_n40C_1v95` | +76.17 | +0.110 | 0 / 0 | 0 | 0 | 132 |
| `max_tt_025C_1v80` | +73.89 | +0.329 | 0 / 0 | 138 | 0 | 132 |
| `max_ss_100C_1v60` | +68.49 | +0.859 | 0 / 0 | 2958 | 1 | 132 |
| `max_ff_n40C_1v95` | +76.06 | +0.111 | 0 / 0 | 0 | 0 | 132 |

Setup and hold close at all nine corners. The worst setup slack is +68.49 ns
(`max_ss`), and the worst hold slack is +0.109 ns (`min_ff`). Worst clock
skew is 0.45 ns (setup) and 0.68 ns (hold), both at `max_ss`. Routing DRC,
Magic DRC, LVS, antenna and power-grid are all 0, and TT precheck passes.

## 4. Electrical violations

The reference build (repair at `nom_tt` only) reported 3,633 slew, 13 cap
and 146 fanout violations. This layout repairs at `nom_tt`, `max_ss` and
`min_ff`, before and after global routing, with a 30 % slew margin.

| Class | Reference | This layout | Decision |
| --- | ---: | ---: | --- |
| Max fanout, clock tree | (in 146) | 129 | Accept |
| Max fanout, data nets | (in 146) | 3 | Accept |
| Max capacitance | 13 | 1 (`max_ss`) | Accept |
| Max slew, tt corners | 157 to 308 | 6 to 138 | Accept |
| Max slew, ss corners | up to 3,633 | 1,911 to 2,958 | Accept for this layout; reduce in the release RTL (below) |
| Max slew, ff corners | 39 to 83 | 0 | Fixed |

**Fanout, clock tree (129).** Every one is a CTS leaf buffer
(`clkbuf_leaf_*`, `clkbuf_8`) that drives 14 or 15 flops against
`MAX_FANOUT_CONSTRAINT` = 10. That limit is a synthesis proxy for
data-path load. CTS sizes leaf buffers for its own targets, and what
matters for the clock (latency, skew, transition) is in the STA above:
skew 0.45 ns or less for setup, and hold met at every corner.
Rationale: accepted, no electrical consequence.

**Fanout, data nets (3).** These are `_06487_` (`a221o_2`), `fanout568`
and `fanout836` (`buf_2`). Their load is checked directly by the slew and
cap limits, and they are timed with 68 ns of setup slack. Rationale:
accepted.

**Capacitance (1).** `fanout535/X` carries 81.99 fF against 81.49 fF at
`max_ss` only, 0.6 % over. All tt and ff corners are clean. Rationale:
accepted.

**Slew.** The limit violated is `MAX_TRANSITION_CONSTRAINT` = 0.75 ns,
the sky130A PDK's flow default. The standard-cell libraries are
characterised to 1.5 ns. The worst transitions on this layout are:

| Corner | Worst slew (ns) |
| --- | ---: |
| `max_ss` | 1.505 |
| `nom_ss` | 1.413 |
| `min_ss` | 1.283 |
| `max_tt` | 0.950 |
| `nom_tt` | 0.892 |
| `min_tt` | 0.810 |
| ff corners | all under 0.75 |

So every transition is inside the library tables, apart from a few pins at
`max_ss` that exceed them by 5 ps or less. STA timed these real transitions
and still closes with 68 ns of setup and positive hold everywhere. The
remaining cost is slower edges in a hot, low-voltage, slow-process die:
more short-circuit power (total power is 1.46 mW at tt) and more noise
sensitivity on those nets. At 10 MHz neither threatens function.

The CI trace (`ci_summary.py trace`) names the sources. At `max_ss`, about
a third of the slew violators sit on three nets:

| Root net | Driver | Violating pins |
| --- | --- | ---: |
| `rst_n` | input port | 417 |
| `feeding` (`data_prep_unit`) | `dfxtp_2` | 348 |
| `_03150_` (decoded control) | `o21a_2` | 244 |

The rest are row-engine state bits (`j`, `u_mac.st`) and decoded enables,
each with 11 to 95 pins.

Rationale: slew is accepted for this layout, since it is timed and inside
the characterised range. Two RTL follow-ups would remove most of it for
the release layout and are not yet done:

1. Synchronise and register `rst_n` once, then fan it out from that flop
   (a reset tree with a strong root), instead of from the input port.
2. Duplicate `feeding` per row (or register a local copy per lane group)
   so no single flop drives 348 pins.

Both change the netlist, so this record would need to be redone after them.

## Reproducing

```sh
pip install -r test/requirements.txt
make -C test                 # RTL: test.py + test_protocol.py
```

Gate level, STA, slew/cap/fanout per corner and the violator trace come
from the `gds` workflow. Its annotations list the numbers above, and the
`sta-reports` artifact keeps the full reports.
