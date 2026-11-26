# Self-checking data_prep_unit bench over several shapes, with and without
# random step stalls. Fails (non-zero exit) if any configuration fails.
SRC    := ../../src/prep/data_prep_unit.sv
TB     := tb_data_prep_unit.sv
CONFIGS := 4,4 2,2 8,8 4,8 8,4

.PHONY: all clean
all:
	@fail=0; for nk in $(CONFIGS); do n=$${nk%,*}; k=$${nk#*,}; \
	  for st in 0 1; do \
	    iverilog -g2012 -o tb_$$n$$k$$st.vvp -P tb.N=$$n -P tb.K=$$k -P tb.STALL=$$st $(TB) $(SRC) || exit 1; \
	    out=$$(vvp -n tb_$$n$$k$$st.vvp | grep -E '^(PASS|FAIL)'); echo "$$out"; \
	    case "$$out" in PASS*) ;; *) fail=1 ;; esac; \
	  done; done; exit $$fail

clean:
	rm -f *.vvp
