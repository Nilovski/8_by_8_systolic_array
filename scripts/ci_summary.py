#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Print CI results as GitHub Actions notices, so they can be read from the
run page (and its API) without downloading artifacts.

  ci_summary.py tests  <results.xml> <label>   cocotb/JUnit results
  ci_summary.py build  <run dir>                LibreLane final metrics
  ci_summary.py hashes <file> ...               SHA-256 of the given files
  ci_summary.py sta    <run dir>                post-route STA: per-corner
                                                slack and slew/cap/fanout
                                                violators (checks.rpt)
"""
import glob
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

MAX = 3500  # keep each annotation well under GitHub's size limit


def notice(title, lines):
    chunk, part = [], 1
    for line in lines + [None]:
        if line is None or sum(len(x) + 1 for x in chunk) + len(line) > MAX:
            if chunk:
                body = "%0A".join(x.replace("%", "%25") for x in chunk)
                print(f"::notice title={title} ({part})::{body}")
                part += 1
            chunk = []
        if line is not None:
            chunk.append(line)


def tests(path, label):
    root = ET.parse(path).getroot()
    lines, npass, nfail, nskip = [], 0, 0, 0
    for tc in root.iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            st, nfail = "FAIL", nfail + 1
        elif tc.find("skipped") is not None:
            st, nskip = "SKIP", nskip + 1
        else:
            st, npass = "PASS", npass + 1
        t = tc.get("time", "")
        sim = tc.get("sim_time_ns", "")
        lines.append(f"{st} {tc.get('name')} time_s={t} sim_ns={sim}")
    head = f"{label}: {npass} pass, {nfail} fail, {nskip} skip"
    notice(label, [head] + lines)


KEYS = re.compile(
    r"^(design__(instance__(area|count|utilization)|die__bbox|core__bbox|"
    r"max_(slew|cap|fanout)_violation__count|lvs_error__count|"
    r"xor_difference__count|power_grid_violation__count)|"
    r"timing__(setup|hold)__(ws|tns|wns)|timing__(setup|hold)_vio__count|"
    r"clock__skew__worst_(setup|hold)|route__(drc_errors|wirelength)|"
    r"magic__(drc_error|illegal_overlap)__count|klayout__drc_error__count|"
    r"antenna__violating__(nets|pins)|power__total|flow__(errors|warnings)__count)"
)


def build(run_dir):
    found = sorted(glob.glob(os.path.join(run_dir, "**", "final", "metrics.json"), recursive=True))
    if not found:
        found = sorted(glob.glob(os.path.join(run_dir, "**", "metrics.json"), recursive=True))
    if not found:
        print("::warning title=build metrics::no metrics.json found")
        return
    path = found[-1]
    m = json.load(open(path))
    lines = [f"source: {path}"]
    for k in sorted(m):
        if KEYS.match(k.split("__corner:")[0]):
            lines.append(f"{k} = {m[k]}")
    notice("build metrics", lines)
    cfg = sorted(glob.glob(os.path.join(run_dir, "**", "resolved.json"), recursive=True))
    if cfg:
        c = json.load(open(cfg[-1]))
        keep = ["CLOCK_PERIOD", "PL_TARGET_DENSITY_PCT", "DIE_AREA", "FP_SIZING",
                "STA_CORNERS", "DEFAULT_CORNER", "PDK", "STD_CELL_LIBRARY",
                "IO_DELAY_CONSTRAINT", "PNR_CORNERS", "RUN_POST_GRT_DESIGN_REPAIR",
                "MAX_TRANSITION_CONSTRAINT", "MAX_FANOUT_CONSTRAINT",
                "DESIGN_REPAIR_MAX_SLEW_PCT", "GRT_DESIGN_REPAIR_MAX_SLEW_PCT",
                "CTS_SINK_CLUSTERING_SIZE", "CTS_CLK_MAX_FANOUT"]
        notice("build config", [f"{k} = {c.get(k)}" for k in keep if k in c])


def hashes(files):
    notice("source hashes", [f"{hashlib.sha256(open(f, 'rb').read()).hexdigest()}  {f}" for f in files])


def sta(run_dir):
    """Per-corner post-route signoff summary from the stapostpnr step."""
    dirs = sorted(glob.glob(os.path.join(run_dir, "*-openroad-stapostpnr")))
    if not dirs:
        print("::warning title=sta::no stapostpnr step found")
        return
    top = dirs[-1]
    head = [f"source: {top}"]
    for corner in sorted(os.listdir(top)):
        chk = os.path.join(top, corner, "checks.rpt")
        if not os.path.isfile(chk):
            continue
        text = open(chk).read()
        # report_check_types -violators: sections headed "max slew",
        # "max capacitance", "max fanout"; offending pins end in (VIOLATED)
        section, viol = None, {}
        for line in text.splitlines():
            low = line.strip().lower()
            for name in ("max slew", "max capacitance", "max fanout"):
                if low.startswith(name):
                    section = name
            if "VIOLATED" in line and section:
                viol.setdefault(section, []).append(" ".join(line.split()))
        counts = ", ".join(f"{k}={len(v)}" for k, v in viol.items()) or "no slew/cap/fanout violators"
        ws = {}
        for kind in ("ws.max", "ws.min"):
            f = os.path.join(top, corner, f"{kind}.rpt")
            if os.path.isfile(f):
                m = re.search(r"(-?\d+\.\d+)", open(f).read())
                ws[kind] = m.group(1) if m else "?"
        head.append(f"{corner}: setup_ws={ws.get('ws.max','?')} hold_ws={ws.get('ws.min','?')} {counts}")
        lines = []
        for k, v in viol.items():
            lines.append(f"-- {k}: {len(v)}")
            lines.extend(v[:40])
        if lines:
            notice(f"sta violators {corner}", lines)
    notice("sta summary", head)


OUT_PINS = {"X", "Y", "Q", "Q_N", "HI", "LO", "COUT", "SUM"}


def _netlist(run_dir):
    nls = sorted(glob.glob(os.path.join(run_dir, "final", "nl", "*.nl.v")))
    if not nls:
        return None, None
    text = open(nls[0]).read()
    insts, driver = {}, {}
    for cell, name, body in re.findall(
            r"((?:sky130_fd_sc_hd__|sg13cmos5l_|sg13g2_|gf180mcu_fd_sc_\w+?__)\w+)\s+(\\?\S+)\s*\((.*?)\);", text, re.S):
        pins = {p: n.strip() for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", body)}
        insts[name.lstrip("\\")] = (cell, pins)
        for p, n in pins.items():
            if p in OUT_PINS and n:
                driver[n] = name.lstrip("\\")
    return insts, driver


def trace(run_dir):
    """Name the RTL nets behind the slew/fanout violators at max_ss."""
    insts, driver = _netlist(run_dir)
    if insts is None:
        print("::warning title=trace::no final netlist")
        return
    dirs = sorted(glob.glob(os.path.join(run_dir, "*-openroad-stapostpnr")))
    chk = os.path.join(dirs[-1], "max_ss_100C_1v60", "checks.rpt")
    section, slew, fan = None, [], []
    for line in open(chk):
        low = line.strip().lower()
        for name in ("max slew", "max capacitance", "max fanout"):
            if low.startswith(name):
                section = name
        if "VIOLATED" in line:
            pin = line.split()[0]
            (slew if section == "max slew" else fan if section == "max fanout" else []).append(pin)

    def root(net, hops=0):
        d = driver.get(net)
        while d and hops < 20:
            cell, pins = insts[d]
            kind = cell.split("__")[1]
            if not re.match(r"(buf|clkbuf|dlygate|dlymetal|clkdlybuf)", kind) or "A" not in pins:
                return f"{net} <- {d} ({kind})"
            net, d, hops = pins["A"], driver.get(pins["A"]), hops + 1
        return f"{net} <- {'port' if not d else d}"

    from collections import Counter
    roots = Counter()
    for pin in slew:
        inst, p = pin.rsplit("/", 1)
        if inst not in insts:
            continue
        cell, pins = insts[inst]
        net = pins.get(p)
        if net:
            roots[root(net)] += 1
    lines = [f"max_ss slew violator pins: {len(slew)}, grouped by root driver (through buffers):"]
    lines += [f"{n:5d}  {r}" for r, n in roots.most_common(40)]
    fan_cells = Counter(insts[p.rsplit('/', 1)[0]][0].split("__")[1]
                        if p.rsplit('/', 1)[0] in insts else "?" for p in fan)
    lines.append(f"max_ss fanout violators: {len(fan)} by cell: {dict(fan_cells)}")
    nonclk = [p for p in fan if not p.startswith("clkbuf_")]
    lines.append(f"non-clock fanout violators: {nonclk[:20]}")
    for log in sorted(glob.glob(os.path.join(run_dir, "*repairdesign*", "*.log"))):
        for line in open(log, errors="replace"):
            if re.search(r"RSZ-00(34|35|36|37|38|39|40|41|43)|slew|fanout|cap", line) and "INFO" in line:
                lines.append(os.path.basename(os.path.dirname(log)) + ": " + line.strip())
    notice("violator trace", lines)


def fanout(run_dir):
    """List each max-fanout violator with its cell, net and load cells (any PDK)."""
    nls = sorted(glob.glob(os.path.join(run_dir, "final", "nl", "*.nl.v")))
    dirs = sorted(glob.glob(os.path.join(run_dir, "*-openroad-stapostpnr")))
    if not nls or not dirs:
        print("::warning title=fanout::no netlist or STA reports")
        return
    text = open(nls[0]).read()
    insts, loads = {}, {}
    for cell, name, body in re.findall(
            r"\b((?:sky130_fd_sc_hd__|sg13cmos5l_|sg13g2_|gf180mcu_fd_sc_\w+?__)\w+)\s+(\\?\S+)\s*\((.*?)\);",
            text, re.S):
        name = name.lstrip("\\")
        pins = {p: n.strip() for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", body)}
        insts[name] = (cell, pins)
        for p, n in pins.items():
            if p not in OUT_PINS and n:
                loads.setdefault(n, []).append(f"{name}:{cell.split('_', 1)[-1] if cell.startswith('sg13') else cell}.{p}")
    chks = [c for c in glob.glob(os.path.join(dirs[-1], "*", "checks.rpt")) if "slow" in c or "ss" in c]
    chks = chks or glob.glob(os.path.join(dirs[-1], "*", "checks.rpt"))
    lines, section, seen = [f"checks: {chks[0]}"], None, set()
    for line in open(chks[0]):
        low = line.strip().lower()
        for nm in ("max slew", "max capacitance", "max fanout"):
            if low.startswith(nm):
                section = nm
        if section == "max fanout" and "VIOLATED" in line:
            pin = line.split()[0]
            inst, p = pin.rsplit("/", 1)
            if inst in seen or inst not in insts:
                continue
            seen.add(inst)
            cell, pins = insts[inst]
            net = pins.get(p, "?")
            ld = loads.get(net, [])
            lines.append(f"{pin} {cell} net={net} loads={len(ld)}: " + " ".join(ld[:16]))
    notice("fanout detail", lines)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "tests":
        tests(sys.argv[2], sys.argv[3])
    elif mode == "build":
        build(sys.argv[2])
    elif mode == "hashes":
        hashes(sys.argv[2:])
    elif mode == "sta":
        sta(sys.argv[2])
    elif mode == "trace":
        trace(sys.argv[2])
    elif mode == "fanout":
        fanout(sys.argv[2])
