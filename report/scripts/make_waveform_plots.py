from __future__ import annotations

from bisect import bisect_right
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
VCD = Path(r"C:/program1/Program/2019.2vivadoprj-master/IC experiment/tb_ic_experiment.vcd")
FIG_DIR = ROOT / "figures"

SIGNALS = {
    "x1_q10": {"label": "x1(t)", "color": (38, 91, 171), "width": 16},
    "x2_q10": {"label": "x2(t)", "color": (42, 135, 74), "width": 16},
    "x3_q10": {"label": "x3(t)", "color": (197, 91, 35), "width": 16},
    "y1_q10": {"label": "y1(t)", "color": (117, 78, 164), "width": 16},
    "y2_q10": {"label": "y2(t)", "color": (34, 132, 140), "width": 16},
    "y3_q10": {"label": "y3(t)", "color": (193, 57, 76), "width": 16},
}


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:/Windows/Fonts/arialbd.ttf" if bold else r"C:/Windows/Fonts/arial.ttf",
        r"C:/Windows/Fonts/calibrib.ttf" if bold else r"C:/Windows/Fonts/calibri.ttf",
        r"C:/Windows/Fonts/simhei.ttf",
    ]
    for item in candidates:
        path = Path(item)
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def signed_value(binary: str, width: int) -> int | None:
    if any(ch in binary for ch in "xzXZ"):
        return None
    value = int(binary, 2)
    if width > 1 and value >= (1 << (width - 1)):
        value -= 1 << width
    return value


def parse_top_signals(vcd_path: Path):
    code_to_name: dict[str, str] = {}
    code_width: dict[str, int] = {}
    series: dict[str, list[tuple[float, float]]] = {name: [] for name in SIGNALS}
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
                        series[code_to_name[code]].append((time_ps / 1_000_000.0, value / 10.0))
            elif line[0] in "01xzXZ":
                code = line[1:]
                if code in code_to_name:
                    value = signed_value(line[0], code_width[code])
                    if value is not None:
                        series[code_to_name[code]].append((time_ps / 1_000_000.0, value / 10.0))

    missing = [name for name, values in series.items() if not values]
    if missing:
        raise RuntimeError(f"missing VCD values for: {', '.join(missing)}")
    return series


def value_at(events: list[tuple[float, float]], t_us: float) -> float:
    times = [item[0] for item in events]
    idx = bisect_right(times, t_us) - 1
    if idx < 0:
        return events[0][1]
    return events[idx][1]


def sample_series(events: list[tuple[float, float]], x_min: float, x_max: float, samples: int):
    step = (x_max - x_min) / (samples - 1)
    return [(x_min + i * step, value_at(events, x_min + i * step)) for i in range(samples)]


def window_series(events: list[tuple[float, float]], x_min: float, x_max: float):
    points = [(x_min, value_at(events, x_min))]
    points.extend((t, value) for t, value in events if x_min < t < x_max)
    points.append((x_max, value_at(events, x_max)))
    return points


def draw_panel(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    series: dict[str, list[tuple[float, float]]],
    names: list[str],
    x_range: tuple[float, float],
    y_range: tuple[float, float],
):
    left, top, right, bottom = box
    font = load_font(24)
    title_font = load_font(30, bold=True)
    small_font = load_font(20)
    x_min, x_max = x_range
    y_min, y_max = y_range

    draw.rectangle(box, fill=(255, 255, 255), outline=(200, 200, 200), width=1)
    plot_left = left + 95
    plot_right = right - 40
    plot_top = top + 68
    plot_bottom = bottom - 62

    draw.text((plot_left + 18, top + 18), title, fill=(30, 30, 30), font=title_font)
    draw.line((plot_left, plot_bottom, plot_right, plot_bottom), fill=(40, 40, 40), width=2)
    draw.line((plot_left, plot_top, plot_left, plot_bottom), fill=(40, 40, 40), width=2)

    for i in range(6):
        ratio = i / 5
        x = plot_left + ratio * (plot_right - plot_left)
        t_value = x_min + ratio * (x_max - x_min)
        draw.line((x, plot_top, x, plot_bottom), fill=(230, 230, 230), width=1)
        draw.text((x - 28, plot_bottom + 12), f"{t_value:.0f}", fill=(70, 70, 70), font=small_font)

    for i in range(5):
        ratio = i / 4
        y = plot_bottom - ratio * (plot_bottom - plot_top)
        value = y_min + ratio * (y_max - y_min)
        draw.line((plot_left, y, plot_right, y), fill=(230, 230, 230), width=1)
        draw.text((left + 18, y - 12), f"{value:.0f}", fill=(70, 70, 70), font=small_font)

    draw.text((plot_left + (plot_right - plot_left) / 2 - 70, bottom - 34), "time (us)", fill=(40, 40, 40), font=font)
    draw.text((left + 12, plot_top - 36), "value", fill=(40, 40, 40), font=font)

    def to_px(point: tuple[float, float]):
        t, val = point
        x = plot_left + (t - x_min) / (x_max - x_min) * (plot_right - plot_left)
        y = plot_bottom - (val - y_min) / (y_max - y_min) * (plot_bottom - plot_top)
        return int(round(x)), int(round(y))

    legend_x = right - 440
    legend_y = top + 18
    for idx, name in enumerate(names):
        meta = SIGNALS[name]
        draw.line((legend_x + idx * 135, legend_y + 16, legend_x + idx * 135 + 42, legend_y + 16),
                  fill=meta["color"], width=5)
        draw.text((legend_x + idx * 135 + 50, legend_y + 3), meta["label"], fill=(40, 40, 40), font=small_font)

    for name in names:
        points = window_series(series[name], x_min, x_max)
        px_points = [to_px(point) for point in points]
        color = SIGNALS[name]["color"]
        width = 3
        for previous, current in zip(px_points, px_points[1:]):
            prev_x, prev_y = previous
            curr_x, curr_y = current
            if curr_x != prev_x:
                draw.line((prev_x, prev_y, curr_x, prev_y), fill=color, width=width)
            if curr_y != prev_y:
                draw.line((curr_x, prev_y, curr_x, curr_y), fill=color, width=width)


