# Test report: 4x4 BF16 systolic array

Commit `99ee9db` (2026-11-26). Reproduce with `test/report/run_report.sh`. Icarus 12.0, cocotb 2.1.0, Python 3.12.3.

## Summary

| Bench | Result |
| --- | --- |
| Full chip, RTL (`test/test.py`) | 14/14 pass |
| BF16 MAC unit (`test/mac`) | 2/2 pass, 22,800 vectors |
| Data prep unit (`test/prep`) | 10/10 pass: N,K = 4,4 · 2,2 · 8,8 · 4,8 · 8,4, each with and without random `step` stalls |
| Reference model cross-check (`test/test_model_xcheck.py`) | 51 passed, 3.7M `mul`/`add` vectors |

Every pass above compares the chip with `test/bf16_model.py`. The cross-check tests that model on its own, against an independent float64 reference that shares none of its code (see [Calculation logic](#calculation-logic)).

Gate-level and implementation results are not produced by this script; they come from the `gds` workflow. On this repo, run [40543011479](https://github.com/hunlu-apex/8_by_8_systolic_array/actions/runs/40543011479) (commit `2b230e5`, same RTL as this report) passed `gds`, `gl_test` and `precheck`; only the Pages `viewer` job failed, which does not affect the chip. The implementation numbers are from run [40569980439](https://github.com/Nilovski/tt_bf16_systolic/actions/runs/40569980439) on the mirror repo `Nilovski/tt_bf16_systolic`, whose `src/`, `info.yaml` and `config.json` are byte-identical: gate-level 14/14 pass, 0 DRC/LVS/antenna errors, setup slack −0.695 ns at `max_ss_100C_1v60` and −0.301 ns at `nom_ss_100C_1v60`, positive at every tt and ff corner.

Timing is closed against `CLOCK_PERIOD` = 20 ns (50 MHz) in `src/config.json`. The design runs at 10 MHz (`clock_hz` in `info.yaml`). The worst slow-corner path is 20.695 ns, an Fmax of about 48 MHz, so the negative slack leaves about 4.8× margin at the operating clock.

Matrices are row-major. Values are BF16, shown as short decimals and as the exact 16-bit hex pattern the chip returned.

## Full-chip tests

| # | Test | Sim time (ns) | Result |
| --- | --- | --- | --- |
| 1 | `test_id` | 120 | Pass |
| 2 | `test_identity` | 15,610 | Pass |
| 3 | `test_random` | 310,870 | Pass |
| 4 | `test_accumulate` | 29,850 | Pass |
| 5 | `test_rerun_without_reload` | 44,050 | Pass |
| 6 | `test_read_element` | 14,790 | Pass |
| 7 | `test_unknown_opcode_sets_error` | 210 | Pass |
| 8 | `test_plan_cases` | 46,690 | Pass |
| 9 | `test_specials` | 15,610 | Pass |
| 10 | `test_cancellation` | 15,610 | Pass |
| 11 | `test_status_bits_and_busy` | 30,030 | Pass |
| 12 | `test_ena_low_ignores_input` | 250 | Pass |
| 13 | `test_read_c_slow_host` | 17,850 | Pass |
| 14 | `test_tiled_matmul` | 295,270 | Pass |

### 1. `test_id`: Pass

Sends `OP_ID` (0x41) and reads one byte back.

| Sent | Expected | Got | Result |
| --- | --- | --- | --- |
| `0x41` | `0xA8` | `0xA8` | Pass |

### 2. `test_identity`: Pass

C = I × B for a hand-picked B. STATUS after the run must show DONE, A_LOADED, B_LOADED and RESULT_VALID.

Final STATUS: `0x1e` (DONE + A_LOADED + B_LOADED + RESULT_VALID).

DUT = reference, 16/16 elements bit-exact.

```
A                     B                             C (DUT)                       C hex
   1    0    0    0      1.5     -2   3.25    0.5      1.5     -2   3.25    0.5   3fc0 c000 4050 3f00
   0    1    0    0        4      5     -6      7        4      5     -6      7   4080 40a0 c0c0 40e0
   0    0    1    0    0.125      8      9 -1e+01    0.125      8      9 -1e+01   3e00 4100 4110 c120
   0    0    0    1       11     12     13     14       11     12     13     14   4130 4140 4150 4160
```

### 3. `test_random`: Pass

Random 4×4 × 4×4 products.

Seed 1. 20 independent CLEAR_GEMM runs, every element uniform in [-8, 8] and rounded to BF16. 20/20 runs bit-exact. Hex for every run is in `test_vectors/fullchip_vectors.csv`.

**Run 1**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
 -5.84   5.56   4.22  -3.92    -4.34   7.12   6.44   -7.5     -32   -43 -13.5  31.4
-0.073  -0.81   2.42   4.62     -7.6  0.664   7.03   -1.9    -9.1  -4.4   -44 -28.8
  -6.5  -7.53   5.38  -1.08    -4.53  -1.25  -7.53  -4.44      62   -58  -131  43.8
   4.2  -7.97 -0.875   3.55   -0.992 -0.067  -4.28   -4.3    42.8  25.5 -37.5 -27.8
```

**Run 2**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
  -4.5 -0.645  -3.36  -7.66     5.28   2.72  -3.14    1.4    37.2  -7.9 -26.8   -24
   5.4  0.902   2.28  -5.03     6.12   5.53 0.0845   1.42    43.2  6.38 -22.5  -8.3
  7.88   5.75  -6.06  -2.67    -7.44  -4.12   4.75  -1.37     136    76 -61.8 2e+01
  3.55   3.38   6.97  -1.25    -5.22   0.78   3.25    2.8   -5.72 -1.48  18.2 -3.25
```

**Run 3**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
    -2 -0.977  0.135   4.47     4.34  0.633   5.75  -4.28    10.9  14.6 15.94  25.2
 0.336  -1.71 -0.165  -7.53    0.221   7.25   1.24 -0.652   -32.5 -50.8   -48   -28
  -7.3   3.25   7.72   1.49    -3.69   0.77    7.3   -7.9   -52.8  32.5  27.8 -26.1
  -1.7  -5.28  0.036   7.72     4.53   5.12    6.2   3.84    26.2  0.25  31.6 4e+01
```

**Run 4**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                         C (DUT)
  4.94  0.299   0.98  -1.18   -7.56  -4.3 -5.16  1.35   -30.1  -5.3 -26.2  6.38
  -7.1    5.9   1.12   -4.8    5.78  4.78  4.75  5.06     121 102.5  47.8    32
0.0757 -0.241   -2.3  -2.47   -3.92  5.47  2.77 -6.66      26   5.2   -18    24
 0.617   1.98    1.8 -0.668   -7.72 -7.78   4.1    -4    4.88  21.8   8.4  1.55
```

**Run 5**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                         C (DUT)
 -6.25      2  -2.48  -6.88   -6.25   6.4 0.162 -4.66      37 -43.5  27.9   -47
 -5.44  0.438   -5.3  -3.64    1.69  5.06 -7.66 -7.72    54.5 -53.5    41 -23.1
  3.39 -0.727  -2.84  -0.42   -5.66   3.5 -5.44  3.28   -7.56  7.88  23.4 -22.8
 -7.62  -1.81 -1.266     -5    2.84 0.715 -4.47  7.62    37.8   -66    42  7.25
```

**Run 6**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                         C (DUT)
 4.75 0.266 -4.44  2.38     3.9 -1.34 -3.97 -7.88    22.9  15.2   -48   -75
-1.68  1.21 -2.86   2.1    6.06  -7.4  5.12   7.4     4.4   8.6 -7.97 -4.62
-7.06 -3.22   7.5     6   1.125 -5.25  5.88   7.6   -18.9 -5.16  43.8    74
 -3.1  5.75 -3.03  7.03    3.27 0.142 -1.95 -2.45    42.5 -21.2 10.25  26.8
```

**Run 7**: DUT = reference, 16/16 elements bit-exact.

```
A                                 B                             C (DUT)
  -4.72    2.78   -1.07    -4.9    -2.58   -4.6    2.8    5.4    64.5  32.2 -23.9   1.5
  -6.34    2.66   -3.27 -0.0032      6.9   -2.5   6.12      3    35.5 -2.86  12.4   -38
   -2.8    5.94     6.4   -7.72   -0.248   7.78  -4.25   3.61      98  88.5 -49.5  61.2
  -4.78   -2.75    7.78    4.53    -6.66  -5.28   6.56   -4.6   -38.8  65.5 -33.5 -26.8
```

**Run 8**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                             C (DUT)
 4.16   1.6  5.47 -2.11     4.62   5.25  -2.55   1.84    -24.4 -0.203     33  -3.47
-2.56 -3.34  5.88 1.664      4.5  -1.95   1.13   -4.4    -54.8 -3e+01   33.5   23.6
 7.28   6.2 -5.84  0.82     -6.7  -3.73   6.25   1.03      106   47.5    -51  -16.1
-6.34 -7.38 -6.84  5.84      6.8 -0.676  -3.56    4.6       23   2.67    -56   40.5
```

**Run 9**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
  5.25   -7.8   2.73  -6.53   -1.945   7.53   6.56   -3.3     -9.5   26.2    125    0.5
 -6.16   6.16  -7.38  -4.16    -3.95 -0.367   -6.4   2.44     35.5  12.56 -124.5   88.5
   7.8 -1.266  -6.16   -5.3    -7.38  -7.84   7.72  -3.27       27    112   27.9   28.5
 -4.12    3.9  -6.34   6.56     1.55   -0.8  -2.98     -7     49.5     12 -120.5     -2
```

**Run 10**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                             C (DUT)
 6.62  7.53  7.53 -6.22     7.72 -0.832   2.44    2.3       99   18.9     32    -39
-4.56  1.88   7.7 0.688     7.06  -1.75   -3.1  -2.77    -46.2   43.8     32    -39
 3.02   2.6 -3.86 0.664    -2.94   5.56   6.28  -3.16       51    -28    -24  12.94
-3.08 -4.06  -6.7  -3.5    -2.66  0.707  1.266   1.54    -23.8 -3e+01  -41.5   19.9
```

**Run 11**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
  -4.1   -7.7   -4.1  -6.84      7.2  -5.22    4.4   7.75    -142   108  24.5   -54
  0.82  -6.88   -6.8   2.17     5.16  -2.89  -6.28 0.2295   -61.2  21.8 -2.62  57.8
 -3.34    4.7 -0.108    5.8     6.72   -3.3    6.3  -5.72    37.8 -39.2   -62  13.4
 -5.53 0.0228   4.72  -6.78     6.56   -7.5  -2.94   6.44   -52.5    64  25.1  -114
```

**Run 12**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                             C (DUT)
 4.88   6.5  5.44  3.94     5.62 -0.746  -1.67  -2.58   -15.4  -106 15.06   -59
 3.03 -5.16 -1.08 -5.47    -3.88  -7.62   2.34 -1.336    68.5  65.5 -43.5 14.25
 3.44  2.69 -3.95 -6.97     1.13     -7  -2.33  -5.78    46.2  31.5 -26.8  21.8
  7.4  4.94  0.79  0.66       -6  -3.86   5.25  -1.63    19.5 -51.2 0.812 -31.4
```

**Run 13**: DUT = reference, 16/16 elements bit-exact.

```
A                                 B                             C (DUT)
 -1.586     1.8   -4.25   -7.88      6.5    6.7   -3.6   2.34    -24.4    -85  -3.88   -5.5
  0.459  0.0144    2.38   -0.99    -7.22  -6.84 0.1875   6.03    -13.1    7.6  14.94   -9.2
   2.98     3.7    -4.2 -0.0786    -5.44   4.25   6.12  -3.02     15.1  -23.6  -35.5   41.8
 -0.338    -4.4   -1.41   0.965     3.08    5.6  -2.05   3.22     40.2   27.2 -10.25 -2e+01
```

**Run 14**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                         C (DUT)
 3.78 1.516   5.7  6.34   -5.38  3.67 -7.34   7.7       45   4.38 -14.06    113
 7.38  1.14  -5.2 -3.98    4.94  2.06 -3.72   6.6      -82   46.8    -78      9
-4.53  1.11  4.12 -7.16    7.34 -5.78   4.4  5.47     41.5    -61   53.5  -53.5
  2.9  3.47 -2.44 0.241    2.56   3.2 -0.88  6.78   -15.75   32.8  -45.2   33.8
```

**Run 15**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                         C (DUT)
 7.53 -1.88  4.84 -1.07   -7.94 -4.97 -0.98 -7.66      -76  -40.8 -4e+01  -47.5
-5.38  -2.8 -5.97  6.53    2.05  1.69  5.38  -4.7     31.5     37   42.2   78.5
 7.34  -6.1  1.61 -1.47   -3.44 0.676 -3.62 1.375    -70.5 -5e+01  -52.5  -32.5
-6.12 -3.27 -4.03     4   -3.98  2.94  4.66  4.94     39.5     34   21.8   76.5
```

**Run 16**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                                 C (DUT)
  7.56  0.727 -0.147    5.7      -5.8 0.00595   1.164   -3.02     -18 15.25   8.9 -14.8
   4.3  1.125  -1.87  -3.45    0.0486    -2.3   0.455      -8     -39 -11.2  11.8 -27.1
 -6.28    4.9  -6.12   3.95     -0.92   -0.81   -3.12   -1.61    60.5  5.25 13.56 -1.06
 0.723   7.44    4.2   7.56      4.53    2.94  -0.123    2.36    26.5  1.75  -9.8 -50.5
```

**Run 17**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                                 C (DUT)
 -1.96  -4.75  -7.94  -3.56      1.92   0.496   -2.25   -7.94    -5.66    -39    -47    -52
  1.57    6.1   5.28  0.176     -1.77   -1.19  -1.516    5.78   -0.707  13.94   21.4   44.2
  7.78 -0.613   5.34  -1.45      1.35    3.73    6.38    3.98     23.4   18.9   14.1  -47.8
  3.92    7.8  -3.11  -5.28   -0.1167    3.94    2.25    2.38     -9.9  -39.8  -52.5  -10.8
```

**Run 18**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
  2.08 -1.484   2.06   2.14      5.3 -0.247 -0.527  -7.28    22.5 -25.6  7.44   6.6
     7   4.53   5.53   4.28    0.164   3.92  -1.24  -2.31      65 -33.2  4.25 -14.8
  5.03   1.69   -2.4  -3.77     2.52   -7.7 0.1147   7.12     9.5  29.8 -16.4 -64.5
  3.33   5.97  0.707  -5.56     3.05  -1.57   3.02   1.68    3.38  25.8 -25.9 -42.2
```

**Run 19**: DUT = reference, 16/16 elements bit-exact.

```
A                         B                         C (DUT)
-4.66  -4.7   6.2 -3.69   -4.28 0.977 -5.25  4.62    5.66    53  2.78 -32.2
 -6.8  5.28 0.371 -2.11    5.88 -2.72 -4.44   7.4      57 -12.8 11.94  1.06
0.185  3.78  -5.3  2.45    3.31   5.5  -7.5  6.38     8.7 -46.5  19.2  5.38
 3.42  5.03 -3.69  1.76    1.96 -2.94 -1.09   4.2    6.12 -35.8 -14.8    37
```

**Run 20**: DUT = reference, 16/16 elements bit-exact.

```
A                             B                             C (DUT)
  4.56  -4.97   2.02  -5.34    -4.16   3.48    3.5  -3.11     26.5   49.5   2.25   3.38
  7.56 -0.902   6.62   3.66     -6.3  -1.65 -0.122   -6.4    -75.5  -46.5     49     42
   1.7  -3.81  0.426  -5.78       -5  -7.12   1.56   6.22       41   52.2 -11.75  -7.38
 -5.78   3.45  -2.22   4.03    -4.53  -7.44   3.27   5.03    -4.88 -4e+01 -10.94   2.25
```

### 4. `test_accumulate`: Pass

GEMM adds into the accumulators instead of clearing them.

Seed 2. CLEAR_GEMM with (A1, B1), then GEMM (accumulate) with (A2, B2). Expected: the model's K = 8 chain over [A1 | A2] × [B1 ; B2].

```
A1                        B1
 7.28  7.16  -7.1 -6.66      7.2  0.707 -0.883   -3.7
 5.38  3.78  2.72 -3.06    -7.44  -7.56 -0.562   -2.9
1.695  1.71   1.3 -5.47    -1.92   6.28  0.412   0.97
-1.11  -1.7  3.56   7.9    -4.22  -7.62   -2.8   -5.8
```

```
A2                        B2
0.164  7.97   2.8  -5.1   -0.617  0.486  -0.16    6.8
  6.3  4.75  3.75   6.5   0.0134    5.3  -2.34   6.12
 4.22  4.62 -2.34   7.7      6.4 -0.625  1.086   6.72
 7.38  -5.4  4.06  3.44     3.58 -0.214  -4.44  -2.81
```

C after accumulate: 16/16 bit-exact.

```
C (DUT)                       C hex
  40.2 -0.664   12.1     67   4221 bf2a 4142 4286
  61.8   40.2    -34     69   4277 4221 c208 428a
  29.9   64.5  -34.8   41.5   41ef 4281 c20b 4226
 -1.69  -54.2    -18   1.31   bfd8 c259 c190 3fa8
```

### 5. `test_rerun_without_reload`: Pass

The operand lanes return to order after a feed, so a GEMM can rerun without reloading.

Seed 4. Load once and run CLEAR_GEMM. Run CLEAR_GEMM again with no reload, which must give the same C. Then run GEMM with no reload, which must give A·B + A·B as a K = 8 chain.

```
A                             B
 -4.22  -6.34 -1.664  -5.53     5.25    4.9    4.8   -4.9
 -6.94  -1.58    6.7    4.8    -3.05   2.03    3.7    5.7
  4.25  -4.44  0.586  -3.58      6.1  -6.62  1.695   2.75
 -5.25   -6.3  -4.56   6.84    0.095  -5.16 -0.422  -6.56
```

| Step | Check | Result |
| --- | --- | --- |
| 1. CLEAR_GEMM | first result | recorded |
| 2. CLEAR_GEMM, no reload | equals step 1 | Pass |
| 3. GEMM, no reload | equals the K = 8 chain | Pass |

```
C step 1                      C step 3                  step 3 hex
 -13.4      6  -44.2   16.5   -26.8  11.9 -88.5    33   c1d6 413e c2b1 4204
  9.44 -106.5 -3e+01   11.9      19  -212 -60.2  23.9   4198 c354 c271 41bf
    39   26.5   6.62    -21      78    53 13.25   -42   429c 4254 4154 c228
 -35.2  -43.5  -59.2    -68   -70.5   -87  -119  -136   c28d c2ae c2ee c308
```

### 6. `test_read_element`: Pass

Single-element reads return the right 16-bit value, low byte first.

Seed 3. One CLEAR_GEMM, then `READ_C_ELEMENT` (0x31) for indices 0, 5, 10, 15.

```
A                             B
  -4.2  0.707  -2.08  1.664     2.16   5.88  0.371   3.86
  2.02  -6.94  -7.78    5.4     2.75  -6.97   4.12   1.46
 -3.84  -4.25   7.94 -0.477    -3.19   -7.5   5.84 -0.436
  5.38 -0.379   2.22   -5.6      3.5   6.06   3.42   6.75
```

| Index (row, col) | Low byte | High byte | Got | Expected | Value | Result |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (0, 0) | `0xac` | `0x40` | `40ac` | `40ac` | 5.38 | Pass |
| 5 (1, 1) | `0x17` | `0x43` | `4317` | `4317` | 151 | Pass |
| 10 (2, 2) | `0xd0` | `0x41` | `41d0` | `41d0` | 26 | Pass |
| 15 (3, 3) | `0x94` | `0xc1` | `c194` | `c194` | -18.5 | Pass |

### 7. `test_unknown_opcode_sets_error`: Pass

An undefined opcode sets ERROR, and a STATUS read clears it.

| Step | Sent | STATUS | Check | Result |
| --- | --- | --- | --- | --- |
| 1 | `0x7F`, then STATUS | `0x20` (ERROR) | ERROR set | Pass |
| 2 | STATUS again | `0x00` (none) | ERROR cleared | Pass |

### 8. `test_plan_cases`: Pass

Identity on both sides and all ones, checked against exact expected values.

**A × I = A (seed 5)**: Pass.

```
A                             B                     C (DUT)                       C hex
  1.97   3.88   4.72    7.1      1    0    0    0     1.97   3.88   4.72    7.1   3ffc 4078 4097 40e3
  3.84   6.75  -7.53  -0.55      0    1    0    0     3.84   6.75  -7.53  -0.55   4076 40d8 c0f1 bf0d
   7.1   2.39    6.4   -6.2      0    0    1    0      7.1   2.39    6.4   -6.2   40e3 4019 40cd c0c6
-0.494  -4.06    0.7   1.18      0    0    0    1   -0.494  -4.06    0.7   1.18   befd c082 3f33 3f97
```

**I × A = A**: Pass.

```
A                     B                             C (DUT)                       C hex
   1    0    0    0     1.97   3.88   4.72    7.1     1.97   3.88   4.72    7.1   3ffc 4078 4097 40e3
   0    1    0    0     3.84   6.75  -7.53  -0.55     3.84   6.75  -7.53  -0.55   4076 40d8 c0f1 bf0d
   0    0    1    0      7.1   2.39    6.4   -6.2      7.1   2.39    6.4   -6.2   40e3 4019 40cd c0c6
   0    0    0    1   -0.494  -4.06    0.7   1.18   -0.494  -4.06    0.7   1.18   befd c082 3f33 3f97
```

**All ones × all ones = all 4.0**: Pass.

```
A                     B                     C (DUT)               C hex
   1    1    1    1      1    1    1    1      4    4    4    4   4080 4080 4080 4080
   1    1    1    1      1    1    1    1      4    4    4    4   4080 4080 4080 4080
   1    1    1    1      1    1    1    1      4    4    4    4   4080 4080 4080 4080
   1    1    1    1      1    1    1    1      4    4    4    4   4080 4080 4080 4080
```

### 9. `test_specials`: Pass

IEEE special values: inf, NaN, inf × 0, inf − inf, signed zeros, subnormal flush-to-zero and overflow.

Inputs: +inf `7f80`, -inf `ff80`, NaN `7fc0`, 3.0e38, the subnormal `0001` (flushed to zero) and -0 `8000`.

```
A                                                                                         B
                 +inf                     0                     0                     0      2    0    0    0
                  NaN                     0                     0                     0      2 -inf    0    0
                3e+38                 3e+38                     0                     0      0    0    0    0
9.183549615799121e-41                    -0                     0                     0      0    0    0    0
```

```
A hex                 B hex
7f80 0000 0000 0000   4000 0000 0000 0000
7fc0 0000 0000 0000   4000 ff80 0000 0000
7f62 7f62 0000 0000   0000 0000 0000 0000
0001 8000 0000 0000   0000 0000 0000 0000
```

16/16 bit-exact.

```
C (DUT)               C hex
+inf  NaN  NaN  NaN   7f80 7fc0 7fc0 7fc0
 NaN  NaN  NaN  NaN   7fc0 7fc0 7fc0 7fc0
+inf -inf    0    0   7f80 ff80 0000 0000
   0  NaN    0    0   0000 7fc0 0000 0000
```

| Element | Exercises | Got | Result |
| --- | --- | --- | --- |
| C[0][0] | inf × 2 = inf | +inf | Pass |
| C[0][1] | inf × 0 = NaN | NaN | Pass |
| C[2][0] | 3e38·2 overflows in the multiply | +inf | Pass |

### 10. `test_cancellation`: Pass

x + (−x) = +0, and near-cancellation (a 2⁻⁷ residue that needs a long normalize shift).

DUT = reference, 16/16 elements bit-exact.

```
A                     B                     C (DUT)                           C hex
   1   -1    1   -1    1.5  1.5  1.5  1.5    0.0078 -0.0078       0       0   3c00 bc00 0000 0000
   1   -1    1   -1    1.5  1.5  1.5  1.5    0.0078 -0.0078       0       0   3c00 bc00 0000 0000
   1   -1    1   -1   1.01    1    1    1    0.0078 -0.0078       0       0   3c00 bc00 0000 0000
   1   -1    1   -1      1 1.01    1    1    0.0078 -0.0078       0       0   3c00 bc00 0000 0000
```

### 11. `test_status_bits_and_busy`: Pass

STATUS bits across a run; a LOAD sent while busy is dropped and flags ERROR.

Seed 6.

| Step | Action | Observed | Check |
| --- | --- | --- | --- |
| 1 | STATUS after reset | `0x00` (none) | = 0 |
| 2 | LOAD_A, STATUS | `0x04` (A_LOADED) | = A_LOADED |
| 3 | LOAD_B, STATUS | `0x0c` (A_LOADED + B_LOADED) | = A_LOADED + B_LOADED |
| 4 | CLEAR_GEMM, wait 2 cycles | uio[4] BUSY high | BUSY pin = 1 |
| 5 | LOAD_A of all 1.0 while busy, STATUS | `0x2d` (BUSY + A_LOADED + B_LOADED + ERROR) | BUSY + ERROR, not DONE |
| 6 | Poll until idle | `0x1e` (DONE + A_LOADED + B_LOADED + RESULT_VALID) | DONE + RESULT_VALID; uio[5] DONE high |
| 7 | READ_C | Pass | = A·B (busy LOAD dropped) |
| 8 | CLEAR_GEMM, READ_C | Pass | = A·B (stored A unchanged) |

```
A                             B                             C (DUT)                       C hex
   4.7   5.16 -0.239  -3.81     -4.9   0.86   4.88  -3.75     28.2   36.8   41.8  -18.2   41e2 4213 4227 c192
    -8   2.61 -0.477   4.16     4.84   2.97    5.5  -2.62       28  -21.5    -18    9.6   41e0 c1ac c190 411a
 -2.03    4.3  -3.64   4.84     -6.5    4.8   4.88 -0.875       23 -3e+01   6.56  -16.8   41b8 c1f0 40d2 c186
  3.67 -1.375  0.613    2.9     -6.5  -4.84   2.16  -3.34    -47.5 -12.06   19.6  -20.4   c23e c141 419d c1a3
```

### 12. `test_ena_low_ignores_input`: Pass

With `ena` low the chip ignores input; `uio_oe` is correct.

| Step | Action | Observed |
| --- | --- | --- |
| 1 | `ena` = 0, send OP_ID | TX_VALID stayed low for 10 cycles |
| 2 | `ena` = 1, send OP_ID | reply `0xA8` |
| 3 | read `uio_oe` | `0b0011_1010` |

### 13. `test_read_c_slow_host`: Pass

READ_C holds each byte until the host raises TX_READY.

Seed 7. Drained with a 9-cycle stall before each of the 32 byte reads.

DUT = reference, 16/16 elements bit-exact.

```
A                         B                         C (DUT)                       C hex
-2.81  -5.6  2.42 -6.84    2.03  7.16 1.234 -1.66    -27.5  -3.38  -58.5   49.5   c1dc c058 c26a 4246
0.574 -2.16 -7.06 0.119    7.62 -7.25  5.75 -3.36     24.4   63.2   10.2  -29.8   41c3 427d 4123 c1ee
 -7.4 -1.06 -6.88 -6.56    -5.7 -6.12 -3.06  5.06     49.2  -11.8   -8.8  -5.56   4245 c13d c10d c0b2
-1.21  5.22 -6.03 -4.44    -5.1 1.305  2.22 -2.05       94 -15.25     37    -37   42bc c174 4214 c214
```

### 14. `test_tiled_matmul`: Pass

Host tiling beyond the array size: 8×8 × 8×8 and a ragged 5×9 × 9×6.

Seed 8, elements uniform in [−4, 4]. `gemm_protocol.matmul` splits the product into 4×4×4 runs, zero-padding the ragged edges. Each output tile gets CLEAR_GEMM for its first K block and GEMM for the rest.

**8×8 @ 8×8** (8 on-chip runs): 64/64 bit-exact.

```
A
  -2.19     3.7   -2.98    1.64   -3.31   -2.02       4   -2.33
   1.13  -0.326  -0.375   -0.04   -2.47    2.64   -3.28   -2.12
  -3.84   -1.87   -0.74    3.22   -0.97    -3.1   -1.93    3.94
   -3.5    0.96   -0.98    1.29   -1.29    1.53 -0.0194   1.195
   3.22   0.652   -2.86   -3.48    3.56  -0.091   -2.45    3.56
  0.633    1.83    3.05   -1.71   -1.15    3.03   -2.92    2.11
  -3.22    1.52    1.62     3.6    2.75  0.0289   -2.42    -2.8
 0.2295   0.078   -3.42    3.22  0.0593    1.61   -2.23   -2.05
```

```
B
   -3.9   -1.26   -1.87  -0.613  -0.984    2.67    3.12    -2.6
  -0.83   -2.67   1.305     3.8   -2.39    2.12    -1.6   -3.89
   2.11  -1.266   -2.64  -0.516   -2.14   -0.72  -0.432  -0.656
  0.707   -1.69   -3.23   -3.31   -3.14   0.168   -1.12    2.47
 0.0393   1.664    3.84    -3.5   -3.86   -2.88   -0.91    0.59
   1.95   -1.19    3.72   -3.97    2.69   -2.31       3   -3.73
   3.72    2.08    3.92    0.64   -2.58    3.77  -0.469   -3.33
  0.844 -0.0223  -0.215   -2.77   -3.03   0.645  -0.379   -2.98
```

```
C (DUT)
  9.25 -0.887   7.38  4e+01  -1.31   32.2  -17.2  -3.56
-13.94    -14  -13.5   0.25   32.2  -10.1   16.8    4.4
  7.38   3.34  -27.4 -11.56  -11.9  -7.97  -21.2   31.5
  15.6  -3.11   6.62  -2.86    4.7  -5.53   -8.2 -0.844
 -27.8   4.56   16.5 -1e+01   -6.2   -5.5   10.4  -17.6
    -2  -18.2  -6.38   -5.1    7.6 -10.25   10.4  -23.5
     6  -8.56  -6.16   -8.5    -11  -24.8  -17.5   28.1
 -12.8     -8  -3.78  -11.1   12.9   -9.9   5.03   16.9
```

```
C hex
4114 bf63 40ec 4220 bfa8 4201 c18a c064
c15f c160 c158 3e80 4201 c122 4186 408d
40ec 4056 c1db c139 c13e c0ff c1aa 41fc
417a c047 40d4 c037 4096 c0b1 c103 bf58
c1de 4092 4184 c120 c0c6 c0b0 4126 c18d
c000 c192 c0cc c0a3 40f3 c124 4126 c1bc
40c0 c109 c0c5 c108 c130 c1c6 c18c 41e1
c14d c100 c072 c132 414e c11e 40a1 4187
```

**5×9 @ 9×6** (12 on-chip runs): 30/30 bit-exact.

```
A
 -0.484   1.805    1.73 -0.2295   -0.85   -1.12    -2.2   -2.42   -0.43
  -3.14   1.805   1.664    0.89   -3.81  -1.086   -0.54   -3.25    3.75
   2.05  0.0206    1.64   -2.39   -2.17   0.206    1.95    1.18   -3.95
  0.906    3.27   1.945    3.42    3.86    -2.2  -1.625   0.379    3.81
  -1.05    3.53     2.8    0.13       1    3.66    2.27   -1.63    2.77
```

```
B
  -2.44   -1.04    3.67    2.78   -1.51   -1.68
  0.902    2.73    1.48    3.48    1.83    2.56
   0.84    -1.1   -0.58 -0.0806   0.231     2.7
  -1.85   -3.45    1.87  -1.836   -0.64   -3.06
   2.64  -1.805  -1.664    2.44   0.034   -1.78
   3.11  -0.707   -1.11    3.72    2.33    1.98
     -2     2.5   0.773    2.64  -1.055    2.25
   2.34  -0.895   1.234    2.23    3.94    3.36
    2.3    -2.9   0.883    1.48    -3.3  -0.299
```

```
C (DUT)
  -3.3   4.56  -2.94  -12.9  -3.84  -2.84
 -2.38    1.5  -1.69  -20.8  -19.4      3
-14.44   23.5      5    7.4   14.9   22.2
 12.25  -26.8  11.94   10.9  -11.5  -13.1
  19.9   1.81  -3.56   31.5 -0.688   22.2
```

```
C hex
c053 4092 c03c c14e c076 c036
c018 3fc0 bfd8 c1a6 c19b 4040
c167 41bc 40a0 40ed 416e 41b2
4144 c1d6 413f 412e c138 c152
419f 3fe8 c064 41fc bf30 41b2
```

## BF16 MAC unit (`bf16_mac_seq`)

22,800 vectors, 0 mismatches, worst-case latency 27 cycles.

| Test | Vectors | Inputs | Result |
| --- | --- | --- | --- |
| `test_specials` | 2,800 | every acc × every a of 20 special patterns, b from every third pattern | Pass |
| `test_random` | 20,000 | seed 1: 10 % specials, 30 % exponents 120–134, 60 % any bit pattern | Pass |

Latency distribution (cycles: vectors): 2: 3,805, 12: 3,571, 13: 7, 15: 68, 16: 187, 17: 220, 18: 225, 19: 191, 20: 195, 21: 188, 22: 167, 23: 146, 24: 140, 25: 160, 26: 13,353, 27: 177.

Representative special-grid vectors (all vectors are in `test_vectors/mac_vectors.csv`):

| acc | a | b | Expected | Got | Cycles | Result |
| --- | --- | --- | --- | --- | --- | --- |
| `0000` (0) | `7f80` (+inf) | `0000` (0) | `7fc0` | `7fc0` (NaN) | 2 | Pass |
| `3f80` (1) | `7f80` (+inf) | `4000` (2) | `7f80` | `7f80` (+inf) | 2 | Pass |
| `ff80` (-inf) | `7f80` (+inf) | `4000` (2) | `7fc0` | `7fc0` (NaN) | 2 | Pass |
| `3f80` (1) | `7fc0` (NaN) | `4000` (2) | `7fc0` | `7fc0` (NaN) | 2 | Pass |
| `3f80` (1) | `3f80` (1) | `7f81` (NaN) | `7fc0` | `7fc0` (NaN) | 2 | Pass |
| `7f7f` (3.39e+38) | `7f7f` (3.39e+38) | `4000` (2) | `7f80` | `7f80` (+inf) | 12 | Pass |
| `ff7f` (-3.39e+38) | `7f7f` (3.39e+38) | `4000` (2) | `7f80` | `7f80` (+inf) | 12 | Pass |
| `0000` (0) | `7f7f` (3.39e+38) | `7f00` (1.7e+38) | `7f80` | `7f80` (+inf) | 12 | Pass |
| `0000` (0) | `0001` (9.183549615799121e-41) | `4000` (2) | `0000` | `0000` (0) | 2 | Pass |
| `0001` (9.183549615799121e-41) | `3f80` (1) | `807f` (-1.1663108012064884e-38) | `0000` | `0000` (0) | 2 | Pass |
| `0000` (0) | `0080` (1.18e-38) | `0080` (1.18e-38) | `0000` | `0000` (0) | 12 | Pass |
| `8000` (-0) | `8000` (-0) | `4000` (2) | `8000` | `8000` (-0) | 2 | Pass |
| `8000` (-0) | `3f80` (1) | `0000` (0) | `0000` | `0000` (0) | 2 | Pass |
| `bf80` (-1) | `3f80` (1) | `4000` (2) | `3f80` | `3f80` (1) | 17 | Pass |
| `3f81` (1.01) | `3f80` (1) | `4000` (2) | `4040` | `4040` (3) | 16 | Pass |
| `3fff` (1.99) | `3f81` (1.01) | `4000` (2) | `4080` | `4080` (4) | 16 | Pass |

## Calculation logic

Every expected value in this report comes from `test/bf16_model.py`, an integer-only model of the chip's arithmetic. A test passes when the chip's 16-bit result is identical to the model's, bit for bit.

### Checking the model itself

Since every test is judged against the model, `test/test_model_xcheck.py` tests the model separately. It decodes each BF16 input to float64 (subnormals read as zero), forms the exact result in float64 and rounds it back to BF16 with round-to-nearest-even, overflow to ±inf and flush to signed zero below the normal range. float64 is exact for a BF16 × BF16 product, which has a 16-bit significand. For a BF16 + BF16 sum it is exact when the exponents differ by 45 or less; beyond that the smaller operand is under half an ulp of the larger, so both roundings return the larger operand. The vectors are 1M random bit patterns per operation, 1M sums with exponents within 12 of each other, every mantissa pair at the unity, underflow, overflow and alignment edges, and a 20 × 20 grid of special values. `mul` and `add` match the reference on all 3.7M vectors. `test_catches_round_half_up` swaps the model's rounding for round-half-up and checks that the reference then disagrees, which shows the check can catch a rounding error.

### BF16 encoding

A BF16 value is 16 bits: sign (bit 15), exponent (bits 14–7, bias 127) and mantissa (bits 6–0) with a hidden leading 1. The value is (−1)^s × 1.m × 2^(e−127).

| Exponent field | Mantissa | Meaning in this design |
| --- | --- | --- |
| 0 | any | zero; subnormals are read as zero (DAZ) |
| 1–254 | any | normal number |
| 255 | 0 | ±inf |
| 255 | ≠ 0 | NaN; every NaN result is the single quiet NaN `7fc0` |

Host-side conversion (`from_float`) rounds a float32 to BF16 with round-to-nearest-even, flushing subnormals to zero. Each decimal in this report is the shortest one that converts back to the same bit pattern; the hex is the exact value.

### Multiply, `mul(a, b)`

1. **Specials first.** Any NaN input gives `7fc0`. inf × 0 gives `7fc0`. inf × nonzero gives ±inf. Any zero or subnormal input gives a zero with sign sa ⊕ sb.
2. **Significands.** (0x80 | ma) × (0x80 | mb) is a 16-bit integer, because each operand is 1.m scaled by 2⁷.
3. **Exponent.** e = ea + eb − 127. If product bit 15 is set, the top 8 bits are kept and e increases by 1; otherwise bits 14–7 are kept.
4. **Round to nearest, ties to even.** The bit just below the kept 8 is the guard bit g, and the OR of every lower bit is the sticky bit. The result rounds up when g = 1 and (sticky = 1 or the kept LSB = 1). A carry out of the mantissa renormalizes it.
5. **Range.** e ≥ 255 gives ±inf (overflow). e ≤ 0 gives ±0 (flush to zero).

### Add, `add(a, b)`

1. **Specials.** NaN gives `7fc0`. inf + inf of the same sign gives inf; inf − inf gives `7fc0`. inf + finite gives inf. Zeros pass the other operand through, and 0 + 0 keeps the sign only when both are −0.
2. **Order and align.** Swap so that |a| ≥ |b|. Both significands get three extra low bits (guard, round, sticky). The smaller one shifts right by d = ea − eb, and every bit shifted out is ORed into sticky. If d ≥ 11, the smaller operand becomes sticky only.
3. **Add or subtract** by sign. A carry renormalizes right by one. For a subtraction, an exact zero gives +0; otherwise the result shifts left until the hidden bit is back, lowering e by one per step. This is the long normalize that `test_cancellation` exercises.
4. **Round** with RNE on the guard bit and the round|sticky bits, then apply the same range handling as multiply.

### Multiply-accumulate and matrix product

- `mac(acc, a, b) = add(acc, mul(a, b))`. It is **not fused**: the product is rounded to BF16 before the add, exactly as `bf16_mac_seq` does it.
- `matmul_ref(A, B, n, k, m)` computes each C[i][j] as a chain starting from acc = +0, applying acc = mac(acc, A[i][t], B[t][j]) for t = 0, 1, …, k−1, in the same order the array accumulates. Floating-point addition is not associative, so the order matters for bit-exactness.
- The inner dimension is zero-padded up to a multiple of 4, exactly as the host tiles it. Adding +0 × x leaves a nonzero accumulator unchanged.
- CLEAR_GEMM starts each PE's accumulator from +0. GEMM continues from the current C. So CLEAR_GEMM(A1, B1) followed by GEMM(A2, B2) equals a single K = 8 chain over [A1 | A2] × [B1 ; B2]. `test_accumulate`, `test_rerun_without_reload` and the tiled test check exactly this.
- **Tiling.** For an n×k by k×m product, the host computes each 4×4 output tile as one CLEAR_GEMM on the first 4-wide K block, then one GEMM per remaining block, then a READ_C. That is ⌈n/4⌉·⌈m/4⌉·⌈k/4⌉ runs: 8 runs for 8×8×8 and 12 runs for 5×9×6.

### Worked example: `test_random`, run 1, C[0][0]

| k | a[0][k] | b[k][0] | product = mul(a, b) | acc = add(acc, product) |
| --- | --- | --- | --- | --- |
| start | | | | `0000` (0) |
| 0 | `c0bb` (-5.84) | `c08b` (-4.34) | `41cb` (25.4) | `41cb` (25.4) |
| 1 | `40b2` (5.56) | `c0f3` (-7.6) | `c229` (-42.2) | `c187` (-16.9) |
| 2 | `4087` (4.22) | `c091` (-4.53) | `c199` (-19.1) | `c210` (-36) |
| 3 | `c07b` (-3.92) | `bf7e` (-0.992) | `4079` (3.89) | `c200` (-32) |

The chip returned `c200` (-32) for C[0][0]; the model gives `c200`, an exact match. The exact real-number dot product is -32.0814. The difference comes from the eight BF16 roundings (one after each multiply, one after each add), which the hardware performs identically. This is why the tests compare bit patterns, not values within a tolerance.

### MAC unit check and latency

`test_mac` drives `bf16_mac_seq` directly with (acc, a, b) and compares `result` with `mac(acc, a, b)`. Latency is the number of clock edges from the `go` pulse to `done`. One row engine serves its 4 PEs in turn every 128-cycle beat, and at most 4 × (27 + 2) + 1 = 117 cycles of each beat are used. A simulation-only assertion in `gemm_controller` fires if any row is still busy at the next beat.

### How the counts in this report are made

- **Pass/fail** per test comes from cocotb's `results.xml`.
- **Bit-exact** counts compare each READ_C value with the `matmul_ref` value the test itself asserted against. Both are captured by `test/report/test_report.py`, which wraps the test helpers without changing what is sent or checked.
- **Data prep** results come from `test/prep/Makefile`, which runs the self-checking bench at each N,K with `STALL` = 0 and 1 and fails if any configuration fails.
- **Model cross-check** count comes from pytest on `test/test_model_xcheck.py`.
- **MAC vectors** and latencies are captured by `test/report/test_mac_report.py`, which uses the same `go`/`done` loop as `test_mac.run`.
- **On-chip run counts:** 1 + 20 + 2 + 3 + 1 + 3 + 1 + 1 + 2 + 1 + (8 + 12) = 55 GEMM runs.
