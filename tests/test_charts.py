"""Plots as interactive charts: the right values in the right places, or else the picture as before."""
import datetime as dt
import html
import json
import math
import re
import threading
import warnings

import pytest

from html_report import capture, charts
from html_report.reporter import HTMLReporter

from .conftest import assert_well_formed, body

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")
np = pytest.importorskip("numpy")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import dates, ticker  # noqa: E402


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    plt.close("all")


class Chart:
    """What a reader (and the script) gets to see of the current figure."""

    def __init__(self, title=""):
        plt.gcf().canvas.draw()
        self.html = charts.from_figure(plt.gcf(), title)
        assert self.html is not None, "shown as a picture"
        assert_well_formed(self.html)
        self.cells = re.split(r'(?=<div class="ch" )', self.html)[1:]
        self.data = [json.loads(html.unescape(re.search(r"data-chart='([^']*)'", cell).group(1))) for cell in self.cells]
        self.series = [s for data in self.data for s in data["s"]]
        for data in self.data:
            for s in data["s"]:
                if isinstance(s["x"], int):  # the same as in an earlier series
                    s["x"] = data["s"][s["x"]]["x"]

    def values(self, n=0):
        return list(zip(self.series[n]["x"], self.series[n]["y"]))

    def places(self, n=0, cell=0):
        """The positions of a series: from 0 to 1000, from left to right and from bottom to top."""
        flat = self.data[cell]["s"][n].get("p")
        if flat is None:
            drawn = re.search(rf'<g class="sr" data-s="{n}".*?<path class="pt" d="([^"]*)"', self.cells[cell], re.S).group(1)
            flat = [float(v) for v in re.findall(r"-?[\d.]+", drawn)]
            flat = [1000 - v if i % 2 else v for i, v in enumerate(flat)]
        return list(zip(flat[::2], flat[1::2]))

    def ticks(self, which, cell=0):
        """[(position, label)] of an axis."""
        part = re.search(r'<div class="yt">(.*?)</div>' if which == "y" else r'<div class="xt[^>]*><div>(.*?)</div>', self.cells[cell], re.S)
        found = re.findall(r'<b style="(?:left|bottom):([\d.]+)%[^"]*">(.*?)</b>', part.group(1), re.S)
        return [(float(position) * 10, html.unescape(label)) for position, label in found]

    def legend(self):
        return [html.unescape(name) for name in re.findall(r'class="lg".*?<span>(.*?)</span>', self.html)]

    def buttons(self):
        """Which series each of the legend's buttons switches on and off."""
        return [[int(n) for n in members.split()] for members in re.findall(r'<button[^>]* data-s="([\d ]+)"', self.html)]

    def bars(self, cell=0):
        """[(left, bottom, width, height)] of the bars."""
        found = re.findall(r'<i class="b[^"]*" style="left:([\d.]+)%;width:([\d.]+)%;bottom:([\d.]+)%;height:([\d.]+)%', self.cells[cell])
        return [tuple(float(v) * 10 for v in (left, bottom, width, height)) for left, width, bottom, height in found]


def number(label):
    label = label.replace("−", "-").rstrip("%")
    power = re.fullmatch(r"(-?)10<sup>(-?\d+)</sup>", label)
    if power:
        return float(f"{power.group(1)}1e{power.group(2)}")
    if re.fullmatch(r"\d{4}-\d\d(-\d\d)?", label):
        return dt.datetime.fromisoformat((label + "-01")[:10]).replace(tzinfo=dt.timezone.utc).timestamp()
    return float(label)


def scale(ticks, log=False, factor=1.0):
    """The function from values to positions that the labels of an axis promise."""
    write = math.log10 if log else float
    (low, a), (high, b) = ((position, write(number(label) * factor)) for position, label in (ticks[0], ticks[-1]))
    return lambda value: low + (write(value) - a) / (b - a) * (high - low)


