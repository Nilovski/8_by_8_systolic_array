# SPDX-License-Identifier: Apache-2.0
#
# Pin-level protocol regression for tt_um_apex_bf16_systolic.
#
# Every case drives only the TT pins (ui_in, uio_in, uo_out, uio_out), so it
# runs unchanged on the RTL and on the routed gate-level netlist (GATES=yes).
# Every case ends with the next legal command and checks that it works, so a
# protocol violation can never leave the chip out of sync.
#
# Agreed behaviour (docs/info.md, "Protocol edge cases"):
#   * A reply lasts until the host has accepted its final byte. Any byte
#     received before that is discarded, sets ERROR, and the byte waiting on
#     uo_out is kept.
#   * READ_C / READ_C_ELEMENT decide at opcode receipt. If BUSY is high when
#     the opcode arrives: ERROR is set and the reply keeps its length but
#     every byte is 0xFF (BF16 NaN). READ_C_ELEMENT still consumes its index.

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

import bf16_model as M
import gemm_protocol as gp
from gemm_protocol import _host_uio, _set_uio_bit, recv_byte, send_byte

N = K = 4
CHIP_ID = 0xA8
ST_BUSY, ST_DONE, ST_A, ST_B, ST_VALID, ST_ERR = (1 << i for i in range(6))
STALL = 40  # cycles the host sits on a pending reply byte


# ---------------------------------------------------------------------------
# pin helpers
# ---------------------------------------------------------------------------
async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    _host_uio.clear()
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)   # 2-flop reset synchroniser


def pin(dut, bit):
    return (int(dut.uio_out.value) >> bit) & 1


async def wait_tx_valid(dut, timeout=200):
    for _ in range(timeout):
        await RisingEdge(dut.clk)
        if pin(dut, gp.TX_VALID):
            return
    raise AssertionError("TX_VALID never rose")


async def assert_held(dut, value, cycles, busy_ok=False):
    """Byte stays on uo_out with TX_VALID high; optionally BUSY stays low."""
    for _ in range(cycles):
        await RisingEdge(dut.clk)
        assert pin(dut, gp.TX_VALID), "pending reply byte was dropped"
        assert int(dut.uo_out.value) == value, \
            f"pending byte changed to {int(dut.uo_out.value):#x}, want {value:#x}"
        if not busy_ok:
            assert not pin(dut, gp.BUSY), "a discarded command started a run"


async def assert_silent(dut, cycles=40):
    """No further reply byte and no run start."""
    for _ in range(cycles):
        await RisingEdge(dut.clk)
        assert not pin(dut, gp.TX_VALID), "discarded command produced a reply"
        assert not pin(dut, gp.BUSY), "discarded command started a run"


async def wait_busy_pin(dut, level, timeout=5000):
    for _ in range(timeout):
        await RisingEdge(dut.clk)
        if pin(dut, gp.BUSY) == level:
            return
    raise AssertionError(f"BUSY never went {level}")


async def load(dut, opcode, values):
    await send_byte(dut, opcode)
    for v in values:
        await send_byte(dut, v & 0xFF)
        await send_byte(dut, (v >> 8) & 0xFF)


async def run(dut, a, b, accumulate=False):
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_GEMM if accumulate else gp.OP_CLEAR_GEMM)
    return await gp.wait_idle(dut)


def rand_mat():
    return [M.from_float(random.uniform(-8.0, 8.0)) for _ in range(N * K)]


async def expect_status(dut, must=0, must_not=0):
    s = await gp.status(dut)
    assert s & must == must, f"STATUS {s:#04x} missing {must:#04x}"
    assert not s & must_not, f"STATUS {s:#04x} has {must_not:#04x}"
    return s


# ---------------------------------------------------------------------------
# 1. commands received during a stalled reply
# ---------------------------------------------------------------------------
# Single-byte opcodes; a LOAD opcode alone is enough (its data never follows).
STRAY = [gp.OP_NOP, gp.OP_LOAD_A, gp.OP_LOAD_B, gp.OP_GEMM, gp.OP_CLEAR_GEMM,
         gp.OP_READ_C, gp.OP_READ_C_ELEMENT, gp.OP_STATUS, gp.OP_ID, 0x7F]


