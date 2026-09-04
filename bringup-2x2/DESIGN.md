# Design notes: 2×2 output-stationary systolic array

A bring-up rig for the 8×8 BF16 array. Integer MACs, so the datapath can be
verified against a trivially correct reference before a floating-point unit is
introduced.

Read this once for the shape, then work through the derivations in §3 with a
pen. If you can reproduce §3 on a whiteboard without this document, you
understand the design. If you can only recite it, you don't — and that gap is
visible in about two follow-up questions.

---

## 1. What a systolic array is

A matrix multiply `C = A × B` is `N²K` multiply-accumulates. A general-purpose
core does them one (or a few) at a time, and every operand makes a round trip
to a register file. The energy cost is dominated by data movement, not by the
arithmetic.

A systolic array lays the MACs out as a physical mesh and moves operands
between *neighbouring* PEs on every clock. Each operand is fetched from memory
once and then reused by every PE it passes through. There is no register file
in the inner loop and no global broadcast — just short, local, point-to-point
wires, which is what makes it dense and low-power in silicon.

The name is Kung and Leiserson's (1978): data is pumped rhythmically through
the array like blood through tissue.

The cost is rigidity. The array does exactly one thing, the operands must
arrive at exactly the right cycle, and getting them there is the entire design
problem. That scheduling problem is §3.

---

## 2. Dataflow choice: why output-stationary

"Stationary" means: which operand stays put in the PE while the others move.
This is the first architectural decision and the one most likely to be probed,
because it determines the whole rest of the design.

| Dataflow | What stays in the PE | Moves | Good when |
|---|---|---|---|
| **Weight-stationary** | one element of B (a weight) | activations stream through, partial sums stream through | weights are reused across many inputs — large batches, fixed model |
| **Output-stationary** | the accumulator `C[i][j]` | both A and B stream through | K is large; you want no partial-sum traffic |
| **Input-stationary** | one element of A | weights and partial sums move | rarely the best pick |

This design is **output-stationary**: `C[i][j]` is born, accumulated, and dies
inside PE(i,j). It never moves.

**The argument for it here**, in order of weight:

1. **No partial-sum movement.** In a weight-stationary array the partial sums
   march down the columns and every hop is a full accumulator-width transfer —
   32 bits here versus 8 for an operand. Output-stationary makes the widest
   value in the system the one that never moves. On a power-limited tile that
   matters more than it looks.

2. **Accumulator precision is free.** Because the accumulator is local, it can
   be as wide as you like without widening any inter-PE wire. For the BF16
   version this is the whole ballgame: BF16 operands with an FP32 accumulator
   is the standard arrangement precisely because BF16 accumulation loses
   catastrophically, and output-stationary gives that for free.

3. **No weight-load phase.** Weight-stationary arrays need the weights
   preloaded before streaming begins, which is dead cycles and a second control
   path. Here there's one uniform streaming phase.

**What it costs**, and be honest about this rather than pretending it's free:

- **Result readout is a problem.** Nothing moves at the output side, so getting
  N² accumulators out requires either a drain chain or a mux. At 8×8 that's a
  64-way mux over 32-bit accumulators, and under an 8-bit pin budget the
  results have to be serialised out a byte at a time. A weight-stationary array
  gets its results at the bottom edge almost for free. **This is the real cost
  of the choice** and it's the honest answer if asked what's bad about it.
- **Operand bandwidth is higher.** Both A and B stream, so both edges are busy
  every cycle, where a weight-stationary array only streams activations.
- **Weight reuse across GEMMs is zero.** Every run re-streams B. Fine for a
  demo tile; a real inference accelerator running the same layer repeatedly
  would want weight-stationary.

The honest summary: output-stationary is right *for this tile* because the
accumulator precision requirement and the power budget dominate, and the
readout cost is bounded by N² being only 64. That reasoning would flip at
larger N.

---

## 3. The scheduling problem — derive this yourself

