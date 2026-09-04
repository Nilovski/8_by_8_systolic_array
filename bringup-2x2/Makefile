# 2x2 (default) output-stationary systolic array -- Verilator flow
#
#   make run              build + run YOUR rtl_skeleton/ against the testbench
#   make run RTLDIR=rtl   build + run the reference (only after you are stuck)
#   make wave             same, plus wave.vcd for GTKWave
#   make run N=8 K=8      same RTL, tapeout-sized array
#   make lint             Verilator lint only
#   make clean

VERILATOR ?= verilator
TOP        = gemm_top

N ?= 2
K ?= 2

# RTLDIR=rtl_skeleton to build YOUR version; rtl is the reference.
RTLDIR ?= rtl_skeleton

RTL = $(RTLDIR)/mac_unit.sv $(RTLDIR)/pe.sv $(RTLDIR)/systolic_array.sv $(RTLDIR)/gemm_top.sv
TB  = tb/sim_main.cpp

WARN   = -Wall -Wno-UNUSEDSIGNAL -Wno-DECLFILENAME -Wno-UNUSEDPARAM
PARAMS = -GN=$(N) -GK=$(K)
CFLAGS = -CFLAGS "-DSIM_N=$(N) -DSIM_K=$(K)"

VFLAGS = --cc --exe --build -j 0 $(WARN) $(PARAMS) $(CFLAGS) --top-module $(TOP)

.PHONY: all run wave lint clean

all:
	$(VERILATOR) $(VFLAGS) $(RTL) $(TB) -o V$(TOP)

run: all
	./obj_dir/V$(TOP)

wave:
	$(VERILATOR) $(VFLAGS) --trace $(RTL) $(TB) -o V$(TOP)
	./obj_dir/V$(TOP) --trace
	@echo "wave.vcd written -- open with: gtkwave wave.vcd"

# Cycle-by-cycle dump of the directed case: every PE's operands and
# accumulator, plus the skewed edge feed. Use this to see the schedule work.
trace:
	$(VERILATOR) $(VFLAGS) -CFLAGS "-DSIM_N=$(N) -DSIM_K=$(K)" \
	    +define+PE_TRACE $(RTL) $(TB) -o V$(TOP)
	./obj_dir/V$(TOP) --single

lint:
	$(VERILATOR) --lint-only $(WARN) $(PARAMS) --top-module $(TOP) $(RTL)

clean:
	rm -rf obj_dir wave.vcd
