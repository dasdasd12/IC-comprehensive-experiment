from __future__ import annotations

import sys
import warnings
from bisect import bisect_right
from pathlib import Path

import control
import numpy as np
import scipy
from control.matlab import c2d, lsim, tf


SIM_CYCLES = 30000
TCLK = 10e-9
TAU = 10e-6
TS1_CYCLES = 10000
TS2_CYCLES = 100
ERROR_LIMIT_Q10 = 8
CHECK_TIME_FIRST_PS = 85_000
CHECK_TIME_STEP_PS = 10_000

SIGNALS = ("x1_q10", "x2_q10", "x3_q10", "y1_q10", "y2_q10", "y3_q10")


def signed_value(bits: str, width: int) -> int | None:
    if any(ch in bits for ch in "xzXZ"):
        return None
    value = int(bits, 2)
    if width > 1 and value >= (1 << (width - 1)):
        value -= 1 << width
    return value


def parse_top_signals(vcd_path: Path):
    code_to_name: dict[str, str] = {}
    code_width: dict[str, int] = {}
    events: dict[str, list[tuple[int, int]]] = {name: [] for name in SIGNALS}
    scopes: list[str] = []
    time_ps = 0
    in_defs = True

    with vcd_path.open("r", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue

            if in_defs:
                if line.startswith("$scope"):
                    scopes.append(line.split()[2])
                elif line.startswith("$upscope"):
                    if scopes:
                        scopes.pop()
                elif line.startswith("$var"):
                    parts = line.split()
                    width = int(parts[2])
                    code = parts[3]
                    name = parts[4]
                    if scopes == ["tb_ic_experiment"] and name in SIGNALS:
                        code_to_name[code] = name
                        code_width[code] = width
                elif line.startswith("$enddefinitions"):
                    in_defs = False
                continue

            if line.startswith("#"):
                time_ps = int(line[1:])
            elif line[0] in "bB":
                bits, code = line[1:].split()
                if code in code_to_name:
                    value = signed_value(bits, code_width[code])
                    if value is not None:
                        events[code_to_name[code]].append((time_ps, value))
            elif line[0] in "01xzXZ":
                code = line[1:]
                if code in code_to_name:
                    value = signed_value(line[0], code_width[code])
                    if value is not None:
                        events[code_to_name[code]].append((time_ps, value))

    missing = [name for name, values in events.items() if not values]
    if missing:
        raise RuntimeError(f"missing VCD values for: {', '.join(missing)}")
    return events


def value_at(events: list[tuple[int, int]], time_ps: int) -> int:
    times = [item[0] for item in events]
    idx = bisect_right(times, time_ps) - 1
    if idx < 0:
        return events[0][1]
    return events[idx][1]


def round_real_to_q10(value: float) -> int:
    scaled = value * 10.0
    if scaled >= 0.0:
        return int(scaled + 0.5)
    return -int((-scaled) + 0.5)


def stimulus_q10(index: int) -> tuple[int, int, int]:
    phase1 = index % TS1_CYCLES
    if phase1 < TS1_CYCLES // 2:
        x1 = ((phase1 * 1000) + (TS1_CYCLES // 4)) // (TS1_CYCLES // 2)
    else:
        x1 = (((TS1_CYCLES - phase1) * 1000) + (TS1_CYCLES // 4)) // (TS1_CYCLES // 2)

    phase2 = index % TS2_CYCLES
    x2 = ((phase2 * 2000) + (TS2_CYCLES // 2)) // TS2_CYCLES
    x3 = 1000 if x1 >= x2 else 0
    return x1, x2, x3


def matlab_control_outputs():
    h1s = tf([1.0], [TAU, 1.0])
    h1z = c2d(h1s, TCLK, "zoh")
    hz = h1z * h1z

    stim = np.array([stimulus_q10(i) for i in range(SIM_CYCLES + 2)], dtype=float) / 10.0
    t = np.arange(SIM_CYCLES + 2, dtype=float) * TCLK

    outputs = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for column in range(3):
            yout, _, _ = lsim(hz, stim[:, column], t)
            # Two cascaded z-domain transfer-function factors introduce two
            # displayed lsim samples of delay; y[k+2] is the RTL sample k.
            outputs.append(np.asarray(yout, dtype=float)[2 : SIM_CYCLES + 2])
    return outputs


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: matlab_control_verify.py <wave.vcd>")
        return 2

    vcd_path = Path(sys.argv[1])
    events = parse_top_signals(vcd_path)
    y1_model, y2_model, y3_model = matlab_control_outputs()

    max_err = {name: 0 for name in SIGNALS}
    failures: list[str] = []
    x_values = {"x1_q10": [], "x2_q10": [], "x3_q10": []}

    for i in range(SIM_CYCLES):
        expected_x1, expected_x2, expected_x3 = stimulus_q10(i)
        expected = {
            "x1_q10": expected_x1,
            "x2_q10": expected_x2,
            "x3_q10": expected_x3,
            "y1_q10": round_real_to_q10(y1_model[i]),
            "y2_q10": round_real_to_q10(y2_model[i]),
            "y3_q10": round_real_to_q10(y3_model[i]),
        }
        x_values["x1_q10"].append(expected_x1)
        x_values["x2_q10"].append(expected_x2)
        x_values["x3_q10"].append(expected_x3)

        sample_time = CHECK_TIME_FIRST_PS + i * CHECK_TIME_STEP_PS
        for name, expected_value in expected.items():
            got = value_at(events[name], sample_time)
            err = abs(got - expected_value)
            if err > max_err[name]:
                max_err[name] = err
            if err > ERROR_LIMIT_Q10:
                failures.append(
                    f"sample={i} signal={name} got={got} expected={expected_value} err_q10={err}"
                )
                if len(failures) >= 12:
                    break
        if len(failures) >= 12:
            break

    print(f"[MATLAB ENV] python={sys.version.split()[0]}")
    print(
        f"[MATLAB ENV] control={control.__version__} "
        f"numpy={np.__version__} scipy={scipy.__version__}"
    )
    print("[MATLAB MODEL] H1z=c2d(tf([1],[tau,1]), Tclk, 'zoh'), H(z)=H1z^2")
    print("[MATLAB INFO] N and M are period indices: N=floor(t/Ts1), M=floor(t/Ts2)")
    print("[MATLAB INFO] x2(t)=200/Ts2*(t-M*Ts2), Ts2=1us, Q10 max sample=1980")
    print(
        "[MATLAB INFO] stimulus ranges q10: "
        f"x1={min(x_values['x1_q10'])}..{max(x_values['x1_q10'])} "
        f"x2={min(x_values['x2_q10'])}..{max(x_values['x2_q10'])} "
        f"x3={min(x_values['x3_q10'])}..{max(x_values['x3_q10'])}"
    )
    print(
        "[MATLAB INFO] max_err_q10: "
        + " ".join(f"{name}={value}" for name, value in max_err.items())
        + f" limit={ERROR_LIMIT_Q10}"
    )

    if failures:
        for failure in failures:
            print(f"[MATLAB FAIL] {failure}")
        return 1

    print("[MATLAB PASS] VCD signals match the MATLAB-style control.matlab model within tolerance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