This is the core of the design. Everything else is plumbing.

### 3.1 The constraint

`C[i][j] = Σₖ A[i][k]·B[k][j]`

PE(i,j) computes that sum. So for every k, PE(i,j) must have `A[i][k]` and
`B[k][j]` *present on the same cycle*. A arrives from the west, B from the
north, and each takes one cycle per hop. The question is what to inject at the
edges, and when.

### 3.2 Set up the arrival times

Let A row i be injected at the west edge with some delay `α(i)` — meaning
`A[i][k]` enters PE(i,0) on cycle `k + α(i)`.

To reach PE(i,j) it must cross j PEs. Each PE registers its input and passes it
on, so each hop costs exactly one cycle:

```
arrival of A[i][k] at PE(i,j)  =  k + α(i) + j
```

Symmetrically, let B column j be injected at the north edge with delay `β(j)`,
so `B[k][j]` enters PE(0,j) on cycle `k + β(j)` and crosses i PEs to reach row i:

```
arrival of B[k][j] at PE(i,j)  =  k + β(j) + i
```

### 3.3 Solve

Set them equal — that's the constraint:

```
k + α(i) + j  =  k + β(j) + i
        α(i) + j  =  β(j) + i
```

k cancels, which is the important structural fact: **if the constraint holds
for one k it holds for all of them.** One delay per row and one per column
schedules the entire multiply. That's why the scheduler is a handful of gates
and not a lookup table.

The obvious solution is `α(i) = i` and `β(j) = j`:

> **Delay row i by i cycles. Delay column j by j cycles.**

That is the whole scheduler. Both operands then meet at PE(i,j) on cycle
`k + i + j`.

(Note `α(i) = i + c` works for any constant c — the solution is only unique up
to a global offset. c = 0 is just the earliest start.)

### 3.4 Run length

The last accumulation anywhere in the array happens at the largest value of
`k + i + j`, which is at the far corner with the last k:

```
t_last = (K-1) + (N-1) + (N-1)
```

Cycles are counted from 0, so the array must be enabled for

```
T = t_last + 1 = K + 2(N-1)
```

At N = K = 2: `T = 2 + 2 = 4`. At N = K = 8: `T = 8 + 14 = 22`.

Sanity-check the shape: T is dominated by K once the array is much bigger than
the pipeline depth, which is the point — a big array amortises its fill and
drain cost. The `2(N-1)` term is pure overhead, and it's why you want K ≫ N.

### 3.5 What the edges carry when there's no data

Row i only has real data on cycles `i … i+K-1`. Outside that window the design
injects **zero**. Zero is safe because `acc + 0·x = acc` — a zero operand is a
no-op for an accumulator.

This is free for integers. **It is an assumption about the MAC, not a fact**,
and it's the thing to raise with Hasan: an FP unit must satisfy `x + 0.0 = x`
exactly, including for signed zero and denormal inputs. Most do. But it's a
requirement the array is silently imposing on his unit, and requirements you
impose silently are the ones that bite.

---

## 4. The schedule, actually running

Real output from `make trace` — the directed case, `A = [1 2; 3 4]`,
`B = [5 6; 7 8]`. `acc_before` is the accumulator value *entering* that cycle,
before the cycle's product is added.