@cocotb.test()
async def test_cmd_during_stalled_id_reply(dut):
    """Reviewer case: TX_READY=0 on the ID reply, then CLEAR_GEMM.
    Then every other opcode the same way."""
    await reset(dut)
    random.seed(11)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    for op in [gp.OP_CLEAR_GEMM] + STRAY:
        await send_byte(dut, gp.OP_ID)
        await wait_tx_valid(dut)
        await send_byte(dut, op)                 # host ignores TX_VALID
        await assert_held(dut, CHIP_ID, STALL)
        assert await recv_byte(dut) == CHIP_ID, f"op {op:#x}"
        await assert_silent(dut)
        await expect_status(dut, must=ST_ERR | ST_A | ST_B,
                            must_not=ST_BUSY | ST_DONE | ST_VALID)
        await expect_status(dut, must_not=ST_ERR)  # cleared by the read
    # next legal command: the run that was refused above
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    s = await gp.wait_idle(dut)
    assert s & ST_DONE and s & ST_VALID and not s & ST_ERR, f"{s:#x}"
    assert await gp.read_c(dut) == M.matmul_ref(a, b, N, K, N)


@cocotb.test()
async def test_cmd_at_every_reply_offset(dut):
    """A stray opcode at each cycle offset from the reply request through the
    hand-over cycle and the pending period is discarded with ERROR."""
    await reset(dut)
    await load(dut, gp.OP_LOAD_A, [M.from_float(1.0)] * 16)
    await load(dut, gp.OP_LOAD_B, [M.from_float(1.0)] * 16)
    for gap in range(0, 8):
        await send_byte(dut, gp.OP_STATUS)       # reply: 0x0C (A|B loaded)
        if gap:
            await ClockCycles(dut.clk, gap)
        await send_byte(dut, gp.OP_CLEAR_GEMM)
        await ClockCycles(dut.clk, STALL)
        assert not pin(dut, gp.BUSY), f"gap {gap}: run started"
        assert await recv_byte(dut) == ST_A | ST_B, f"gap {gap}"
        await assert_silent(dut, 10)
        await expect_status(dut, must=ST_ERR)
    # next legal command
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await gp.wait_idle(dut)
    assert await gp.read_c(dut) == [M.from_float(4.0)] * 16


@cocotb.test()
async def test_cmd_during_stalled_last_read_byte(dut):
    """GEMM while the final READ_C / READ_C_ELEMENT byte waits is discarded:
    C does not change and no run starts."""
    await reset(dut)
    random.seed(12)
    a, b = rand_mat(), rand_mat()
    await run(dut, a, b)
    c1 = M.matmul_ref(a, b, N, K, N)

    # READ_C: accept all but the last byte
    await send_byte(dut, gp.OP_READ_C)
    raw = [await recv_byte(dut) for _ in range(2 * N * N - 1)]
    await wait_tx_valid(dut)
    last = int(dut.uo_out.value)
    await send_byte(dut, gp.OP_GEMM)
    await assert_held(dut, last, STALL)
    raw.append(await recv_byte(dut))
    assert [raw[2 * i] | raw[2 * i + 1] << 8 for i in range(N * N)] == c1
    await assert_silent(dut)
    await expect_status(dut, must=ST_ERR | ST_VALID, must_not=ST_BUSY)

    # READ_C_ELEMENT: stall on the high byte
    await send_byte(dut, gp.OP_READ_C_ELEMENT)
    await send_byte(dut, 6)
    lo = await recv_byte(dut)
    await wait_tx_valid(dut)
    hi = int(dut.uo_out.value)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await assert_held(dut, hi, STALL)
    assert await recv_byte(dut) == hi
    assert lo | hi << 8 == c1[6]
    await expect_status(dut, must=ST_ERR, must_not=ST_BUSY)

    assert await gp.read_c(dut) == c1, "C changed"
    # next legal command: accumulate really runs once
    await send_byte(dut, gp.OP_GEMM)
    await gp.wait_idle(dut)
    a2 = [a[i * K + t % K] for i in range(N) for t in range(2 * K)]
    assert await gp.read_c(dut) == M.matmul_ref(a2, b + b, N, 2 * K, N)


@cocotb.test()
async def test_cmd_mid_reply_slow_host(dut):
    """A run attempt in the middle of a slow READ_C is discarded, so the
    32 bytes are one consistent C."""
    await reset(dut)
    random.seed(13)
    a, b = rand_mat(), rand_mat()
    await run(dut, a, b)
    await load(dut, gp.OP_LOAD_A, rand_mat())    # C still holds A x B
    await send_byte(dut, gp.OP_READ_C)
    raw = []
    for i in range(2 * N * N):
        if i == 7:
            await send_byte(dut, gp.OP_CLEAR_GEMM)
        await ClockCycles(dut.clk, 9)
        raw.append(await recv_byte(dut))
    assert [raw[2 * i] | raw[2 * i + 1] << 8 for i in range(N * N)] == \
        M.matmul_ref(a, b, N, K, N)
    await expect_status(dut, must=ST_ERR, must_not=ST_BUSY)
    assert await gp.read_id(dut) == CHIP_ID      # next legal command