X = np.linspace(1, 50, 40)
AXES = {
    "plain": (lambda: plt.plot(X, np.sin(X) - 3), {}),
    "falling": (lambda: (plt.plot(X, X * -2), plt.gca().invert_yaxis(), plt.gca().invert_xaxis()), {}),
    "logarithms": (lambda: plt.loglog(X, np.exp(-X / 4)), {"x_log": True, "y_log": True}),
    "log and linear": (lambda: plt.semilogy(X, 10 ** (X / 9)), {"y_log": True}),
    "large numbers": (lambda: plt.plot(X, X * 1e6), {"y_factor": 1e7}),
    "own limits": (lambda: (plt.plot(X, X), plt.xlim(10, 30), plt.ylim(0, 40)), {}),
    "percent": (lambda: (plt.plot(X, X / 100), plt.gca().yaxis.set_major_formatter(ticker.PercentFormatter(1))), {}),
    "dates": (lambda: plt.plot([dt.datetime(2026, 1, 1) + dt.timedelta(days=int(d)) for d in X], X), {}),
    "dots": (lambda: plt.scatter(X, X ** 2), {}),
    "steps": (lambda: plt.step(X, X ** 2), {}),
}


@pytest.mark.parametrize("name", AXES)
def test_every_point_is_where_the_axes_say(name):
    draw, how = AXES[name]
    plt.figure()
    draw()
    chart = Chart()
    x = scale(chart.ticks("x"), how.get("x_log", False))
    y = scale(chart.ticks("y"), how.get("y_log", False), how.get("y_factor", 1.0))
    assert len(chart.values()) == len(chart.places()) == 40
    for (x_value, y_value), (x_place, y_place) in zip(chart.values(), chart.places()):
        assert x(x_value) == pytest.approx(x_place, abs=1.5)
        assert y(y_value) == pytest.approx(y_place, abs=1.5)


def test_bars_are_as_high_as_the_axis_says():
    plt.figure()
    plt.bar(["north", "south", "east"], [12, 30, -5], label="orders")
    chart = Chart()
    assert chart.values() == [("north", 12), ("south", 30), ("east", -5)]
    y, names = scale(chart.ticks("y")), {label: position for position, label in chart.ticks("x")}
    for (name, value), (left, bottom, width, height) in zip(chart.values(), chart.bars()):
        assert left + width / 2 == pytest.approx(names[name], abs=.2)
        assert (bottom, bottom + height) == pytest.approx(sorted((y(0), y(value))), abs=1.5)


def test_bars_to_the_right():
    plt.figure()
    plt.barh(["random forest", "neural net"], [.88, .9])
    plt.xlabel("accuracy")
    chart = Chart()
    assert chart.data[0]["m"] == "y" and chart.data[0]["y"]["n"] == "accuracy"
    assert chart.values() == [("random forest", .88), ("neural net", .9)]
    x, names = scale(chart.ticks("x")), {label: position for position, label in chart.ticks("y")}
    for (name, value), (left, bottom, width, height) in zip(chart.values(), chart.bars()):
        assert bottom + height / 2 == pytest.approx(names[name], abs=.2)
        assert (left, left + width) == pytest.approx((x(0), x(value)), abs=1.5)


@pytest.mark.parametrize("by_hand", [True, False])
def test_bars_next_to_each_other_share_their_name(by_hand):
    fig, ax = plt.subplots()
    for i, year in enumerate(("2024", "2025", "2026")):
        ax.bar(np.arange(2) + (i - 1) * .25, [i + 1, i + 2], .25, label=year)
    if by_hand:
        ax.set_xticks([0, 1], ["Q1", "Q2"])
    else:
        ax.xaxis.set_major_locator(ticker.FixedLocator([0, 1]))
        ax.xaxis.set_major_formatter(ticker.FixedFormatter(["Q1", "Q2"]))
    chart = Chart()
    assert [chart.values(n) for n in range(3)] == [[("Q1", 1), ("Q2", 2)], [("Q1", 2), ("Q2", 3)], [("Q1", 3), ("Q2", 4)]]
    assert len({places[0][0] for places in map(chart.places, range(3))}) == 1  # so the script shows them together
    lefts = [left for left, *_ in chart.bars()]
    assert lefts[0] < lefts[2] < lefts[4] < lefts[1]  # but they are drawn side by side
    assert chart.legend() == ["2024", "2025", "2026"]


def test_stacked_bars_have_their_own_values():
    plt.figure()
    plt.bar(["a", "b"], [3, 5], label="done")
    plt.bar(["a", "b"], [4, 1], bottom=[3, 5], label="open")
    chart = Chart()
    assert chart.values(1) == [("a", 4), ("b", 1)]
    done, on_top = chart.bars()[0], chart.bars()[2]
    assert done[1] + done[3] == pytest.approx(on_top[1], abs=.2)


