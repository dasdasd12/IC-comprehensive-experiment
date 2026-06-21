from __future__ import annotations

import sys
from bisect import bisect_right
from pathlib import Path


SIM_CYCLES = 30000
TS1_CYCLES = 10000
TS2_CYCLES = 100
ALPHA = 0.0009995001666250083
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
                    parts = line.split()
                    scopes.append(parts[2])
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


def update_filter(in_q10: int, state: tuple[float, float]) -> tuple[float, float]:
    s1, s2 = state
    x = in_q10 / 10.0
    next_s1 = s1 + ALPHA * (x - s1)
    next_s2 = s2 + ALPHA * (next_s1 - s2)
    return next_s1, next_s2


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: independent_model_check.py <wave.vcd>")
        return 2

    events = parse_top_signals(Path(sys.argv[1]))
    state1 = (0.0, 0.0)
    state2 = (0.0, 0.0)
    state3 = (0.0, 0.0)
    max_err = {name: 0 for name in SIGNALS}
    failures: list[str] = []
    x1_values: list[int] = []
    x2_values: list[int] = []
    x3_values: list[int] = []

    for i in range(SIM_CYCLES):
        expected_x1, expected_x2, expected_x3 = stimulus_q10(i)
        state1 = update_filter(expected_x1, state1)
        state2 = update_filter(expected_x2, state2)
        state3 = update_filter(expected_x3, state3)
        expected = {
            "x1_q10": expected_x1,
            "x2_q10": expected_x2,
            "x3_q10": expected_x3,
            "y1_q10": round_real_to_q10(state1[1]),
            "y2_q10": round_real_to_q10(state2[1]),
            "y3_q10": round_real_to_q10(state3[1]),
        }
        x1_values.append(expected_x1)
        x2_values.append(expected_x2)
        x3_values.append(expected_x3)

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

    print("[MODEL INFO] independent floating-point z-domain model")
    print("[MODEL INFO] N and M are period indices: N=floor(t/Ts1), M=floor(t/Ts2)")
    print("[MODEL INFO] x2(t)=200/Ts2*(t-M*Ts2), Ts2=1us, Q10 max sample=1980")
    print(
        f"[MODEL INFO] stimulus ranges q10: "
        f"x1={min(x1_values)}..{max(x1_values)} "
        f"x2={min(x2_values)}..{max(x2_values)} "
        f"x3={min(x3_values)}..{max(x3_values)}"
    )
    print(
        "[MODEL INFO] max_err_q10: "
        + " ".join(f"{name}={value}" for name, value in max_err.items())
        + f" limit={ERROR_LIMIT_Q10}"
    )

    if failures:
        for failure in failures:
            print(f"[MODEL FAIL] {failure}")
        return 1

    print("[MODEL PASS] VCD signals match the independent floating-point model within tolerance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