# ---------------------------------------------------------------------------
# 2. result reads while BUSY=1
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_read_c_while_busy_across_completion(dut):
    """Reviewer case: READ_C sent while busy, host stalls so the reply spans
    run completion. Reply is 32 x 0xFF (never a mix), ERROR is set."""
    await reset(dut)
    random.seed(14)
    a0, b0 = rand_mat(), rand_mat()
    await run(dut, a0, b0)                       # old C
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await wait_busy_pin(dut, 1)
    await send_byte(dut, gp.OP_READ_C)
    raw, saw_idle = [], False
    for _ in range(2 * N * N):
        await ClockCycles(dut.clk, 80)           # 32 x 80 > one run
        saw_idle |= not pin(dut, gp.BUSY)
        raw.append(await recv_byte(dut))
    assert saw_idle, "test did not span run completion"
    assert raw == [0xFF] * (2 * N * N), f"got {[hex(x) for x in raw]}"
    await expect_status(dut, must=ST_ERR | ST_DONE | ST_VALID, must_not=ST_BUSY)
    # next legal command
    assert await gp.read_c(dut) == M.matmul_ref(a, b, N, K, N)
    await expect_status(dut, must_not=ST_ERR)


@cocotb.test()
async def test_read_c_while_busy_fast_host(dut):
    """READ_C while busy with a fast host: still 0xFF and ERROR."""
    await reset(dut)
    random.seed(15)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await send_byte(dut, gp.OP_READ_C)
    raw = [await recv_byte(dut) for _ in range(2 * N * N)]
    assert raw == [0xFF] * (2 * N * N)
    await expect_status(dut, must=ST_ERR | ST_BUSY)
    await gp.wait_idle(dut)
    assert await gp.read_c(dut) == M.matmul_ref(a, b, N, K, N)


@cocotb.test()
async def test_read_element_index_after_completion(dut):
    """Reviewer case: READ_C_ELEMENT opcode while busy, index byte after the
    run completes. ERROR is set at the opcode; reply is 0xFFFF."""
    await reset(dut)
    random.seed(16)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await wait_busy_pin(dut, 1)
    await send_byte(dut, gp.OP_READ_C_ELEMENT)
    await wait_busy_pin(dut, 0)                  # run finishes
    await ClockCycles(dut.clk, 5)
    await send_byte(dut, 9)                      # index arrives late
    lo = await recv_byte(dut)
    hi = await recv_byte(dut)
    assert (lo, hi) == (0xFF, 0xFF), f"got {hi:02x}{lo:02x}"
    await assert_silent(dut, 10)
    await expect_status(dut, must=ST_ERR | ST_DONE, must_not=ST_BUSY)
    # next legal command: same element, now valid
    assert await gp.read_c_element(dut, 9) == M.matmul_ref(a, b, N, K, N)[9]
    await expect_status(dut, must_not=ST_ERR)


@cocotb.test()
async def test_read_element_index_while_busy(dut):
    """READ_C_ELEMENT entirely inside a run: 0xFFFF and ERROR."""
    await reset(dut)
    random.seed(17)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    assert await gp.read_c_element(dut, 3) == 0xFFFF
    await expect_status(dut, must=ST_ERR | ST_BUSY)
    await gp.wait_idle(dut)
    assert await gp.read_c_element(dut, 3) == M.matmul_ref(a, b, N, K, N)[3]


@cocotb.test()
async def test_read_after_completion_no_error(dut):
    """Reads issued after BUSY drops are normal and leave ERROR clear."""
    await reset(dut)
    random.seed(18)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    await wait_busy_pin(dut, 0)
    exp = M.matmul_ref(a, b, N, K, N)
    assert await gp.read_c_element(dut, 15) == exp[15]
    assert await gp.read_c(dut) == exp
    await expect_status(dut, must=ST_DONE | ST_VALID, must_not=ST_ERR | ST_BUSY)


@cocotb.test()
async def test_read_element_out_of_range(dut):
    """Index >= 16: ERROR, index wraps; stream stays in sync."""
    await reset(dut)
    random.seed(19)
    a, b = rand_mat(), rand_mat()
    await run(dut, a, b)
    exp = M.matmul_ref(a, b, N, K, N)
    assert await gp.read_c_element(dut, 0x15) == exp[5]
    await expect_status(dut, must=ST_ERR)
    assert await gp.read_c_element(dut, 5) == exp[5]   # next legal command
    await expect_status(dut, must_not=ST_ERR)