def test_wide_bars_stay_with_their_error_bars():
    plt.figure()
    plt.bar(np.arange(2) - .2, [3, 5], .4, yerr=.5)
    plt.bar(np.arange(2) + .2, [4, 4], .4, yerr=.5)
    plt.xticks([0, 1], ["a", "b"])
    chart = Chart()
    middles = sorted(left + width / 2 for left, _, width, _ in chart.bars())
    errors = sorted({float(x) for path in re.findall(r'class="seg"[^>]* d="([^"]*)"', chart.html) for x in re.findall(r"[ML]([\d.]+) ", path)})
    assert errors == pytest.approx(middles, abs=.2)


def test_histogram_says_what_each_bar_counts():
    plt.figure()
    plt.hist([1, 1.5, 2.5, 3.9, 3.95, -1], bins=[-2, 0, 2, 4])
    chart = Chart()
    assert chart.values() == [("−2 to 0", 1), ("0 to 2", 2), ("2 to 4", 3)]
    assert charts._ranges([[-.25084, -.04329], [-.04329, .16426]]) == ["−0.251 to −0.043", "−0.043 to 0.164"]


def test_long_line_keeps_its_peak_and_its_gaps():
    y = np.sin(np.arange(50_000) / 3000)
    y[12_345], y[30_000:31_000], y[40_010] = 7, np.nan, np.nan
    plt.figure()
    plt.plot(y)
    chart = Chart()
    assert 500 < len(chart.values()) <= 1600 and (12_345, 7) in chart.values()
    drawn = re.search(r'class="pt" d="([^"]*)"', chart.html).group(1)
    assert drawn.count("M") == 3 and "of 50,000 points" in chart.html  # also the gap of a single point
    assert max(b[0] - a[0] for a, b in zip(chart.places(), chart.places()[1:])) > 15  # 1000 of 50000, nothing in between


def test_many_long_lines_stay_light():
    plt.figure()
    for n in range(10):
        plt.plot(np.cumsum(np.random.default_rng(n).normal(size=20_000)))
    assert len(Chart().html) < 350_000


def test_missing_values_are_gaps():
    plt.figure()
    plt.plot([1, 2, np.nan, 4, 5])
    plt.step(range(5), [1, 2, np.nan, 4, 5], where="post")
    chart = Chart()
    assert chart.values(0) == [(0, 1), (1, 2), (3, 4), (4, 5)] == chart.values(1)
    line, steps = re.findall(r'<path[^>]* d="([^"]*)"', chart.html)
    assert line.count("M") == 2 and steps.count("M") == 2
    last_x = float(re.findall(r"L([\d.]+) ", steps.split("M")[1])[-1])
    assert last_x == pytest.approx(scale(chart.ticks("x"))(2), abs=1.5)  # the step before the gap has its full length


def test_names_from_wherever_matplotlib_shows_them():
    plt.figure()
    plt.plot([1, 2], label="loss")
    plt.plot([2, 1], label="accuracy")
    assert Chart().legend() == ["loss", "accuracy"]
    plt.figure()
    plt.plot([1, 2])
    plt.plot([2, 1])
    plt.legend(["loss", "accuracy"])
    assert Chart().legend() == ["loss", "accuracy"]
    fig, axes = plt.subplots(1, 2)
    for ax in axes:
        ax.plot([1, 2], label="run")
    fig.legend(*axes[0].get_legend_handles_labels())
    assert Chart().legend() == ["run", "run"]


def test_stacked_areas_have_their_own_values():
    sums = np.array([[1, 2, 3], [3, 5, 4], [3.5, 6, 7]])
    plt.figure()
    for low, high, colour, name in zip([[0, 0, 0], *sums], sums, ("C0", "C1", "C2"), "abc"):  # how pandas does it
        plt.plot([0, 1, 2], high, color=colour)
        plt.fill_between([0, 1, 2], low, high, color=colour, label=name)
    plt.legend()
    chart = Chart()
    assert chart.legend() == ["a", "b", "c"] and [s["n"] for s in chart.series] == ["a", "b", "c"]
    assert [s["y"] for s in chart.series] == [[1, 2, 3], [2, 3, 1], [.5, 1, 3]]
    top = scale(chart.ticks("y"))
    assert [y for _, y in chart.places(2)] == pytest.approx([top(v) for v in sums[2]], abs=1.5)  # drawn at the sums


