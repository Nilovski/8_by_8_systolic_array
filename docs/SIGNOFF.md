# Signoff record: TTIHP27a layout at 15 ns (66.7 MHz)

This record covers protocol behaviour, pin-level regression, post-route
timing and electrical violations for one layout:

| | |
| --- | --- |
| Branch / commit | `ttihp27a` at `f05f052` (later docs-only commits leave `src/` unchanged) |
| CI runs | `gds` run 48744351582 (gds, gl_test, precheck pass); `test` run 48744351576 |
| Flow | LibreLane 3.1.0rc1 via `TinyTapeout/tt-gds-action@ttihp27a`, IHP `ihp-sg13cmos5l`, 4x4 tiles |
| Die | 854.40 x 710.64 um |
| Reports kept | `GDS_logs` / STA artifacts of that run (90 days) |

Any other layout must be signed off again.

## 1. Protocol behaviour

Two decoder behaviours did not match the documentation. Both were fixed in
`src/interface/command_decoder.sv`, not documented around. The behaviour is
described in `docs/info.md`.

| Case | Before | Now |
| --- | --- | --- |
| Command sent while the final reply byte waits (e.g. CLEAR_GEMM with `TX_READY=0` on the ID reply) | Executed, ERROR=0 | Discarded, ERROR=1, pending byte kept on `uo_out` |
| READ_C sent while busy, host stalls past run completion | Mix of old and new C, ERROR=1 | 32 x `0xFF` (each element `0xFFFF`, BF16 NaN), ERROR=1 |
| READ_C_ELEMENT opcode while busy, index after completion | Real element, ERROR=0 | `0xFFFF`, ERROR=1 |

A reply lasts until the host has accepted its last byte (state `S_TX`, the
hand-over cycle, or a byte pending in `tx_byte_interface`). Reads are
judged when the opcode arrives. The cost is one extra flop (`rd_busy`).

## 2. Pin-level regression

`test/test.py` and `test/test_protocol.py` drive only the TT pins, so they
run unchanged on RTL and on the routed netlist.

| Run | Result |
| --- | --- |
| RTL, CI `test` job (run 48744351576) | pass |
| Routed netlist of this layout, CI `gl_test` | 28/28 |

The gate-level job uses functional cell models with unit delay. It shows
that the netlist matches the RTL, not that it meets timing; timing is in
section 3.

## 3. Post-route timing at 15 ns

- `CLOCK_PERIOD` = 15 ns (66.7 MHz), matching `clock_hz: 66666667` in
  `info.yaml`. The Tiny Tapeout GPIO pads, not the logic, set this limit.
- Place and route use `src/pnr.sdc` (default TT constraints plus
  `set_max_fanout 6`). Signoff STA uses `src/signoff.sdc`, an unmodified
  copy of the default constraints.

| Corner | Setup WS (ns) | Hold WS (ns) | Setup / hold violations | Max slew | Max cap | Max fanout |
| --- | ---: | ---: | :---: | ---: | ---: | ---: |
| `nom_slow_1p08V_125C` | +4.874 | +0.599 | 0 / 0 | 0 | 0 | 0 |
| `nom_typ_1p20V_25C` | +8.526 | +0.282 | 0 / 0 | 0 | 0 | 0 |
| `nom_fast_1p32V_m40C` | +10.078 | +0.103 | 0 / 0 | 0 | 0 | 0 |

Setup and hold close at all three corners with zero total negative slack.
The slow-corner slack implies about 10.1 ns of internal logic delay
(roughly 99 MHz), so the 15 ns target leaves margin. Worst clock skew is
0.40 ns (setup) and -0.50 ns (hold), both at the slow corner.

Routing DRC (544 at the first iteration, 0 at the end), Magic DRC, LVS and
antenna (nets and pins) are all 0, and TT precheck passes.

## 4. Electrical violations

All slew, capacitance and fanout counts are 0 at every corner.

The one persistent failure during closure was max fanout. Antenna repair
added diodes to nets that design repair had already left at the fanout
limit, which pushed them over at signoff. Three changes in
`src/config.json` fixed it:

1. `PNR_SDC_FILE` = `src/pnr.sdc`, which repairs fanout to 6 during place
   and route, leaving headroom for antenna diodes.
2. `RUN_POST_GRT_DESIGN_REPAIR` = true.
3. `meta.substituting_steps` runs `OpenROAD.RepairDesignPostGRT` again
   right after `OpenROAD.RepairAntennas`.

`GRT_ANTENNA_REPAIR_MARGIN` and `CTS_SINK_CLUSTERING_*` were tried and had
no effect on the count.

## Implementation summary

| Metric | Value |
| --- | ---: |
| Standard-cell area (excluding fill) | 272,483 um^2 |
| Utilization | 45.7 % |
| Standard cells (excluding fill) | 19,885, of which 1,744 flip-flops, 4,484 timing-repair buffers (2,335 for hold), 393 clock buffers |
| Routed wirelength | 801,384 um |
| Reported total power estimate | 10.4 mW |

## Reproducing

```sh
pip install -r test/requirements.txt
make -C test                 # RTL: test.py + test_protocol.py
```

Gate-level results, STA and per-corner slew/cap/fanout come from the `gds`
workflow. Its annotations list the numbers above.
