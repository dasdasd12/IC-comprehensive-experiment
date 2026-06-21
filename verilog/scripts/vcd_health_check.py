from __future__ import annotations

import sys
from pathlib import Path


REQUIRED = [
    "clk",
    "rst_n",
    "x1_q10",
    "x2_q10",
    "x3_q10",
    "y1_q10",
    "y2_q10",
    "y3_q10",
]


def parse_vcd(path: Path):
    scopes: list[str] = []
    code_to_signal: dict[str, list[tuple[str, int]]] = {}
    events: dict[str, list[tuple[int, str]]] = {}
    time = 0
    in_defs = True

    for raw_line in path.read_text(errors="replace").splitlines():
        line = raw_line.strip()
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
                fullname = ".".join(scopes + [name])
                code_to_signal.setdefault(code, []).append((fullname, width))
                events.setdefault(fullname, [])
            elif line.startswith("$enddefinitions"):
                in_defs = False
            continue

        if line.startswith("#"):
            time = int(line[1:])
        elif line[0] in "01xzXZ":
            value = line[0].lower()
            code = line[1:]
            if code in code_to_signal:
                for fullname, _ in code_to_signal[code]:
                    events.setdefault(fullname, []).append((time, value))
        elif line[0] in "bB":
            payload = line[1:].split()
            if len(payload) == 2:
                value, code = payload
                if code in code_to_signal:
                    for fullname, _ in code_to_signal[code]:
                        events.setdefault(fullname, []).append((time, value.lower()))

    return events


def pick_signal(events: dict[str, list[tuple[int, str]]], basename: str) -> str | None:
    matches = [name for name in events if name.split(".")[-1] == basename]
    if not matches:
        return None
    matches.sort(key=lambda item: (item.count("."), len(item)))
    return matches[0]


def value_to_int(value: str) -> int | None:
    if any(ch in value for ch in "xz"):
        return None
    if value in ("0", "1"):
        return int(value)
    return int(value, 2)


def values_after(items: list[tuple[int, str]], time: int) -> list[str]:
    return [value for t, value in items if t >= time]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: vcd_health_check.py <wave.vcd>")
        return 2

    path = Path(sys.argv[1])
    events = parse_vcd(path)
    failures: list[str] = []

    selected: dict[str, str] = {}
    for name in REQUIRED:
        full = pick_signal(events, name)
        if full is None:
            failures.append(f"missing signal: {name}")
        else:
            selected[name] = full

    if failures:
        for failure in failures:
            print(f"[VCD FAIL] {failure}")
        return 1

    clk_events = events[selected["clk"]]
    clk_times = []
    previous = None
    for t, value in clk_events:
        if value in ("0", "1") and value != previous:
            clk_times.append(t)
            previous = value
        if len(clk_times) >= 40:
            break
    clk_deltas = [b - a for a, b in zip(clk_times, clk_times[1:])]
    if len(clk_deltas) < 10 or len(set(clk_deltas[:10])) != 1:
        failures.append("clock half-period is not stable in the first checked transitions")

    rst_values = events[selected["rst_n"]]
    rst_release_times = [t for t, value in rst_values if value == "1"]
    if len(rst_release_times) != 1:
        failures.append(f"reset release count is {len(rst_release_times)}, expected 1")
    rst_release = rst_release_times[0] if rst_release_times else 0

    for short in REQUIRED[2:]:
        vals = values_after(events[selected[short]], rst_release)
        if not vals:
            failures.append(f"{short} has no value changes after reset")
            continue
        if any("x" in value or "z" in value for value in vals):
            failures.append(f"{short} contains X/Z after reset")
            continue
        decoded = [value_to_int(value) for value in vals]
        ints = [value for value in decoded if value is not None]
        if len(set(ints)) < 2:
            failures.append(f"{short} appears stuck after reset")
        else:
            print(
                f"[VCD INFO] {short}: changes={len(ints)} distinct={len(set(ints))} "
                f"min={min(ints)} max={max(ints)}"
            )

    if failures:
        for failure in failures:
            print(f"[VCD FAIL] {failure}")
        return 1

    print(
        f"[VCD PASS] clock/reset sane, required signals toggle, and no X/Z values "
        f"after reset in {path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
