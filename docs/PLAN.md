# 8×8 BF16 Output-Stationary Systolic Array

> **Historical plan.** This is the original SKY130 bring-up plan (10 MHz, 8x8 target). The shipped design is a 4x4 array on the IHP TTIHP27a shuttle at 66.7 MHz; see [VALIDATION.md](VALIDATION.md) and [SIGNOFF.md](SIGNOFF.md) for the current state.

Tiny Tapeout / SKY130 implementation project for an **8×8 output-stationary BF16 systolic array**.

## Project objective

Build a Tiny Tapeout-compatible matrix accelerator with:

- 8×8 output-stationary systolic array
- 64 BF16 processing elements
- Existing BF16 multiplier
- Existing BF16 adder
- 64-entry BF16 A buffer
- 64-entry BF16 B buffer
- 64 BF16 output accumulators
- 8-bit serialized host interface
- Simple command/instruction decoder
- `8×8 × 8×8 → 8×8` BF16 matrix multiplication

Development order:

```text
Tiny Tapeout placeholder
        ↓
Host byte interface
        ↓
BF16 PE
        ↓
2×2 systolic array
        ↓
8×8 systolic array
        ↓
A/B buffers
        ↓
Input scheduler
        ↓
GEMM controller
        ↓
Instruction decoder
        ↓
Result serialization
        ↓
Full RTL verification
        ↓
Synthesis / area check
        ↓
Physical implementation
        ↓
Gate-level verification
```

The first goal is **not** to build the whole accelerator. First get a trivial Tiny Tapeout design through simulation, synthesis and hardening. Then replace the placeholder incrementally.

---

# 1. Install development tools

Assume Ubuntu Linux.

```bash
sudo apt update

sudo apt install -y \
    git \
    make \
    python3 \
    python3-venv \
    python3-pip \
    iverilog \
    verilator \
    gtkwave
```

Check:

```bash
git --version
python3 --version
iverilog -V
verilator --version
```

Use Python 3.11 or newer for the current Tiny Tapeout / LibreLane flow.

---

# 2. Install Docker

Install Docker Engine, then verify:

```bash
docker --version
docker run hello-world
```

Make sure Docker can be run by the current user.

---

# 3. Start from the Tiny Tapeout SKY130 template

Use the Tiny Tapeout SKY Verilog template:

```text
https://github.com/TinyTapeout/ttsky-verilog-template
```

Create a project from the template and clone it locally.

Example:

```bash
git clone <YOUR_REPOSITORY>
cd 8_by_8_systolic_array
```

The project will contain roughly:

```text
8_by_8_systolic_array/
├── .github/
├── docs/
├── src/
│   ├── config.json
│   └── project.v
├── test/
├── info.yaml
├── LICENSE
└── README.md
```

---

# 4. Define the Tiny Tapeout top module

Use a unique Tiny Tapeout module name:

```text
tt_um_apex_bf16_systolic
```

Rename the project RTL file if desired:

```bash
mv src/project.v src/tt_um_apex_bf16_systolic.sv
```

Start with a trivial placeholder. Do not integrate BF16 yet.

```systemverilog
`default_nettype none

