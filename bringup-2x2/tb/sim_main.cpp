// ---------------------------------------------------------------------------
// Verilator testbench for gemm_top -- output-stationary systolic array.
//
//   make run              2x2 integer bring-up, directed + random self-checks
//   make wave             same, plus wave.vcd for GTKWave
//   make run N=8 K=8      same RTL, tapeout-sized array
//
// SIM_N / SIM_K are passed by the Makefile and must match the RTL parameters.
// ---------------------------------------------------------------------------
#include <verilated.h>
#include "Vgemm_top.h"
#if VM_TRACE
#include <verilated_vcd_c.h>
#endif

#include <cstdio>
#include <cstdint>
#include <cstring>
#include <random>
#include <vector>

#ifndef SIM_N
#define SIM_N 2
#endif
#ifndef SIM_K
#define SIM_K 2
#endif

static const int N      = SIM_N;
static const int K      = SIM_K;
static const int DATA_W = 8;

static Vgemm_top* dut  = nullptr;
static uint64_t   tick = 0;
#if VM_TRACE
static VerilatedVcdC* trace = nullptr;
#endif

// --- generic access to flat ports (IData / QData / VlWide) -----------------
static void store(uint32_t& p, const std::vector<uint32_t>& w) { p = w[0]; }
static void store(uint64_t& p, const std::vector<uint32_t>& w) {
    p = (uint64_t)w[0] | ((uint64_t)(w.size() > 1 ? w[1] : 0) << 32);
}
template <std::size_t W>
static void store(VlWide<W>& p, const std::vector<uint32_t>& w) {
    for (std::size_t i = 0; i < W; i++) p[i] = (i < w.size()) ? w[i] : 0u;
}

static uint32_t word(const uint32_t& p, int i) { return i == 0 ? p : 0u; }
static uint32_t word(const uint64_t& p, int i) { return (uint32_t)(p >> (32 * i)); }
template <std::size_t W>
static uint32_t word(const VlWide<W>& p, int i) { return p[i]; }

// Pack signed operands little-endian into 32-bit words, DATA_W bits each.
static std::vector<uint32_t> pack(const std::vector<int8_t>& v) {
    std::vector<uint32_t> w((v.size() * DATA_W + 31) / 32 + 1, 0u);
    for (std::size_t i = 0; i < v.size(); i++) {
        std::size_t bit = i * DATA_W;
        w[bit / 32] |= (uint32_t)((uint8_t)v[i]) << (bit % 32);
    }
    return w;
}

// --- clocking ---------------------------------------------------------------
static void half_step() {
    dut->eval();
#if VM_TRACE
    if (trace) trace->dump(tick);
#endif
    tick++;
}

static void clk_cycle() {
    dut->clk = 0; half_step();
    dut->clk = 1; half_step();
}

static void reset() {
    dut->rst_n = 0;
    dut->start = 0;
    std::vector<uint32_t> z(256, 0u);
    store(dut->a_flat, z);
    store(dut->b_flat, z);
    for (int i = 0; i < 3; i++) clk_cycle();
    dut->rst_n = 1;
    clk_cycle();
}

// --- reference model --------------------------------------------------------
static void golden(const std::vector<int8_t>& A, const std::vector<int8_t>& B,
                   std::vector<int32_t>& C) {
    C.assign(N * N, 0);
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            int32_t s = 0;
            for (int k = 0; k < K; k++)
                s += (int32_t)A[i * K + k] * (int32_t)B[k * N + j];
            C[i * N + j] = s;
        }
}

static void print_mat(const char* tag, const std::vector<int32_t>& M,
                      int rows, int cols) {
    for (int i = 0; i < rows; i++) {
        printf("  %s", i == 0 ? tag : "   ");
        for (int j = 0; j < cols; j++) printf(" %7d", M[i * cols + j]);
        printf("\n");
    }
}