# ---------------------------------------------------------------------------
# 3. other commands while busy (existing behaviour, now with follow-ups)
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_run_and_load_while_busy(dut):
    """GEMM/CLEAR_GEMM/LOAD while busy: ignored or swallowed, ERROR set,
    and the following legal commands work."""
    await reset(dut)
    random.seed(20)
    a, b = rand_mat(), rand_mat()
    await load(dut, gp.OP_LOAD_A, a)
    await load(dut, gp.OP_LOAD_B, b)
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    for op in (gp.OP_GEMM, gp.OP_CLEAR_GEMM):
        await send_byte(dut, op)
        await expect_status(dut, must=ST_ERR | ST_BUSY)
    await load(dut, gp.OP_LOAD_B, [0] * 16)      # swallowed
    await expect_status(dut, must=ST_ERR | ST_BUSY | ST_B)
    assert await gp.read_id(dut) == CHIP_ID      # stream in sync
    await gp.wait_idle(dut)
    exp = M.matmul_ref(a, b, N, K, N)
    assert await gp.read_c(dut) == exp
    await send_byte(dut, gp.OP_CLEAR_GEMM)       # B intact
    await gp.wait_idle(dut)
    assert await gp.read_c(dut) == exp


# ---------------------------------------------------------------------------
# 4. reset clears every register
# ---------------------------------------------------------------------------
def pins_known(dut):
    return dut.uo_out.value.is_resolvable and dut.uio_out.value.is_resolvable


async def assert_reset_pins(dut, cycles):
    """While held in reset (after the 2-cycle synchroniser) and right after
    release: outputs known and idle."""
    for _ in range(cycles):
        await RisingEdge(dut.clk)
        assert pins_known(dut), f"X/Z on pins: {dut.uo_out.value} {dut.uio_out.value}"
        assert int(dut.uo_out.value) == 0, f"uo_out {int(dut.uo_out.value):#x}"
        for b in (gp.TX_VALID, gp.BUSY, gp.DONE):
            assert not pin(dut, b), f"uio[{b}] high in reset"


async def pulse_reset(dut, hold=6):
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    _host_uio.clear()
    await ClockCycles(dut.clk, 3)            # synchroniser latency + 1
    await assert_reset_pins(dut, hold)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)


async def expect_cleared(dut):
    """Everything a host can see is back to the power-on state."""
    for _ in range(20):
        await RisingEdge(dut.clk)
        assert pins_known(dut)
        assert not pin(dut, gp.TX_VALID) and not pin(dut, gp.BUSY) \
            and not pin(dut, gp.DONE)
    assert await gp.status(dut) == 0x00
    assert await gp.read_c(dut) == [0] * 16, "C not cleared"
    for i in (0, 7, 15):
        assert await gp.read_c_element(dut, i) == 0
    # operands cleared: a run without LOAD multiplies zeros
    await send_byte(dut, gp.OP_CLEAR_GEMM)
    s = await gp.wait_idle(dut)
    assert s == ST_DONE | ST_VALID, f"STATUS {s:#x}"
    assert await gp.read_c(dut) == [0] * 16, "A/B lanes not cleared"


@cocotb.test()
async def test_reset_power_on_state(dut):
    """After the first reset every pin and every host-visible register is
    known and zero (no X on the gate-level netlist)."""
    await reset(dut)
    await expect_cleared(dut)
    assert await gp.read_id(dut) == CHIP_ID


@cocotb.test()
async def test_reset_mid_run_with_pending_reply(dut):
    """Reset in the middle of a run, with a reply byte waiting on uo_out:
    TX_VALID/BUSY drop, all state clears, and a fresh run is exact."""
    await reset(dut)
    random.seed(21)
    a, b = rand_mat(), rand_mat()
    await run(dut, a, b)                         # C, A, B all non-zero
    await send_byte(dut, gp.OP_GEMM)
    await wait_busy_pin(dut, 1)
    await ClockCycles(dut.clk, 300)              # MAC engines mid-operation
    await send_byte(dut, gp.OP_STATUS)
    await wait_tx_valid(dut)                     # reply left pending
    assert pin(dut, gp.BUSY)
    await pulse_reset(dut)
    await expect_cleared(dut)
    # next legal command sequence: a full run gives the exact result
    a2, b2 = rand_mat(), rand_mat()
    await run(dut, a2, b2)
    assert await gp.read_c(dut) == M.matmul_ref(a2, b2, N, K, N)


@cocotb.test()
async def test_reset_mid_load(dut):
    """Reset half way through LOAD_A: the decoder forgets the partial load
    and the next full LOAD/run is exact."""
    await reset(dut)
    random.seed(22)
    await send_byte(dut, gp.OP_LOAD_A)
    for v in rand_mat()[:5]:
        await send_byte(dut, v & 0xFF)
        await send_byte(dut, v >> 8)
    await pulse_reset(dut)
    await expect_cleared(dut)
    a, b = rand_mat(), rand_mat()
    await run(dut, a, b)
    assert await gp.read_c(dut) == M.matmul_ref(a, b, N, K, N)
    await expect_status(dut, must=ST_A | ST_B | ST_DONE | ST_VALID,
                        must_not=ST_ERR)