```
cycle t=0  a_west=[   1    0]  b_north=[   5    0]  clr=1
      PE(0,0)  a_in=   1  b_in=   5   acc_before=0
      PE(0,1)  a_in=   0  b_in=   0   acc_before=0
      PE(1,0)  a_in=   0  b_in=   0   acc_before=0
      PE(1,1)  a_in=   0  b_in=   0   acc_before=0
cycle t=1  a_west=[   2    3]  b_north=[   7    6]  clr=0
      PE(0,0)  a_in=   2  b_in=   7   acc_before=5
      PE(0,1)  a_in=   1  b_in=   6   acc_before=0
      PE(1,0)  a_in=   3  b_in=   5   acc_before=0
      PE(1,1)  a_in=   0  b_in=   0   acc_before=0
cycle t=2  a_west=[   0    4]  b_north=[   0    8]  clr=0
      PE(0,0)  a_in=   0  b_in=   0   acc_before=19
      PE(0,1)  a_in=   2  b_in=   8   acc_before=6
      PE(1,0)  a_in=   4  b_in=   7   acc_before=15
      PE(1,1)  a_in=   3  b_in=   6   acc_before=0
cycle t=3  a_west=[   0    0]  b_north=[   0    0]  clr=0
      PE(0,0)  a_in=   0  b_in=   0   acc_before=19
      PE(0,1)  a_in=   0  b_in=   0   acc_before=22
      PE(1,0)  a_in=   0  b_in=   0   acc_before=43
      PE(1,1)  a_in=   4  b_in=   8   acc_before=18
```

Trace PE(1,1), the hardest one, against the theory. It should fire on cycles
`k + i + j = k + 2`, i.e. k=0 on cycle 2 and k=1 on cycle 3:

- **t=2**: `a_in=3, b_in=6`. That's `A[1][0]=3` and `B[0][1]=6` — the k=0 term. ✓
- **t=3**: `a_in=4, b_in=8`. That's `A[1][1]=4` and `B[1][1]=8` — the k=1 term. ✓
- Result: `3·6 + 4·8 = 18 + 32 = 50`, and `C[1][1] = 50`. ✓

Also worth noticing: at t=0 only PE(0,0) has real data, and at t=3 only
PE(1,1) does. Utilisation is 1/4, 3/4, 3/4, 1/4 — averaging 50%. That's the
fill-and-drain overhead of `2(N-1)`, and it's brutal at N=2 and mild at N=8
with large K. If asked about efficiency, this is the number: **`K / (K + 2(N-1))`**.

---

## 5. Module structure

| Module | Responsibility |
|---|---|
| `mac_unit.sv` | multiply-accumulate. **The only module that knows the number format.** |
| `pe.sv` | one MAC + the two propagation registers |
| `systolic_array.sv` | N×N mesh, edge injection, accumulator collection |
| `gemm_top.sv` | operand registers, skew scheduler, run FSM, handshake |

### The MAC contract

```
clr && en  : acc <= 0 + a·b      start a new dot product
en         : acc <= acc + a·b    accumulate
clr only   : acc <= 0
neither    : hold
```

`clr` must be assertable on the *same* cycle as the first `en`. If clearing
needed its own cycle, every GEMM would cost an extra cycle and back-to-back
runs would need a gap. Folding it into the first accumulate avoids both.

Operands are declared as plain `logic [DATA_W-1:0]` — unsigned, uninterpreted.
Signedness lives inside `mac_unit` and nowhere else. That's deliberate: it's
what makes the array format-agnostic and lets a BF16 unit drop in without
touching another file.

### The one subtle timing point

In `pe.sv`, the MAC consumes `a_in`/`b_in` on the *same* cycle those values are
registered into `a_out`/`b_out`. If instead the MAC consumed the registered
outputs, every PE would see its operands one cycle later than the schedule
assumes, and the array would produce plausible, consistent, wrong answers.

This is the classic bug in this design. It is invisible at PE(0,0) — which has
no skew and no hops — and only shows up at PE(1,1). That's exactly why the
debug ladder is "check PE(0,0) first, then PE(1,1)": if (0,0) is right and
(1,1) is wrong, the MAC is fine and the problem is timing.

---

## 6. Verification

`tb/sim_main.cpp` is a Verilator C++ testbench checking against a plain integer
matmul reference:

- **Directed case** — small values, hand-checkable.
- **Signed corner case** — operands at ±128, exercising the sign path and the
  accumulator width.
- **200 randomised cases** with full-range int8 operands.
- **Three array sizes** — N=K=2, 4, 8. Same RTL, parameters only.