def test_a_band_around_a_line_is_not_a_stack():
    plt.figure()
    plt.plot([0, 1, 2], [2, 3, 4], label="mean")
    plt.plot([0, 1, 2], [1, 2, 3], label="low")
    plt.fill_between([0, 1, 2], [1, 2, 3], [3, 4, 5], color="C0", alpha=.2, label="spread")
    chart = Chart()
    assert [s["y"] for s in chart.series] == [[2, 3, 4], [1, 2, 3]]
    assert chart.legend() == ["mean", "low", "spread"]


def test_a_histogram_and_its_curve_belong_together():
    from matplotlib.patches import Patch

    plt.figure()
    plt.hist([1, 1.2, 2, 5], color="C0", alpha=.5, bins=[1, 2, 3])
    plt.hist([4, 4.2, 5, 6], color="C1", alpha=.5, bins=[4, 5, 6])
    plt.plot([1, 2, 3], [0, 2, 0], color="C0")
    plt.plot([4, 5, 6], [0, 2, 0], color="C1")
    plt.legend(handles=[Patch(color="C1", alpha=.5, label="new"), Patch(color="C0", alpha=.5, label="old")])
    chart = Chart()
    assert chart.legend() == ["new", "old"]  # in the order of the legend
    assert [s["n"] for s in chart.series] == ["old", "new", "old", "new"]
    assert chart.buttons() == [[1, 3], [0, 2]]


def test_a_legend_is_shown_completely_or_not_at_all():
    from matplotlib.patches import Patch

    def draw(*extra):
        plt.figure()
        plt.bar(["a", "b", "c"], [1, 2, 3], color=["green", "red", "green"])
        plt.legend(handles=[Patch(color="green", label="passed"), Patch(color="red", label="failed"), *extra])
        plt.gcf().canvas.draw()

    draw()
    assert Chart().legend() == ["passed", "failed"]
    draw(Patch(color="purple", label="something else"))
    assert charts.from_figure(plt.gcf()) is None


def test_names_that_cannot_be_encoded(tmp_path):
    plt.figure()
    plt.plot([1, 2], label="caf\udce9")  # without a legend: not every version of matplotlib can draw this
    rep = HTMLReporter(run_info=False, autosave=False)
    rep.plot(title="caf\udce9")
    page = open(rep.save(tmp_path / "out.html", announce=False), encoding="utf-8").read()
    data = json.loads(html.unescape(re.search(r"data-chart='([^']*)'", page).group(1)))
    assert data["s"][0]["n"] == "caf\udce9" and "<h3>caf\\udce9</h3>" in page


def test_leftovers_of_other_libraries_do_not_matter():
    plt.figure()
    plt.scatter([1, 2], [1, 2], label="a")
    plt.scatter([], [], label="only for a legend")
    plt.bar([1], [2]).patches[0].remove()
    assert [s["n"] for s in Chart().series] == ["a"]


def test_stems():
    plt.figure()
    plt.stem([1, 3, 2], label="lags")
    chart = Chart()
    assert [(s["n"], s["y"]) for s in chart.series] == [("lags", [1, 3, 2])] and 'class="ref"' in chart.html


def test_series_without_a_name():
    plt.figure()
    plt.scatter([1, 2, 3], [1, 3, 2])
    plt.plot([1, 3], [1, 3], "k", label="fit")
    plt.ylabel("weight")
    plt.legend()
    chart = Chart()
    assert chart.legend() == ["fit"]  # as in matplotlib
    assert [s["n"] for s in chart.series] == ["fit", "weight"]


def test_dots_grouped_by_colour_need_a_legend():
    from matplotlib.lines import Line2D

    plt.figure()
    colours = ["#cc0000", "#0000cc", "#cc0000"]
    plt.scatter([1, 2, 3], [3, 2, 1], c=colours)
    plt.gcf().canvas.draw()
    assert charts.from_figure(plt.gcf()) is None  # what do the colours mean?
    plt.legend(handles=[Line2D([], [], color=c, marker="o", linestyle="", label=n) for c, n in (("#cc0000", "setosa"), ("#0000cc", "virginica"))])
    chart = Chart()
    assert chart.legend() == ["setosa", "virginica"]
    assert sorted(chart.values(0)) == [(1, 3), (3, 1)] and chart.values(1) == [(2, 2)]


