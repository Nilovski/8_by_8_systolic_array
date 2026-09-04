# 2x2 integer systolic array — bring-up rig

A small output-stationary systolic array with integer MACs, to isolate systolic
scheduling from BF16 arithmetic. Slots before "Add 2x2 systolic array" in the
commit sequence if useful.

**Provenance:** RTL, testbench and docs here are AI-generated. I built, ran and
verified it, and am rewriting the RTL myself to own the design. The results
below are real.

## Run

    make run RTLDIR=rtl        # directed + signed corner + 200 random vs golden
    make trace RTLDIR=rtl      # per-cycle, per-PE dump
    make run RTLDIR=rtl N=8 K=8

Passing at N=K=2, 4 and 8 — same RTL, parameters only.

## Files

| File | Role |
|---|---|
| `rtl/mac_unit.sv` | integer MAC — the swap point for a BF16 unit |
| `rtl/pe.sv` | PE: MAC + east/south propagation registers |
| `rtl/systolic_array.sv` | NxN mesh |
| `rtl/gemm_top.sv` | operand registers, skew scheduler, run FSM |
| `rtl/mac_bf16_stub.sv` | BF16 skeleton, identical port list |
| `tb/sim_main.cpp` | Verilator C++ testbench + golden model |
| `DESIGN.md` | derivations, dataflow argument, open questions on the FP MAC |

## Not done

No Cocotb, no Tiny Tapeout wrapper, no synthesis or timing. The 8-bit pin
serialisation is not modelled — results are read as N^2 parallel accumulators.