All passing.

If asked what you verified against, the answer is "a golden model, over 200
randomised cases plus signed corners, at three array sizes" — not "the waveform
looked right." The distinction is the whole difference between having verified
something and having looked at it.

**What is *not* verified**, and say so if it comes up:

- No formal properties. The 4-bit shift register got SymbiYosys; this hasn't.
  An obvious next step is an equivalence or bounded-model check on the
  scheduler.
- No gate-level simulation, no timing closure, no synthesis. This is RTL only.
- The result readout is modelled as a parallel read of all N² accumulators. The
  real 8-bit-pin serialisation is not modelled here at all.
- Back-to-back `start` with no idle cycles is not stressed.

---

## 7. The BF16 swap

Everything outside `mac_unit.sv` carries operands as opaque bit vectors, so:

1. Fill in `rtl/mac_bf16_stub.sv`, rename the module to `mac_unit`.
2. Point the Makefile's `RTL` list at it.
3. Build with `DATA_W=16`, `ACC_W=32`.
4. If the unit is pipelined with latency L, set `MAC_LATENCY=L` on `gemm_top`
   — it holds the array enabled L extra cycles so the pipe drains before `done`.

BF16 → FP32 widening is free: `{bf16, 16'b0}`. BF16 is FP32 with 16 mantissa
bits removed, which is exactly why it exists.

### Questions for Hasan

These are questions, not positions — the answers depend on his unit.

1. **Does the unit satisfy `x + 0.0 = x` exactly?** The array injects zero
   operands on every fill and drain cycle (§3.5). If it doesn't hold for signed
   zero or denormals, the schedule needs real predication instead of zeros.
2. **What's the accumulator latency, and can the feedback path close at one
   result per cycle per PE?** A pipelined multiplier with a single-cycle
   accumulate drops in with `MAC_LATENCY`. A fully pipelined FMA whose result
   feeds its own next input cannot sustain 1/cycle, and then the array has to
   be restructured — either throttled, or K-interleaved so independent dot
   products fill the pipeline slots. This is the one decision that could change
   the array structure, so it's worth settling early.
3. **FP32 accumulator, or something wider?** Output-stationary makes this free
   in wiring terms, so the only cost is PE area.
4. **Rounding mode?** The C++ golden model has to match it exactly, or the
   randomised regression becomes useless.

---

## 8. Scaling to 8×8

Verified working at N=K=8 — but "the simulation passes" and "it fits on a
Tiny Tapeout tile" are very different claims, and only the first is established.

What actually gets hard:

- **64 BF16 MACs on one SKY130 tile.** Area is the binding constraint, and an
  FP32 FMA is not small.
- **The 8-bit pin budget.** 128 bytes of operands in, 64 FP32 accumulators out,
  through an 8-bit ready/valid port. The serialisation dominates the runtime:
  22 compute cycles versus hundreds of I/O cycles. **The array is not the
  bottleneck; the pins are.** That is probably the most interesting thing about
  the real design and the honest framing of it.
- **The 64-way result mux**, which is the cost of output-stationary coming due.
- **Timing.** The MAC accumulator feedback is the critical path, and it doesn't
  get shorter with N — but the operand fanout at the edges does grow.

---

## 9. Check yourself

Answer without looking. If any of these needs the document, that section isn't
yours yet.

1. Why does k cancel in §3.3, and why does that matter structurally?
2. `α(i) = i` isn't the only solution. What's the general one, and why pick
   this one?
3. Derive T from scratch. Then: what's the array's utilisation, as a formula?
4. Why is `C[i][j]` staying put the thing that makes a wide accumulator cheap?
5. If PE(0,0) is correct and PE(1,1) is wrong, what's the bug — and why does
   that follow?
6. What's the *worst* thing about output-stationary here?
7. What breaks if the FP MAC doesn't satisfy `x + 0.0 = x`?
8. Why is the tile's bottleneck the pins rather than the MACs?