def test_lines_and_areas_to_compare_with():
    plt.figure()
    plt.plot([1, 2, 3], [1, 2, 3], label="mean")
    plt.fill_between([1, 2, 3], [0, 1, 2], [2, 3, 4], alpha=.2)
    plt.axhline(2.5, ls="--", color="gray", label="target")
    plt.axvspan(1, 1.5, color="orange", alpha=.2, label="warm-up")
    chart = Chart()
    assert [s["n"] for s in chart.series] == ["mean"]  # there are no values to read from the others
    assert chart.legend() == ["mean", "target", "warm-up"]
    left, level, right, end = map(float, re.search(r'class="ref"[^>]* d="M(\S+) (\S+)L(\S+) (\S+)"', chart.html).groups())
    assert (left, right, level) == (0, 1000, end)
    assert 1000 - level == pytest.approx(scale(chart.ticks("y"))(2.5), abs=1.5)
    group = re.search(r'<g class="sr" data-s="0".*?</g></g>', chart.html, re.S).group(0)
    assert 'class="area"' in group  # the band is switched off together with its line


def test_colours():
    plt.figure()
    for colour in (None, None, "tab:red", "black", "C5"):
        plt.plot([1, 2], color=colour)
    styles = re.findall(r'<g class="sr"[^>]*style="([^"]*)"', Chart().html)
    assert styles[:2] == ["--c:var(--s1)", "--c:var(--s2)"] and styles[2].startswith("--c:#d62728")
    assert styles[3:] == ["--c:var(--text)", "--c:var(--s6)"]


def test_ink_is_what_stands_out():
    with plt.style.context("dark_background"):
        plt.figure()
        plt.plot([1, 2], "w")
        plt.plot([2, 1], "k")
        styles = re.findall(r'<g class="sr"[^>]*style="([^"]*)"', Chart().html)
    assert styles == ["--c:var(--text)", "--c:var(--panel)"]


def test_subplots():
    fig, axes = plt.subplots(2, 2, sharex=True, figsize=(9, 6), gridspec_kw={"width_ratios": [3, 1]})
    for n, ax in enumerate(axes.flat):
        ax.plot([n, n + 1])
        ax.set_title(f"part {n}")
    fig.suptitle("all of them")
    chart = Chart("all of them")
    assert re.findall(r"--area:([^\"]*)\"", chart.html) == ["1/1/span 1/span 1", "1/2/span 1/span 1", "2/1/span 1/span 1", "2/2/span 1/span 1"]
    assert "--cols:minmax(0,3fr) minmax(0,1fr)" in chart.html
    assert re.findall(r'class="ch-t">([^<]*)', chart.html) == ["part 0", "part 1", "part 2", "part 3"]  # the heading is there already
    assert all(chart.ticks("x", cell) for cell in range(4))  # also where matplotlib leaves them out


def test_titles_are_not_repeated():
    plt.figure()
    plt.plot([1, 2])
    plt.title("loss")
    assert "ch-t" not in Chart("loss").html
    assert 'class="ch-t">loss<' in Chart("Plot 1").html


def test_a_square_plot_stays_square():
    plt.figure()
    plt.plot([0, 1], [0, 1])
    plt.gca().set_aspect("equal")
    assert float(re.search(r"aspect-ratio:([\d.]+)", Chart().html).group(1)) == pytest.approx(1, abs=.02)


def test_dates_are_those_on_the_wall():
    zone = dt.timezone(dt.timedelta(hours=5, minutes=30))
    noon = dt.datetime(2026, 7, 1, 12, tzinfo=zone)
    plt.figure()
    plt.plot([noon, noon + dt.timedelta(hours=1), noon + dt.timedelta(hours=2)], [1, 2, 3])
    plt.gca().xaxis_date(tz=zone)
    chart = Chart()
    assert chart.data[0]["x"]["k"] == "time"
    assert dt.datetime.fromtimestamp(chart.values()[0][0], dt.timezone.utc).strftime("%H:%M") == "12:00"


