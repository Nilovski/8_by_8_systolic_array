// ---------------------------------------------------------------------------
// mac_bf16_stub -- skeleton for the BF16 MAC.
//
// HOW TO USE THIS FILE
//   1. Fill in the guts (or paste Hasan's unit into the marked region).
//   2. Rename the module to `mac_unit` and swap this file for rtl/mac_unit.sv
//      in the Makefile's RTL list. Nothing else in the array changes.
//   3. Build with DATA_W=16, ACC_W=32 and, if the unit is pipelined, set
//      MAC_LATENCY on gemm_top to its result latency in cycles.
//
// PORT CONTRACT (must match rtl/mac_unit.sv exactly)
//   clr && en  : acc <= 0 + a*b        start a new dot product
//   en         : acc <= acc + a*b      accumulate
//   clr only   : acc <= 0
//   neither    : hold
//
// Operands arrive as opaque DATA_W-bit vectors. The array never interprets
// them -- number format lives entirely inside this module. That is the whole
// point of the seam.
//
// FORMAT
//   a, b : BF16   [15] sign, [14:8] biased exponent (bias 127) top bits,
//                 i.e. {sign, exp[7:0], mant[6:0]}
//   acc  : FP32   {sign, exp[7:0], mant[22:0]}
//   BF16 -> FP32 widening is free: {bf16, 16'b0}.
//
// PIPELINING
//   If the unit takes L cycles to produce a result, the accumulator feedback
//   path must still close at 1 result/cycle per PE, or the array has to be
//   throttled. Two usual options:
//     (a) single-cycle accumulate, pipelined multiply only  -> MAC_LATENCY = L
//     (b) full pipeline with an adder tree drain at the end -> restructure
//   Option (a) drops in with no changes outside this file.
// ---------------------------------------------------------------------------
module mac_bf16_stub #(
    parameter int DATA_W = 16,   // BF16
    parameter int ACC_W  = 32    // FP32
) (
    input  logic                clk,
    input  logic                rst_n,
    input  logic                clr,
    input  logic                en,
    input  logic [DATA_W-1:0]   a,
    input  logic [DATA_W-1:0]   b,
    output logic [ACC_W-1:0]    acc
);

    // Widen both operands to FP32 -- exact, no rounding.
    logic [31:0] a_f32, b_f32;
    assign a_f32 = {a, 16'b0};
    assign b_f32 = {b, 16'b0};

    logic [ACC_W-1:0] acc_q;
    logic [ACC_W-1:0] sum;

    // =======================================================================
    // TODO: fp32 multiply-add.  sum = (clr ? 32'h0000_0000 : acc_q) + a_f32*b_f32
    //
    // Instantiate Hasan's unit here, e.g.
    //   fp32_fma u_fma (
    //       .clk (clk), .rst_n (rst_n),
    //       .a   (a_f32), .b (b_f32),
    //       .c   (clr ? 32'h0 : acc_q),
    //       .y   (sum)
    //   );
    //
    // Checklist before trusting the result:
    //   - zero identity: 0.0 + x == x (the array injects zero operands on the
    //     skew ramp-up and drain cycles, so this must hold)
    //   - signed zero, denormals, inf, NaN propagation
    //   - rounding mode agreement with the C++ golden model in tb/
    // =======================================================================
    assign sum = '0;   // placeholder -- replace

    always_ff @(posedge clk) begin
        if (!rst_n)             acc_q <= '0;
        else if (en || clr)     acc_q <= sum;
    end

    assign acc = acc_q;

endmodule