module tt_um_apex_bf16_systolic (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,

    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,

    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

    logic [7:0] test_reg;

    always_ff @(posedge clk) begin
        if (!rst_n)
            test_reg <= 8'h00;
        else
            test_reg <= ui_in;
    end

    assign uo_out = test_reg;
    assign uio_out = 8'h00;
    assign uio_oe  = 8'h00;

    wire _unused = &{ena, uio_in, 1'b0};

endmodule

`default_nettype wire
```

The Tiny Tapeout wrapper gives us:

```text
ui_in[7:0]
uo_out[7:0]

uio_in[7:0]
uio_out[7:0]
uio_oe[7:0]

ena
clk
rst_n
```

---

# 5. Configure `info.yaml`

Start with a placeholder tile allocation while bringing up the flow.

```yaml
project:
  title: "8x8 BF16 Output Stationary Systolic Array"
  author: "Apex Compute"
  discord: ""
  description: "8x8 BF16 systolic matrix multiplication accelerator"
  language: "SystemVerilog"
  clock_hz: 10000000
  tiles: "1x1"

  top_module: "tt_um_apex_bf16_systolic"

  source_files:
    - "tt_um_apex_bf16_systolic.sv"
```

`1x1` is only for the placeholder. The final tile size will be determined after synthesizing a PE and then the 8×8 array.

---

# 6. Get RTL simulation working

From the test directory:

```bash
cd test
pip install -r requirements.txt
```

Make sure `PROJECT_SOURCES` in the test Makefile includes:

```text
tt_um_apex_bf16_systolic.sv
```

Run:

```bash
make -B
```

First test only:

```text
reset
↓
send 0x55
↓
clock
↓
uo_out == 0x55
```

Do not move on until this works.

---

# 7. Inspect waveforms

```bash
gtkwave tb.vcd
```

Check:

```text
clk
rst_n
ui_in
test_reg
uo_out
```

At this point we know the Tiny Tapeout wrapper, simulation environment, clock and reset are correct.

---

# 8. Install Tiny Tapeout support tools

From project root:

```bash
git clone https://github.com/TinyTapeout/tt-support-tools tt
```

Create a Python environment:

```bash
mkdir -p ~/ttsetup
python3 -m venv ~/ttsetup/venv
source ~/ttsetup/venv/bin/activate
pip install -r ./tt/requirements.txt
```

---

# 9. Configure SKY130 / LibreLane

Example environment:

```bash
export PDK_ROOT=~/ttsetup/pdk
export PDK=sky130A
export LIBRELANE_TAG=3.0.3

pip install librelane==$LIBRELANE_TAG
```

Before final tapeout, verify the currently recommended Tiny Tapeout LibreLane version.

---

# 10. Harden the placeholder

Generate configuration:

```bash
./tt/tt_tool.py --create-user-config
```

Run hardening:

```bash
./tt/tt_tool.py --harden
```

Inspect warnings:

```bash
./tt/tt_tool.py --print-warnings
```

First major milestone:

```text
Placeholder RTL
    ✓ simulation
    ✓ synthesis
    ✓ place & route
    ✓ timing
    ✓ GDS
```

Only then begin accelerator integration.

---

# 11. RTL project structure

Recommended structure:

```text
src/
│
├── tt_um_apex_bf16_systolic.sv
│
├── interface/
│   ├── command_decoder.sv
│   ├── rx_byte_interface.sv
│   ├── tx_byte_interface.sv
│   └── status_register.sv
│
├── memory/
│   ├── operand_buffer_a.sv
│   └── operand_buffer_b.sv
│
├── compute/
│   ├── bf16_multiplier.sv
│   ├── bf16_adder.sv
│   ├── systolic_pe.sv
│   ├── systolic_array.sv
│   └── systolic_scheduler.sv
│
├── control/
│   └── gemm_controller.sv
│
└── output/
    └── result_mux.sv
```

Every RTL file must also be added to the Tiny Tapeout source list and simulation source list.

---

# 12. Freeze the external byte protocol early

Use the dedicated input/output buses as byte streams:

```text
ui_in[7:0]  = host input byte
uo_out[7:0] = host output byte
```

Use bidirectional pins for handshake:

```text
uio[0] = RX_VALID     input
uio[1] = RX_READY     output

uio[2] = TX_READY     input
uio[3] = TX_VALID     output
```

Example direction configuration:

```systemverilog
assign uio_oe[0] = 1'b0;
assign uio_oe[1] = 1'b1;
assign uio_oe[2] = 1'b0;
assign uio_oe[3] = 1'b1;
```

Keep `uio[7:4]` reserved for debug initially.

Architecture:

```text
Host
  |
  | 8-bit bytes
  v
+-------------+
| RX decoder  |
+-------------+
      |
      v
Accelerator
      |
      v
+-------------+
| TX encoder  |
+-------------+
  |
  | 8-bit bytes
  v
Host
```

---

# 13. Implement the byte receiver

Create:

```text
rx_byte_interface.sv
```

Suggested interface:

```systemverilog
module rx_byte_interface (
    input  logic       clk,
    input  logic       rst_n,

    input  logic [7:0] host_data,
    input  logic       host_valid,

    output logic       host_ready,

    output logic [7:0] rx_byte,
    output logic       rx_byte_valid
);
```

A transfer occurs when:

```text
host_valid && host_ready
```

Initially keep:

```text
host_ready = 1
```

and generate a one-cycle `rx_byte_valid` pulse.

Test this independently.

---

# 14. Implement TX and command loopback

Before BF16, build the full communication path.

Start with these commands:

```text
0x00  NOP
0x40  STATUS
0x41  ID
```

For example:

```text
HOST → 0x41
CHIP → 0xA8
```

This proves RX, instruction decode and TX before the compute engine exists.

---

# 15. Initial instruction set

```text
0x10    LOAD_A
0x11    LOAD_B
0x20    GEMM
0x21    CLEAR_GEMM
0x30    READ_C
0x31    READ_C_ELEMENT
0x40    STATUS
0x41    ID
```

Normal operation:

```text
LOAD_A
LOAD_B
CLEAR_GEMM
READ_C
```

`CLEAR_GEMM` means:

```text
C = A × B
```

`GEMM` without clearing means:

```text
C += A × B
```

---

# 16. Bring in existing BF16 arithmetic

Add the existing:

```text
bf16_multiplier.sv
bf16_adder.sv
```

Do not connect them to the array immediately.

Create standalone tests:

```text
test_bf16_multiplier.py
test_bf16_adder.py
```

Basic cases:

```text
1 × 1
1 × 2
-1 × 2
0 × N

1 + 1
1 + 2
negative numbers
zero
```

Then add random BF16 vectors against a software reference model.

---

# 17. Synthesize one BF16 MAC early

Instantiate one multiplier and one adder and synthesize/harden them before building 64 copies.

Measure:

```text
cell count
area
critical path
maximum frequency
```

This tells us if a literal 64-PE BF16 design is realistic for the selected Tiny Tapeout footprint.

---

# 18. Implement one systolic PE

Create:

```text
systolic_pe.sv
```

Datapath:

```text
             A_IN
               |
            A_REG
               |
      +--------+--------→ A_OUT
      |
      v
   BF16 MUL
      |
      v
   BF16 ADD ← ACC_REG
      |
      +--------→ ACC_REG


             B_IN
               |
            B_REG
               |
               +----------------→ B_OUT
```

Suggested interface:

```systemverilog
module systolic_pe (
    input  logic        clk,
    input  logic        rst_n,

    input  logic        clear_acc,

    input  logic [15:0] a_in,
    input  logic [15:0] b_in,

    input  logic        a_valid_in,
    input  logic        b_valid_in,

    output logic [15:0] a_out,
    output logic [15:0] b_out,

    output logic        a_valid_out,
    output logic        b_valid_out,

    output logic [15:0] acc_out
);
```

Core operation:

```text
if clear_acc:
    ACC = 0
else if a_valid && b_valid:
    ACC = ACC + A × B
```

A propagates left-to-right.

B propagates top-to-bottom.

C remains stationary in the PE.

---

# 19. Verify one PE

Example sequence:

```text
CLEAR

A=1 B=2
ACC=2

A=3 B=4
ACC=14

A=-1 B=2
ACC=12
```

Also verify A and B forwarding latency exactly.

---

# 20. Build a parameterized systolic array

Create:

```text
systolic_array.sv
```

Start with:

```systemverilog
parameter ROWS = 2;
parameter COLS = 2;
```

Connectivity:

```text
             B0       B1
             ↓        ↓

A0 ──────→ [00] ───→ [01]
            ↓         ↓

A1 ──────→ [10] ───→ [11]
```

Do not go directly to 8×8.

---

# 21. Verify 2×2 GEMM

Use:

```text
A = |1 2|
    |3 4|

B = |5 6|
    |7 8|
```

Expected:

```text
C = |19 22|
    |43 50|
```

Verify PE operand timing in the waveform.

---

# 22. Scale to 8×8

Change:

```systemverilog
ROWS = 8;
COLS = 8;
```

Generate all 64 PEs using nested `generate` loops.

Structure:

```text
PE00 PE01 PE02 ... PE07
PE10 PE11 PE12 ... PE17
PE20 PE21 PE22 ... PE27
...
PE70 PE71 PE72 ... PE77
```

Run synthesis immediately after this step.

---

# 23. Implement operand buffers

A buffer:

```systemverilog
logic [15:0] a_mem [0:63];
```

Mapping:

```text
A[row][k] = a_mem[row*8 + k]
```

B buffer:

```systemverilog
logic [15:0] b_mem [0:63];
```

Mapping:

```text
B[k][col] = b_mem[k*8 + col]
```

Both matrices are stored row-major.

Each BF16 value consumes two host bytes.

Recommended ordering:

```text
LOW BYTE
HIGH BYTE
```

---

# 24. `LOAD_A`

Protocol:

```text
0x10
A00_L
A00_H
A01_L
A01_H
...
A77_L
A77_H
```

Payload:

```text
64 BF16 = 128 bytes
```

The hardware automatically increments A addresses from 0 to 63.

---

# 25. `LOAD_B`

Protocol:

```text
0x11
B00_L
B00_H
B01_L
B01_H
...
B77_L
B77_H
```

Payload:

```text
64 BF16 = 128 bytes
```

---

# 26. Implement the systolic input scheduler

Create:

```text
systolic_scheduler.sv
```

Maintain:

```systemverilog
logic [5:0] compute_cycle;
```

For row `r`:

```text
k = compute_cycle - r
```

If:

```text
0 <= k < 8
```

inject:

```text
A[r][k]
```

For column `c`:

```text
k = compute_cycle - c
```

If:

```text
0 <= k < 8
```

inject:

```text
B[k][c]
```

This produces the systolic skew.

Expected beginning:

```text
cycle 0

A:
row0 = A00

B:
col0 = B00
```

```text
cycle 1

A:
row0 = A01
row1 = A10

B:
col0 = B10
col1 = B01
```

```text
cycle 2

A:
row0 = A02
row1 = A11
row2 = A20

B:
col0 = B20
col1 = B11
col2 = B02
```

Verify the scheduler separately before using the BF16 MACs.

---

# 27. Implement the GEMM controller

Create:

```text
gemm_controller.sv
```

FSM:

```text
IDLE
  ↓
CLEAR
  ↓
COMPUTE
  ↓
DRAIN
  ↓
DONE
```

Signals:

```text
clear_acc
compute_enable
compute_cycle
busy
done
```

The DRAIN state must account for the pipeline latency of the BF16 multiplier and adder.

---

# 28. `CLEAR_GEMM`

Opcode:

```text
0x21
```

Operation:

```text
clear all accumulators
        ↓
start scheduler
        ↓
run systolic array
        ↓
wait for pipeline drain
        ↓
done
```

Result:

```text
C = A × B
```

---

# 29. `GEMM`

Opcode:

```text
0x20
```

Same compute operation without clearing accumulators.

Result:

```text
C += A × B
```

---

# 30. Implement result selection

Create:

```text
result_mux.sv
```

Use:

```systemverilog
logic [5:0] result_index;
```

Mapping:

```text
0  → C00
1  → C01
...
7  → C07
8  → C10
...
63 → C77
```

Conceptually:

```text
row = result_index >> 3
col = result_index & 7
```

---

# 31. Serialize results

Each result is 16-bit BF16.

Return:

```text
LOW BYTE
HIGH BYTE
```

`READ_C` produces:

```text
C00_L
C00_H
C01_L
C01_H
...
C77_L
C77_H
```

Total output:

```text
64 BF16 = 128 bytes
```

---

# 32. `READ_C_ELEMENT`

Opcode:

```text
0x31
```

Payload:

```text
1 byte result index
```

Example:

```text
0x31 0x13
```

Index `0x13 = 19` selects:

```text
row = 19 >> 3 = 2
col = 19 & 7 = 3
```

and returns `C[2][3]` as two bytes.

This is useful for silicon bring-up and PE-level debugging.

---

# 33. `STATUS`

Opcode:

```text
0x40
```

Suggested status byte:

```text
bit 0 = busy
bit 1 = done
bit 2 = A_loaded
bit 3 = B_loaded
bit 4 = result_valid
bit 5 = error
bit 6 = reserved
bit 7 = reserved
```

---

# 34. Full host transaction

```text
HOST                           CHIP

0x10 LOAD_A
A matrix -------------------->

0x11 LOAD_B
B matrix -------------------->

0x21 CLEAR_GEMM ------------->

                systolic compute

0x40 STATUS ----------------->
                         <---- STATUS

0x30 READ_C ----------------->
                         <---- C00
                         <---- C01
                         <---- ...
                         <---- C77
```

---

# 35. Regression tests

Create separate tests:

```text
test_interface.py
test_bf16_mul.py
test_bf16_add.py
test_pe.py
test_array_2x2.py
test_array_8x8.py
test_scheduler.py
test_load_a.py
test_load_b.py
test_gemm.py
test_commands.py
test_full_chip.py
```

GEMM test cases:

### Identity

```text
A × I = A
```

### Reverse identity

```text
I × B = B
```

### All ones

```text
A = all 1
B = all 1

C = all 8
```

### Random BF16

Compare complete RTL output against a Python BF16 golden model.

---

# 36. Harden incrementally

Run:

```bash
./tt/tt_tool.py --harden
./tt/tt_tool.py --print-warnings
```

at each of these milestones:

```text
1. placeholder
2. byte interface
3. one BF16 multiplier/adder
4. one BF16 PE
5. 2×2 array
6. 8×8 array
7. buffers + scheduler
8. complete accelerator
```

Do not wait for the entire design before checking area and timing.

---

# 37. Tile sizing

Start the placeholder at:

```yaml
tiles: "1x1"
```

After the PE and full 8×8 array have been synthesized, increase the Tiny Tapeout tile allocation according to actual area and routing requirements.

Always rerun:

```bash
./tt/tt_tool.py --create-user-config
./tt/tt_tool.py --harden
```

after changing the tile allocation.

---

# 38. Gate-level verification

After hardening succeeds, run the same Cocotb tests against the hardened netlist.

Typical Tiny Tapeout flow:

```bash
make -B GATES=yes
```

The gate-level test should execute the same high-level sequence as RTL:

```text
LOAD_A
LOAD_B
CLEAR_GEMM
READ_C
```

---

# 39. Inspect physical layout

Useful commands from the Tiny Tapeout flow include:

```bash
./tt/tt_tool.py --open-in-openroad
```

and:

```bash
./tt/tt_tool.py --open-in-klayout
```

Inspect:

```text
PE placement
array density
routing congestion
clock tree
critical paths
A/B distribution
clear_acc fanout
large control fanout
```

For this design, check whether the 64 BF16 datapaths or the interconnect dominates area and routing.

---

# 40. Implementation milestones

## Milestone 0: Toolchain

- [ ] Git installed
- [ ] Python 3.11+
- [ ] Icarus / Verilator installed
- [ ] Cocotb works
- [ ] GTKWave works
- [ ] Docker works
- [ ] LibreLane installed
- [ ] SKY130 PDK available

## Milestone 1: Tiny Tapeout skeleton

- [ ] Tiny Tapeout template initialized
- [ ] Top module renamed
- [ ] `info.yaml` updated
- [ ] Placeholder RTL simulation passes
- [ ] Placeholder hardening passes
- [ ] Placeholder GDS generated

## Milestone 2: Communication

- [ ] Byte RX
- [ ] Byte TX
- [ ] ready/valid
- [ ] `ID`
- [ ] `STATUS`
- [ ] Cocotb host driver

## Milestone 3: BF16 datapath

- [ ] BF16 multiplier integrated
- [ ] BF16 adder integrated
- [ ] Standalone tests
- [ ] Standalone synthesis

## Milestone 4: PE

- [ ] A register
- [ ] B register
- [ ] BF16 multiply
- [ ] BF16 accumulate
- [ ] valid propagation
- [ ] clear accumulator
- [ ] PE test
- [ ] PE synthesis

## Milestone 5: Small systolic array

- [ ] Parameterized array
- [ ] 2×2 instantiation
- [ ] systolic connectivity
- [ ] 2×2 GEMM
- [ ] waveform verification

## Milestone 6: Full array

- [ ] 8×8 instantiation
- [ ] 64 PEs
- [ ] full-array synthesis
- [ ] area measurement
- [ ] timing measurement

## Milestone 7: Operand path

- [ ] A buffer
- [ ] B buffer
- [ ] BF16 byte assembler
- [ ] `LOAD_A`
- [ ] `LOAD_B`
- [ ] scheduler
- [ ] systolic skew

## Milestone 8: Compute controller

- [ ] `CLEAR`
- [ ] `GEMM`
- [ ] `CLEAR_GEMM`
- [ ] compute counter
- [ ] drain cycles
- [ ] busy / done

## Milestone 9: Output path

- [ ] 64-way result selection
- [ ] BF16 serializer
- [ ] `READ_C`
- [ ] `READ_C_ELEMENT`

## Milestone 10: Complete accelerator

- [ ] complete serial transaction
- [ ] random GEMM regression
- [ ] RTL simulation
- [ ] synthesis
- [ ] place and route
- [ ] timing closure
- [ ] gate-level simulation
- [ ] GDS inspection

---

# Recommended commit sequence

```text
commit 1
Tiny Tapeout template placeholder

commit 2
Add Cocotb placeholder test

commit 3
Verify local Tiny Tapeout hardening

commit 4
Add byte RX/TX interface

commit 5
Add command decoder and ID command

commit 6
Integrate BF16 multiplier and adder

commit 7
Add single systolic PE

commit 8
Add 2x2 systolic array

commit 9
Parameterize and scale to 8x8

commit 10
Add A/B operand buffers

commit 11
Add LOAD_A and LOAD_B commands

commit 12
Add systolic input scheduler

commit 13
Add GEMM controller

commit 14
Add result mux and READ_C

commit 15
Add full-chip GEMM regression

commit 16
Optimize area/timing for Tiny Tapeout
```

---

# First implementation target

The first working session should stop once this complete flow succeeds:

```text
Tiny Tapeout template
        ↓
rename top module
        ↓
trivial registered loopback
        ↓
Cocotb test
        ↓
make -B
        ↓
./tt/tt_tool.py --create-user-config
        ↓
./tt/tt_tool.py --harden
        ↓
./tt/tt_tool.py --print-warnings
```

Once that is green, freeze the Tiny Tapeout wrapper and proceed in this order:

```text
byte RX/TX
    ↓
ID + STATUS commands
    ↓
existing BF16 arithmetic
    ↓
single PE
    ↓
2×2 systolic array
    ↓
8×8 systolic array
    ↓
buffers + scheduler
    ↓
GEMM controller
    ↓
result serializer
```

This sequencing keeps Tiny Tapeout/toolchain problems separate from BF16 arithmetic, systolic timing and protocol bugs.