def test_pandas_plots():
    pd = pytest.importorskip("pandas")
    days = pd.date_range("2026-01-01", periods=60)
    pd.DataFrame({"visits": np.arange(60.0), "orders": np.arange(60.0) / 2}, index=days).plot()
    chart = Chart()
    assert chart.legend() == ["visits", "orders"] and chart.data[0]["x"]["k"] == "time"
    assert dt.datetime.fromtimestamp(chart.values(1)[31][0], dt.timezone.utc).date() == dt.date(2026, 2, 1)
    assert chart.values(1)[31][1] == 15.5
    pd.DataFrame({"a": [1, 2], "b": [2, 3]}, index=["x", "y"]).plot.bar()
    chart = Chart()
    assert [chart.values(0), chart.values(1)] == [[("x", 1), ("y", 2)], [("x", 2), ("y", 3)]]


def test_labels_are_text_not_markup():
    nasty = """<script>alert('&amp;"1"')</script>"""
    plt.figure()
    plt.plot([1, 2], label=nasty)
    plt.plot([2, 1], label="x")
    plt.title(nasty)
    plt.xlabel(nasty)
    plt.ylabel("price in $")
    chart = Chart()
    assert "<script" not in chart.html and chart.series[0]["n"] == nasty and chart.data[0]["x"]["n"] == nasty
    assert "price in $" in chart.html


def test_simple_formulas():
    plt.figure()
    plt.plot([1, 2])
    plt.xlabel(r"$x^2$ in $\mu m_{0}$")
    chart = Chart()
    assert "x<sup>2</sup> in μ m<sub>0</sub>" in chart.html and chart.data[0]["x"]["n"] == "x2 in μ m0"


def test_numbers_are_exact_enough():
    assert charts._numbers([123456789, 2.5, float("nan")]) == [123456789, 2.5, None]
    assert charts._numbers([1767225600.25, 1767225601.5]) == [1767225600.25, 1767225601.5]
    assert charts._numbers([.1 + .2, 1e-12]) == [.3, 1e-12]


def quiver():
    plt.plot([0, 1])
    plt.quiver([0], [0], [1], [1])


def gantt():
    plt.barh(["a", "b"], [dt.timedelta(days=2), dt.timedelta(days=3)], left=[dt.datetime(2026, 1, 1), dt.datetime(2026, 1, 2)])
    plt.gca().xaxis.set_major_formatter(dates.DateFormatter("%d"))


def twin_axes():
    plt.plot([1, 2])
    plt.twinx().plot([20, 10])


def inset():
    plt.plot([1, 2])
    plt.gca().inset_axes([.5, .5, .4, .4]).plot([2, 1])


def outlines():
    plt.bar([1, 2], [3, 4], facecolor="none", edgecolor="black")


def stairs():
    plt.plot([0, 4], [0, 4])
    plt.hist([1, 2, 2, 3], histtype="step")


def table():
    plt.plot([1, 2])
    plt.table([["1", "2"]])


PICTURES = {
    "box plot": lambda: plt.boxplot([[1, 2, 3], [2, 3, 9]]),
    "violins": lambda: plt.violinplot([[1, 2, 3], [2, 3, 9]]),
    "heat map": lambda: plt.imshow([[1, 2], [3, 4]]),
    "heat map with its scale": lambda: (plt.imshow([[1, 2], [3, 4]]), plt.colorbar()),
    "pie": lambda: plt.pie([1, 2, 3]),
    "contours": lambda: plt.contour(np.outer(np.arange(5), np.arange(5))),
    "filled contours": lambda: plt.contourf(np.outer(np.arange(5), np.arange(5))),
    "hexagons": lambda: plt.hexbin(np.arange(9), np.arange(9), gridsize=4),
    "colours for values": lambda: plt.scatter([1, 2, 3], [1, 2, 3], c=[1, 2, 3]),
    "polar": lambda: plt.polar([1, 2], [1, 2]),
    "three dimensions": lambda: plt.gcf().add_subplot(projection="3d").plot([1, 2], [1, 2], [1, 2]),
    "arrow": lambda: (plt.plot([1, 2]), plt.annotate("here", (0, 1), (.5, 1.5), arrowprops={})),
    "formula": lambda: (plt.plot([1, 2], label=r"$\frac{a}{b}$"), plt.legend()),
    "text in the figure": lambda: (plt.plot([1, 2]), plt.figtext(.5, .01, "source: us")),
    "hidden axes": lambda: (plt.plot([1, 2]), plt.axis("off")),
    "too many lines": lambda: plt.plot(np.arange(60).reshape(2, 30)),
    "nothing": lambda: plt.axes(),
    "arrows": quiver, "timetable": gantt, "twin axes": twin_axes, "inset": inset, "outlines": outlines, "stairs": stairs, "table": table,
}