// --- one GEMM ---------------------------------------------------------------
static bool run_gemm(const std::vector<int8_t>& A, const std::vector<int8_t>& B,
                     bool verbose) {
    store(dut->a_flat, pack(A));
    store(dut->b_flat, pack(B));
    dut->start = 1;
    clk_cycle();
    dut->start = 0;

    int guard = 0, limit = 16 * (K + 2 * N);
    while (!dut->done && guard++ < limit) clk_cycle();
    if (guard >= limit) { printf("  TIMEOUT: done never asserted\n"); return false; }

    std::vector<int32_t> hw(N * N);
    for (int idx = 0; idx < N * N; idx++)
        hw[idx] = (int32_t)word(dut->c_flat, idx);   // ACC_W == 32 -> one word each

    std::vector<int32_t> ref;
    golden(A, B, ref);
    bool ok = (hw == ref);

    if (verbose) {
        std::vector<int32_t> Ai(A.begin(), A.end()), Bi(B.begin(), B.end());
        print_mat("A =", Ai, N, K);
        print_mat("B =", Bi, K, N);
        print_mat("C =", hw, N, N);
    }
    if (!ok) {
        printf("  MISMATCH\n");
        print_mat("got   ", hw,  N, N);
        print_mat("expect", ref, N, N);
    }

    clk_cycle(); clk_cycle();   // idle between back-to-back GEMMs
    return ok;
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);

    bool want_trace = false, single = false;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--trace"))  want_trace = true;
        if (!strcmp(argv[i], "--single")) single = true;  // directed case only
    }

    dut = new Vgemm_top;

#if VM_TRACE
    if (want_trace) {
        Verilated::traceEverOn(true);
        trace = new VerilatedVcdC;
        dut->trace(trace, 99);
        trace->open("wave.vcd");
    }
#else
    if (want_trace) printf("(built without tracing -- use `make wave`)\n\n");
#endif

    reset();

    printf("=== %dx%d output-stationary systolic array : integer bring-up ===\n",
           N, N);
    printf("    A is %dx%d, B is %dx%d, run length T = %d cycles\n\n",
           N, K, K, N, K + 2 * (N - 1));

    bool ok = true;

    // ---- directed case: small values, easy to check by hand ----------------
    {
        std::vector<int8_t> A(N * K), B(K * N);
        for (int i = 0; i < N * K; i++) A[i] = (int8_t)(i + 1);
        for (int i = 0; i < K * N; i++) B[i] = (int8_t)(i + 5);
        printf("Directed case:\n");
        bool c = run_gemm(A, B, N <= 4);
        ok &= c;
        printf("  -> %s\n\n", c ? "PASS" : "FAIL");
    }

    if (single) {
        printf("\n(--single: stopping after the directed case)\n");
        delete dut;
        return ok ? 0 : 1;
    }

    // ---- signed corner case: sign path and accumulator width ---------------
    {
        std::vector<int8_t> A(N * K, -128), B(K * N, 127);
        for (int i = 0; i < N * K; i += 2) A[i] = 127;
        for (int i = 1; i < K * N; i += 2) B[i] = -128;
        printf("Signed corner case:\n");
        bool c = run_gemm(A, B, N <= 4);
        ok &= c;
        printf("  -> %s\n\n", c ? "PASS" : "FAIL");
    }

    // ---- randomized regression --------------------------------------------
    std::mt19937 rng(0xC0FFEE);
    std::uniform_int_distribution<int> d(-128, 127);
    const int TRIALS = 200;
    int fails = 0;
    for (int n = 0; n < TRIALS; n++) {
        std::vector<int8_t> A(N * K), B(K * N);
        for (auto& x : A) x = (int8_t)d(rng);
        for (auto& x : B) x = (int8_t)d(rng);
        if (!run_gemm(A, B, false)) fails++;
    }
    printf("Random regression: %d/%d passed\n", TRIALS - fails, TRIALS);

    bool all_ok = ok && (fails == 0);
    printf("\n=== %s ===\n", all_ok ? "ALL TESTS PASSED" : "FAILURES PRESENT");

#if VM_TRACE
    if (trace) { trace->close(); delete trace; }
#endif
    delete dut;
    return all_ok ? 0 : 1;
}