def make_overview(series):
    image = Image.new("RGB", (1700, 980), (245, 247, 250))
    draw = ImageDraw.Draw(image)
    draw_panel(
        draw,
        (60, 60, 1640, 470),
        "Input stimulus from VCD",
        series,
        ["x1_q10", "x2_q10", "x3_q10"],
        (0.0, 300.0),
        (0.0, 205.0),
    )
    draw_panel(
        draw,
        (60, 520, 1640, 930),
        "Second-order RC low-pass outputs from VCD",
        series,
        ["y1_q10", "y2_q10", "y3_q10"],
        (0.0, 300.0),
        (0.0, 205.0),
    )
    image.save(FIG_DIR / "waveforms_overview.png")


def make_zoom(series):
    image = Image.new("RGB", (1700, 980), (245, 247, 250))
    draw = ImageDraw.Draw(image)
    draw_panel(
        draw,
        (60, 60, 1640, 470),
        "Input stimulus zoom: first 20 us",
        series,
        ["x1_q10", "x2_q10", "x3_q10"],
        (0.0, 20.0),
        (0.0, 205.0),
    )
    draw_panel(
        draw,
        (60, 520, 1640, 930),
        "Filter output zoom: first 20 us",
        series,
        ["y1_q10", "y2_q10", "y3_q10"],
        (0.0, 20.0),
        (0.0, 205.0),
    )
    image.save(FIG_DIR / "waveforms_zoom.png")


def make_log_image():
    font = load_font(24)
    title_font = load_font(30, bold=True)
    def read_log(path: Path) -> list[str]:
        data = path.read_bytes()
        encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in data[:80] else "utf-8"
        return data.decode(encoding, errors="replace").splitlines()

    lines = read_log(ROOT / "sim.log")
    health = read_log(ROOT / "vcd_health.log")
    model = read_log(ROOT / "independent_model.log")
    matlab = read_log(ROOT / "matlab_control_verify.log")
    text_lines = (
        ["Icarus simulation log"] + lines
        + ["", "VCD health check"] + health
        + ["", "Independent floating-point model check"] + model
        + ["", "MATLAB-style control.matlab verification"] + matlab
    )
    width = 1700
    line_h = 32
    height = max(520, 80 + line_h * len(text_lines))
    image = Image.new("RGB", (width, height), (248, 249, 251))
    draw = ImageDraw.Draw(image)
    y = 30
    for i, line in enumerate(text_lines):
        f = title_font if line in (
            "Icarus simulation log",
            "VCD health check",
            "Independent floating-point model check",
            "MATLAB-style control.matlab verification",
        ) else font
        color = (30, 30, 30)
        if "[PASS]" in line or "[VCD PASS]" in line or "[MODEL PASS]" in line or "[MATLAB PASS]" in line:
            color = (16, 112, 60)
        elif "[FAIL]" in line:
            color = (180, 35, 35)
        draw.text((45, y), line, fill=color, font=f)
        y += 42 if f == title_font else line_h
    image.save(FIG_DIR / "simulation_logs.png")


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    series = parse_top_signals(VCD)
    make_overview(series)
    make_zoom(series)
    make_log_image()
    for path in sorted(FIG_DIR.glob("*.png")):
        print(path, path.stat().st_size)


if __name__ == "__main__":
    main()