@pytest.mark.parametrize("name", PICTURES)
def test_whatever_a_chart_cannot_show_stays_a_picture(name):
    plt.figure()
    PICTURES[name]()
    rep = HTMLReporter(run_info=False, autosave=False)
    rep.plot(title=name)
    assert rep.entries[-1]["chart"] is None
    page = rep.generate_html()
    assert '<img class="plot-image" src="data:image/png;base64,' in page and "data-chart" not in body(page)


def test_a_chart_replaces_the_picture_in_the_page():
    rep = HTMLReporter(run_info=False, autosave=False)
    plt.figure()
    plt.plot([1, 2], label="a")
    rep.plot(title="mine")
    page = rep.generate_html()
    assert_well_formed(page)
    assert "data-chart" in body(page) and "<img" not in body(page) and "Drag to zoom" in page
    assert rep.entries[-1]["data"]  # the picture is still there for programs
    empty = HTMLReporter(run_info=False, autosave=False)
    assert "Drag to zoom" not in empty.generate_html()  # no charts, no script for them


def test_pictures_instead_of_charts():
    rep = HTMLReporter(run_info=False, autosave=False, interactive_plots=False)
    plt.figure()
    plt.plot([1, 2])
    rep.plot(title="mine")
    page = rep.generate_html()
    assert "<img" in body(page) and "data-chart" not in body(page)


def test_from_the_command_line(run_py, tmp_path):
    script = """
        import matplotlib.pyplot as plt
        plt.plot([1, 2])
        plt.show()
    """
    for options, wanted in ((["-o", "a.html"], "data-chart"), (["-o", "a.html", "--picture-plots"], "<img")):
        proc = run_py(script, cli=options)
        assert proc.returncode == 0, proc.stderr
        page = body((tmp_path / "a.html").read_text(encoding="utf-8"))
        assert wanted in page and ("data-chart" in page) != ("<img" in page)
        assert "cannot be shown" not in page  # the plot is in the report, so there is nothing to warn about
        assert "capture.py" not in proc.stderr  # on screen, the warning points at the script


def test_unfinished_copy_has_the_chart(tmp_path):
    rep = HTMLReporter(run_info=False, filename=str(tmp_path / "r.html"), partial=True)
    rep.start()
    plt.figure()
    plt.plot([1, 2])
    rep.plot(title="so far")
    page = (tmp_path / "r.partial.html").read_text(encoding="utf-8")
    rep.stop()
    assert "data-chart" in page and "Drag to zoom" in page


def test_the_figure_is_left_as_it_was():
    fig, ax = plt.subplots()
    ax.semilogy([1, 2, 3], [1, 10, 100], label="a")
    ax.bar([1, 2], [3, 4])
    ax.set_xticks([1, 2], ["one", "two"])
    fig.canvas.draw()
    before = np.asarray(fig.canvas.buffer_rgba()).copy()
    assert charts.from_figure(fig) is not None
    fig.canvas.draw()
    assert (np.asarray(fig.canvas.buffer_rgba()) == before).all()


def test_nothing_ever_breaks_the_program(monkeypatch):
    assert charts.from_figure(object()) is None and charts.from_figure(None) is None
    fig, ax = plt.subplots()
    ax.plot([1, 2])
    monkeypatch.setattr(ax, "get_children", lambda: 1 / 0)
    assert charts.from_figure(fig) is None


def test_our_own_warnings_stay_out_of_the_report(monkeypatch):
    in_other_thread = []

    def noisy(fig, title):
        warnings.warn("from the inside")
        thread = threading.Thread(target=lambda: (warnings.warn("from the program"), in_other_thread.append(True)))
        thread.start()
        thread.join()

    monkeypatch.setattr(charts, "from_figure", noisy)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        rep = HTMLReporter(run_info=False, autosave=False)
        rep.start()
        plt.figure()
        plt.plot([1, 2])
        rep.plot()
        warnings.warn("afterwards")
        rep.stop()
    page = body(rep.generate_html())
    assert in_other_thread and "from the program" in page and "afterwards" in page and "from the inside" not in page
    assert not getattr(capture._tls, "no_warnings", False)
