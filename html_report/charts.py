"""Matplotlib figures as charts that the report draws itself, so that readers can explore them.

Matplotlib keeps the last word on where things go: positions come from its own transforms and labels
from its own ticks, so every scale it knows (logarithms, dates, names) comes out right. A figure is
converted only when everything in it is understood. Any other figure is shown as a picture.

The charts are plain HTML and SVG and need no script to be read. Positions in them run from 0 to 1000,
from left to right and from bottom to top. ``assets/charts.js`` adds values under the pointer, zoom,
switching series on and off, and the numbers as a table.
"""
from __future__ import annotations

import html
import json
import math
import re
import sys
from datetime import timezone
from typing import Any, Dict, List, Optional, Tuple

from .render import esc

_MAX_POINTS = 1500  # per line; a longer one is thinned out in a way that is hard to see
_MAX_TOTAL = 8000  # for all the lines of a chart together
_MAX_DOTS = 3000
_MAX_BARS = 400
_MAX_SERIES = 20
_NOTHING = ("None", "none", " ", "", None)  # how matplotlib spells "no line" and "no marker"
_DASHES = {"--": "7 4", "-.": "7 3 2 3", ":": "2 3"}
_SYMBOLS = dict(zip(
    "alpha beta gamma delta epsilon theta lambda mu pi rho sigma tau phi chi omega Delta Sigma Omega times cdot pm".split(),
    "αβγδεθλμπρστφχωΔΣΩ×·±"))


class _Picture(Exception):
    """Raised for anything that only a picture can show."""


class _Series:
    """One line, set of bars or group of dots."""

    def __init__(self, name: str, hex: str, style: str, fade: str, x: List[Any], y: List[Any], at: Any, *,
                 svg: str = "", bars: str = "", swatch: str = "line", nearest: bool = False, in_path: bool = False):
        self.name = name
        self.hex = hex  # its colour in matplotlib
        self.style = style  # its colour here, as CSS
        self.fade = fade  # the CSS of its transparency
        self.x, self.y = x, y
        self.at = at  # the positions of its points
        self.svg, self.bars = svg, bars
        self.swatch = swatch  # its sign in the legend
        self.nearest = nearest  # look for the nearest point, not for the nearest x
        self.in_path = in_path  # the script can read the positions from the line itself


def from_figure(fig: Any, title: str = "") -> Optional[str]:
    """*fig* as the HTML of a chart, or None if it has to be a picture. The *title* is shown already."""
    try:
        return _figure(getattr(fig, "figure", None) or fig, title)
    except Exception:  # also if a version of matplotlib works differently from what we know
        return None


def _figure(fig, title: str) -> str:
    import numpy
    from matplotlib import rcParams

    around = [getattr(fig, name, None) for name in ("_suptitle", "_supylabel", "_supxlabel")]
    others = [*fig.images, *fig.lines, *fig.patches, *fig.artists, *getattr(fig, "subfigs", ())]
    others += [text for text in fig.texts if text.get_text() and not any(text is known for known in around)]
    axes = [ax for ax in fig.axes if ax.get_visible()]
    if others or rcParams["text.usetex"] or not 0 < len(axes) <= 16:
        raise _Picture("something outside the axes")
    cells, columns = _layout(axes)
    with numpy.errstate(all="ignore"):
        parts = [_Axes(ax) for ax in axes]
    for legend in fig.legends:
        if not {text.get_text() for text in legend.get_texts()} <= {name for part in parts for name in part.named}:
            raise _Picture("a legend for something else")
        for part in parts:
            part.with_legend = bool(part.named)
    heading, y_label, x_label = (text.get_text() if text is not None else "" for text in around)
    shown = {heading, title} if len(parts) == 1 else {heading}
    width = max(560, round(fig.get_size_inches()[0] * 132))
    out = [f'<p class="ch-t">{_label(heading)}</p>'] if heading and heading != title else []
    out += [f'<p class="yl">{_label(y_label)}</p>'] if y_label else []
    above = len(out)
    for part, (row, column, rows, across) in zip(parts, cells):
        room = min(900, width) * sum(columns[column - 1:column - 1 + across]) / sum(columns) - 60
        out.append(part.html(f"{above + row}/{column}/span {rows}/span {across}", room, shown))
    out += [f'<p class="xl">{_label(x_label)}</p>'] if x_label else []
    grid = " ".join(f"minmax(0,{share:.4g}fr)" for share in columns)
    return (f'<div class="charts" style="max-width:{width}px"><div class="ch-g" style="--cols:{grid}">'
            f'{"".join(out)}</div></div>')


def _layout(axes) -> Tuple[List[Tuple[int, int, int, int]], List[float]]:
    """Where the subplots go (row, column, and how many of each they cover), and the shares of the columns."""
    boxes = [ax.get_position() for ax in axes]
    for i, a in enumerate(boxes):
        for b in boxes[:i]:
            if min(a.x1, b.x1) - max(a.x0, b.x0) > 1e-3 and min(a.y1, b.y1) - max(a.y0, b.y0) > 1e-3:
                raise _Picture("axes on top of each other")  # twin axes, insets
    if len(axes) == 1:
        return [(1, 1, 1, 1)], [1.0]
    specs = [ax.get_subplotspec() for ax in axes]
    if None in specs or len({id(spec.get_gridspec()) for spec in specs}) > 1:
        raise _Picture("axes that don't form a grid")
    cells = [(s.rowspan.start + 1, s.colspan.start + 1, len(s.rowspan), len(s.colspan)) for s in specs]
    return cells, [float(share) for share in specs[0].get_gridspec().get_width_ratios()]


class _Axes:
    """One set of axes and everything in it."""

    def __init__(self, ax):
        import numpy
        from matplotlib import colors, rcParamsDefault

        if ax.name != "rectilinear" or not ax.axison:
            raise _Picture("special axes")
        self.ax, self.np, self.hex, self.rgba = ax, numpy, colors.to_hex, colors.to_rgba
        self.automatic = [colors.to_hex(c) for c in rcParamsDefault["axes.prop_cycle"].by_key()["color"]]
        self.fills = 0  # how many of those colours went to bars, dots and areas
        self.on_dark = sum(colors.to_rgb(ax.get_facecolor())) < 1.5
        self.styles: Dict[str, str] = {}
        self.series: List[_Series] = []
        self.marks: List[Tuple[str, str, str]] = []  # the legend's other entries: colour, sign, name
        self.shapes: List[Tuple[Optional[str], str]] = []  # SVG that goes with the series of this colour
        self.areas: List[Tuple[str, Any, str]] = []  # their colour, the positions of their corners, and their name
        self.back: List[str] = []  # HTML below the series
        self.front: List[str] = []  # HTML above them
        self.fixed: List[str] = []  # HTML that stays where it is when the reader zooms in
        self.thinned: Optional[Tuple[int, int]] = None
        self.sideways = False  # bars that grow to the right
        self.attached = False  # labels or error bars that belong to a place in the chart
        self.scale, self.unit = {"x": 1.0, "y": 1.0}, {"x": "", "y": ""}
        self.kinds = {which: self._kind(which) for which in "xy"}
        self.legend = self._read_legend()
        self._read()
        self._name_series()

    # -- positions and labels ------------------------------------------------------

    def _place(self, points, transform=None):
        """Points as positions from 0 to 1000. Without a *transform*, they are in pixels."""
        points = self.np.asarray(points if transform is None else transform.transform(points), dtype=float)
        box = self.ax.bbox
        return self.np.clip((points - [box.x0, box.y0]) / [box.width, box.height] * 1000, -20000, 21000)  # NaN stays NaN

    def _at(self, which: str, value: float) -> float:
        if which == "x":
            return float(self._place([(value, 0)], self.ax.get_xaxis_transform())[0][0])
        return float(self._place([(0, value)], self.ax.get_yaxis_transform())[0][1])

    def _ticks(self, which: str) -> List[Tuple[float, str]]:
        axis, i = getattr(self.ax, which + "axis"), "xy".index(which)
        found = [(label.get_position()[i], label.get_text()) for label in axis.get_ticklabels(which="both")]
        if not any(text for _, text in found):  # maybe left out because subplots share them
            values = axis.get_majorticklocs()
            found = list(zip(values, axis.get_major_formatter().format_ticks(values)))
        ticks = {self._at(which, value): re.sub(r"^\n+", "\n", text) for value, text in found if text}
        return sorted((position, text) for position, text in ticks.items() if -2 <= position <= 1002)

    def _kind(self, which: str):
        """What the values on an axis are ("num", "time" or "text"), and a function that writes them for the reader."""
        from matplotlib import category, ticker

        axis = getattr(self.ax, which + "axis")
        formatter, dates = axis.get_major_formatter(), sys.modules.get("matplotlib.dates")
        if dates and (isinstance(axis.get_major_locator(), dates.DateLocator) or isinstance(
                formatter, (dates.DateFormatter, dates.AutoDateFormatter, dates.ConciseDateFormatter))):
            zone = getattr(formatter, "tz", None) or getattr(formatter, "_tz", None)
            if str(zone) not in ("None", "UTC"):  # what the clocks there show
                return "time", lambda values: _numbers([
                    dates.num2date(value, zone).replace(tzinfo=timezone.utc).timestamp() for value in values])
            start = float(self.np.datetime64(dates.get_epoch(), "s").astype(float))
            return "time", lambda values: _numbers(self.np.round(self.np.asarray(values, dtype=float) * 86400, 3) + start)
        if type(formatter).__module__.startswith("pandas.") and hasattr(formatter, "freq"):
            period = sys.modules["pandas"].Period
            return "time", lambda values: _numbers([
                period(ordinal=int(round(value)), freq=formatter.freq).start_time.timestamp() for value in values])
        if isinstance(formatter, category.StrCategoryFormatter):
            return "text", lambda values: list(formatter.format_ticks(values))
        if isinstance(formatter, ticker.PercentFormatter):
            self.scale[which], self.unit[which] = 100 / formatter.xmax, formatter.symbol or ""
            return "num", lambda values: _numbers([value * self.scale[which] for value in values])
        if not isinstance(formatter, (ticker.FixedFormatter, ticker.FuncFormatter)):
            return "num", _numbers
        names = {round(position, 1): text for position, text in self._ticks(which)}
        by_hand = isinstance(formatter, ticker.FixedFormatter) or isinstance(axis.get_major_locator(), ticker.FixedLocator)
        same = all(abs(self._at(which, _value(text)) - position) < 1 for position, text in names.items())

        def write(values):
            found = [names.get(round(self._at(which, value), 1)) for value in values]
            return found if None not in found else _numbers(values)
        return "text" if by_hand and not same else "num", write

    # -- colours ---------------------------------------------------------------------

    def _colour(self, spec: Any, line: bool = False) -> str:
        """The CSS of a colour. Those matplotlib picks itself become the report's own, others stay."""
        name, colour = spec if isinstance(spec, str) else "", self.hex(spec)
        if colour in self.styles and not line:
            return self.styles[colour]  # belongs with the line in that colour
        slot = self.automatic.index(colour) if colour in self.automatic else -1
        if line:
            automatic = not name.startswith("tab:")
        else:  # only the order can tell whether bars got their colour from matplotlib
            automatic = slot == self.fills % len(self.automatic)
            self.fills += automatic
        if automatic and 0 <= slot < 8:
            style = f"--c:var(--s{slot + 1})"
        else:
            light, dark = _readable(colour, self.on_dark)
            style = f"--c:{light}" + (f";--k:{dark}" if dark != light else "")
        self.styles.setdefault(colour, style)
        return style

    def _line_colour(self, line) -> Any:
        if line.get_linestyle() not in _NOTHING and line.get_linewidth() > 0:
            return line.get_color()
        markers = (line.get_markerfacecolor(), line.get_markeredgecolor())
        return next((colour for colour in markers if self.rgba(colour)[3]), line.get_color())

    def _fill_colour(self, artist) -> Any:
        for get in (artist.get_facecolor, artist.get_edgecolor):
            colours = self.np.atleast_2d(self.np.asarray(get(), dtype=float))
            if colours.size and colours[0][3] > 0:
                return tuple(colours[0])
        raise _Picture("something without a colour")

    def _read_legend(self) -> List[Tuple[str, str]]:
        """The legend's entries as (colour, name)."""
        legend = self.ax.get_legend()
        if legend is None or not legend.get_visible():
            return []
        handles = getattr(legend, "legend_handles", None) or getattr(legend, "legendHandles", None) or ()
        return [(self.hex((self._line_colour if hasattr(handle, "get_markerfacecolor") else self._fill_colour)(handle)),
                 text.get_text()) for handle, text in zip(handles, legend.get_texts())]

    # -- what is in the axes ---------------------------------------------------------

    def _read(self) -> None:
        from matplotlib.axis import Axis
        from matplotlib.collections import LineCollection, PathCollection, PolyCollection
        from matplotlib.container import BarContainer, ErrorbarContainer, StemContainer
        from matplotlib.legend import Legend
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch
        from matplotlib.spines import Spine
        from matplotlib.text import Text

        ax, present = self.ax, {id(a) for a in self.ax.get_children() if a.get_visible()}
        titles = [ax.title, getattr(ax, "_left_title", None), getattr(ax, "_right_title", None)]
        ours = [a for a in ax.get_children() if a.get_visible() and a is not ax.patch and not any(a is t for t in titles)
                and not isinstance(a, (Spine, Axis, Legend)) and not (isinstance(a, Text) and not a.get_text())]
        errors = [c for c in ax.containers if isinstance(c, ErrorbarContainer)]
        stems = [c for c in ax.containers if isinstance(c, StemContainer)]
        self.names = {id(c.lines[0]): c.get_label() for c in errors if c.lines[0] is not None}
        self.names.update({id(c.markerline): c.get_label() for c in stems})
        self.baselines = {id(c.baseline) for c in stems}
        groups = [(c, [patch for patch in c.patches if id(patch) in present]) for c in ax.containers if isinstance(c, BarContainer)]
        groups = [(c, patches) for c, patches in groups if patches]  # seaborn removes some bars again
        done = {id(cap) for c in errors for cap in c.lines[1]} | {id(patch) for _, patches in groups for patch in patches}
        long = sum(isinstance(a, Line2D) and len(a.get_xdata()) > _MAX_TOTAL // _MAX_SERIES for a in ours)
        self.limit = min(_MAX_POINTS, _MAX_TOTAL // max(1, long))
        readers = ((Line2D, self._line), (PathCollection, self._dots), (PolyCollection, self._area),
                   (LineCollection, self._segments), (Text, self._text), (Patch, self._band))
        # Lines first: areas and dots in the same colour belong to them.
        for a in sorted(ours, key=lambda a: not isinstance(a, Line2D)):
            if id(a) not in done:
                read = next((read for kind, read in readers if isinstance(a, kind)), None)
                if read is None:
                    raise _Picture(type(a).__name__)
                read(a)
        if groups:
            self._bars(groups)
        self._unstack()
        if not 0 < len(self.series) <= _MAX_SERIES or not any(len(s.at) for s in self.series):
            raise _Picture("nothing to explore, or too much")

    def _line(self, line) -> None:
        np, ax = self.np, self.ax
        data, transform = np.asarray(line.get_xydata(), dtype=float), line.get_transform()
        drawn = line.get_linestyle() not in _NOTHING and line.get_linewidth() > 0
        dotted = line.get_marker() not in _NOTHING
        if not len(data) or not (drawn or dotted):
            return
        placed = self._place(data, transform)
        colour = self._line_colour(line)
        style = self._colour(colour, line=True)
        dash = f' stroke-dasharray="{_DASHES[line.get_linestyle()]}"' if line.get_linestyle() in _DASHES else ""
        width = f' stroke-width="{max(1.0, min(6.0, line.get_linewidth() * 4 / 3)):.3g}"'
        name = self.names.get(id(line)) or line.get_label()
        across = placed[:, 0][np.isfinite(placed[:, 0])]
        upright = drawn and not dotted and len(across) > 1 and np.ptp(across) < 1e-6
        if transform != ax.transData or upright or id(line) in self.baselines:  # axhline() and the like: no values to read
            if not drawn or (len(data) != 2 and not upright):
                raise _Picture("a line that isn't data")
            self.attached = self.attached or transform == ax.transData
            self.shapes.append((None, f'<path class="ref" style="{style}" d="{_path(placed)}"{width}{dash}/>'))
            if not _unnamed(name):
                self.marks.append((style, "line dash" if dash else "line", str(name)))
            return
        steps = np.diff(across)
        ordered = bool((steps >= -1e-9).all() or (steps <= 1e-9).all())
        if not ordered and len(data) <= 5 and _unnamed(name):
            raise _Picture("a drawing")  # the boxes of a box plot
        total = len(data)
        if total > (self.limit if drawn else _MAX_DOTS):
            if not (drawn and ordered):
                raise _Picture("too many points")
            keep = _thin(np, placed, self.limit)
            data, placed = data[keep], placed[keep]
            self.thinned = (len(keep), total)
            dotted = False
        svg, stairs = "", line.get_drawstyle() != "default"
        if stairs:  # a step can end at a gap, so the x of every point is needed
            across = self._place([(x, ax.get_ylim()[0]) for x in data[:, 0]], transform)[:, 0]
            corners = _stairs(np, np.column_stack([across, placed[:, 1]]), line.get_drawstyle())
            svg = f'<path d="{_path(corners)}"{width}{dash}/>'
        elif drawn:
            svg = f'<path class="pt" d="{_path(placed)}"{width}{dash}/>'
        if dotted:
            size = max(5.0, min(14.0, line.get_markersize() * 4 / 3))
            svg += _dot_paths(placed, size if total <= 80 else min(size, 5.0))
        self._add(name, colour, style, data[:, 0], data[:, 1], placed, alpha=line.get_alpha(), svg=svg,
                  swatch="dot" if not drawn else "line dash" if dash else "line", nearest=not (drawn and ordered),
                  in_path=drawn and not stairs)

    def _dots(self, dots) -> None:
        np = self.np
        offsets = np.ma.filled(np.ma.asarray(dots.get_offsets(), dtype=float), np.nan)
        if not len(offsets):  # seaborn adds some for its legend
            return
        faces = dots.get_facecolors() if len(dots.get_facecolors()) else dots.get_edgecolors()
        if (dots.get_offset_transform() != self.ax.transData or not 0 < len(offsets) <= _MAX_DOTS or not len(faces)
                or np.ptp(faces[:, 3])):
            raise _Picture("dots that can't be placed, or of different strengths")
        placed = self._place(offsets, self.ax.transData)
        sizes = np.resize(np.sqrt(dots.get_sizes()) * 4 / 3, len(offsets)).round().clip(5)
        if sizes.max() > 120:
            raise _Picture("very large dots")
        shades = [self.hex(face) for face in faces]
        shades = shades if len(shades) == len(offsets) else shades[:1] * len(offsets)
        names = {shades[0]: dots.get_label()}
        if len(set(shades)) > 1:  # groups by colour, if a legend says what the colours mean
            names = dict(reversed(self.legend))
            if not set(shades) <= set(names):
                raise _Picture("colours without a meaning we know")
        for shade in dict.fromkeys(shades):
            mine = np.array([s == shade for s in shades]) & np.isfinite(placed).all(axis=1)
            order = np.flatnonzero(mine)[np.argsort(-sizes[mine], kind="stable")]  # small dots on top of large ones
            svg = "".join(_dot_paths(placed[order[sizes[order] == size]], size) for size in dict.fromkeys(sizes[order].tolist()))
            self._add(names[shade], shade, self._colour(shade), offsets[order, 0], offsets[order, 1], placed[order],
                      alpha=float(faces[0][3]), svg=svg, swatch="dot", nearest=True)

    def _bars(self, groups) -> None:
        np, ax = self.np, self.ax
        directions = {getattr(group, "orientation", None) or "vertical" for group, _ in groups}
        if len(directions) > 1 or sum(len(patches) for _, patches in groups) > _MAX_BARS:
            raise _Picture("too many bars, or in both directions")
        self.sideways = directions == {"horizontal"}
        if self.sideways and self.series:
            raise _Picture("bars to the right, and something else")
        along, up = ("y", "x") if self.sideways else ("x", "y")
        if self.kinds[up][0] != "num":
            raise _Picture("bars between dates, or names")
        i = "xy".index(along)  # the direction in which the bars follow each other
        kind, write = self.kinds[along]
        flipped = getattr(ax, f"{up}axis_inverted")()
        read, touching = [], False
        for group, patches in groups:
            rects = [p for p in patches if math.isfinite(p.get_height()) and math.isfinite(p.get_width())]
            if any(p.get_angle() or p.get_data_transform() != ax.transData or not p.get_facecolor()[3] for p in rects):
                raise _Picture("bars at an angle, or only outlines")
            corners = np.array([(p.get_x(), p.get_y(), p.get_x() + p.get_width(), p.get_y() + p.get_height()) for p in rects])
            boxes = np.nan_to_num(self._place(corners.reshape(-1, 2), ax.transData)).reshape(-1, 2, 2)
            edges = np.sort(corners.reshape(-1, 2, 2)[:, :, i], axis=1)  # where every bar starts and ends
            edges_in_order = edges[np.argsort(edges[:, 0], kind="stable")]
            histogram = len(edges) > 1 and np.allclose(edges_in_order[1:, 0], edges_in_order[:-1, 1])
            touching = touching or histogram
            labels = write(edges.mean(axis=1))
            if histogram and kind == "num":  # what a bar counts
                labels = _ranges(edges.tolist())
            values = np.array([p.get_width() if self.sideways else p.get_height() for p in rects], dtype=float)
            read.append((group, rects, labels, values, np.sort(boxes, axis=1).clip(0, 1000)))

        # Every bar belongs to the name closest to it, if it has one. Very wide bars are made thinner,
        # unless they are meant to touch, or it would part them from their error bars and labels.
        ticks = self._ticks(along) if kind == "text" else []
        places = np.array([position for position, _ in ticks])
        middles = [boxes[:, :, i].mean(axis=1) for *_, boxes in read]
        homes = []
        for centres in middles:
            nearest = [int(np.abs(places - centre).argmin()) if ticks else -1 for centre in centres]
            near = [n >= 0 and abs(places[n] - centre) <= 500 / len(ticks) for n, centre in zip(nearest, centres)]
            homes.append([ticks[n] if ok else (float(centre), None) for n, ok, centre in zip(nearest, near, centres)])
        centred = all(abs(home[0] - centre) < 1 for c, h in zip(middles, homes) for centre, home in zip(c, h))
        in_line = bool(ticks) or len({round(centre) for c in middles for centre in c}) == max(map(len, middles))
        widest = max(float(np.ptp(boxes[:, :, i], axis=1).max()) for *_, boxes in read)
        shrink = min(1.0, 56 / max(widest, 1e-9)) if in_line and not touching and (centred or not self.attached) else 1.0
        bases = {(round(float(box[:, i].mean())), round(float(box[0][1 - i])))
                 for *_, boxes in read for box in boxes if box[1][1 - i] - box[0][1 - i] > 1}

        for (group, rects, labels, values, boxes), centres, home in zip(read, middles, homes):
            shades = [self.hex(p.get_facecolor()) for p in rects]
            style, points, drawn = self._colour(shades[0]), [], []
            for n, (shade, box, value, (place, label)) in enumerate(zip(shades, boxes, values, home)):
                (low, high), (base, top) = (place + (box[:, i] - place) * shrink).tolist(), box[:, 1 - i].tolist()
                labels[n] = labels[n] if label is None else label
                down = (value < 0) != flipped
                points.append((base if down else top, place) if self.sideways else (place, base if down else top))
                covered = top - base > 1 and (round(float(centres[n])), round(top)) in bases  # another bar goes on from here
                where = (base, top - base, low, high - low) if self.sideways else (low, high - low, base, top - base)
                look = "b" + (" neg" if down else "") + (" mid" if covered else "") + (" packed" if touching and len(rects) > 120 else "")
                drawn.append('<i class="{}" style="left:{}%;width:{}%;bottom:{}%;height:{}%{}"></i>'.format(
                    look, *(_n(value / 10) for value in where), f";{self._colour(shade)}" if shade != shades[0] else ""))
            self._add(group.get_label(), shades[0], style, labels, values, np.array(points), alpha=rects[0].get_facecolor()[3],
                      write=self.kinds[up][1], bars="".join(drawn), swatch="sq")

    def _area(self, area) -> None:
        ax, faces, paths = self.ax, area.get_facecolors(), [path.vertices for path in area.get_paths() if len(path.vertices)]
        if (len(faces) != 1 or not faces[0][3] or self.np.any(area.get_offsets()) or not 0 < sum(map(len, paths)) <= 6000
                or area.get_transform() not in (ax.transData, ax.get_xaxis_transform(), ax.get_yaxis_transform())):
            raise _Picture("an outline, or a very detailed area")
        style = self._colour(faces[0])
        placed = [self._place(points, area.get_transform()) for points in paths]
        self.areas.append((style, self.np.concatenate(placed), str(area.get_label())))
        path = "".join(_path(points) + "Z" for points in placed)
        self.shapes.append((style, f'<path class="area" style="{style};--o:{min(faces[0][3], .8):.2g}" d="{path}"/>'))
        if not _unnamed(area.get_label()):
            self.marks.append((style, "sq", str(area.get_label())))

    def _segments(self, segments) -> None:
        lines, colours = segments.get_segments(), segments.get_colors()
        if len(lines) > 500 or len({self.hex(c) for c in colours}) != 1 or self.np.any(segments.get_offsets()):
            raise _Picture("many or colourful segments")
        self.attached, style = True, self._colour(colours[0])
        path = "".join(_path(self._place(line, segments.get_transform())) for line in lines if len(line))
        self.shapes.append((style, f'<path class="seg" style="{style}" d="{path}"/>'))

    def _band(self, patch) -> None:
        """axvspan() and axhspan(): a stretch of the background."""
        from matplotlib.patches import Polygon, Rectangle

        corners = self._place(patch.get_path().vertices, patch.get_transform())
        (left, low), (right, high) = corners.min(axis=0), corners.max(axis=0)
        straight = all(abs(a[0] - b[0]) < .1 or abs(a[1] - b[1]) < .1 for a, b in zip(corners, corners[1:]))
        whole = (left < 1 and right > 999) or (low < 1 and high > 999)
        face = patch.get_facecolor()
        if not isinstance(patch, (Polygon, Rectangle)) or len(corners) > 6 or not (straight and whole and face[3]):
            raise _Picture(type(patch).__name__)
        style = self._colour(face)
        left, right, low, high = (min(1000.0, max(0.0, float(v))) for v in (left, right, low, high))
        self.back.append(f'<i class="band" style="{style};left:{_n(left / 10)}%;width:{_n((right - left) / 10)}%;'
                         f'bottom:{_n(low / 10)}%;height:{_n((high - low) / 10)}%;opacity:{min(face[3], .35):.2g}"></i>')
        if not _unnamed(patch.get_label()):
            self.marks.append((style, "sq", str(patch.get_label())))

    def _text(self, text) -> None:
        if getattr(text, "arrow_patch", None) is not None:
            raise _Picture("an arrow")
        (left, low), (right, high) = self._place(text.get_window_extent().get_points())
        x, y = (left + right) / 2, (low + high) / 2
        if not (0 <= x <= 1000 and -20 <= y <= 1040):
            raise _Picture("text beside the plot")
        fixed = text.get_transform() == self.ax.transAxes
        self.attached = self.attached or not fixed
        turn = f";--turn:{-text.get_rotation():.0f}deg" if text.get_rotation() else ""
        (self.fixed if fixed else self.front).append(
            f'<b class="tx" style="left:{_n(x / 10)}%;bottom:{_n(y / 10)}%{turn}">{_label(text.get_text())}</b>')

    # -- series ------------------------------------------------------------------------

    def _add(self, name: Any, colour: Any, style: str, xs, ys, placed, alpha: Optional[float] = None, write=None, **more) -> None:
        good, alpha = self.np.isfinite(placed).all(axis=1), self.rgba(colour, alpha)[3]
        xs = [x for x, ok in zip(xs, good) if ok] if isinstance(xs, list) else self.kinds["x"][1](xs[good])
        self.series.append(_Series(
            "" if _unnamed(name) else str(name), self.hex(colour), style, f"opacity:{alpha:.2g}" if alpha < 1 else "",
            xs, (write or self.kinds["y"][1])(ys[good]), placed[good], **more))

    def _unstack(self) -> None:
        """Stacked areas, as pandas draws them: the lines are at the sums, but readers want to know each one's own part."""
        np, own = self.np, {}
        for style, corners, name in self.areas:
            for n, top in enumerate(self.series):
                if top.style != style or top.bars or not len(top.at) or self.kinds["y"][0] != "num":
                    continue
                column = [corners[np.abs(corners[:, 0] - x) < .1, 1] for x in top.at[:, 0]]
                if not all(map(len, column)):
                    continue
                for far, near in ((np.min, np.max), (np.max, np.min)):  # sums of negative values grow downwards
                    foot = np.array([far(heights) for heights in column])
                    if np.allclose([near(heights) for heights in column], top.at[:, 1], atol=.2):  # the line is its edge
                        if (style, "sq", name) in self.marks and not top.name:
                            self.marks.remove((style, "sq", name))
                            top.name, top.swatch = name, "sq"
                        below = next((s for k, s in enumerate(self.series) if k != n and len(s.at) == len(foot)
                                      and np.allclose(s.at[:, 1], foot, atol=.2)), None)
                        if below:
                            own[n] = _numbers([a - b for a, b in zip(top.y, below.y)])
        for n, values in own.items():
            self.series[n].y = values

    def _name_series(self) -> None:
        known = {s.name for s in self.series} | {name for *_, name in self.marks}
        spare, texts = [entry for entry in self.legend if entry[1] not in known], {name for _, name in self.legend}
        for s in self.series:  # legend(["loss", "accuracy"]) leaves the names in the legend only
            entry = next((entry for entry in spare if entry[0] == s.hex), None)
            if entry and s.name not in texts:
                spare.remove(entry)
                s.name = entry[1]
        self.named = [s.name for s in self.series if s.name] + [name for *_, name in self.marks]
        for colour, name in self.legend:
            if name not in self.named:  # such as what the colours of single bars mean
                if colour not in self.styles:
                    raise _Picture("a legend for something else")
                self.marks.append((self.styles[colour], "sq", name))
                self.named.append(name)
        self.with_legend = len(self.named) > 1 or bool(self.legend and self.named)
        # Series in the same colour belong together, such as a histogram and its curve.
        self.together = {n: [k for k, other in enumerate(self.series) if k == n or (not other.name and other.hex == s.hex)]
                         for n, s in enumerate(self.series) if s.name}
        for n, members in self.together.items():
            for k in members:
                self.series[k].name = self.series[n].name
        unnamed, y_label = [s for s in self.series if not s.name], self.ax.get_ylabel()
        for s in unnamed if len(self.series) > 1 else ():
            s.name = y_label if y_label and len({s.hex for s in unnamed}) == 1 else f"series {self.series.index(s) + 1}"

    # -- output ----------------------------------------------------------------------------

    def html(self, area: str, room: float, shown: set) -> str:
        """The chart as one cell of the grid, about *room* pixels wide, without a title that is *shown* already."""
        ax = self.ax
        title = ax.get_title() or ax.get_title(loc="left") or ax.get_title(loc="right")
        x_ticks, y_ticks = self._ticks("x"), self._ticks("y")
        above = [f'<p class="ch-t">{_label(title)}</p>' if title and title not in shown else "", self._legend(), self._axis_label("y")]
        first, *more = [part for part in above if part] or [""]
        height = max(150, min(700, round(ax.get_position().height * ax.figure.get_size_inches()[1] * 100)))
        size, columns = f"height:{max(height, min(6000, len(y_ticks) * 16))}px", ""
        if ax.get_aspect() != "auto":  # squares stay squares
            ratio = ax.bbox.width / ax.bbox.height
            size, columns = f"aspect-ratio:{ratio:.4g}", f' style="--wide:{height * ratio:.0f}px"'
        side, across = ("left", x_ticks) if self.sideways else ("bottom", y_ticks)
        lines = "".join(f'<i style="{side}:{_n(position / 10)}%"></i>' for position, _ in across)
        longest = max((_label(text) for _, text in y_ticks), key=lambda label: len(_strip(label)), default="")
        return "".join([
            f'<div class="ch" style="--area:{area}" data-chart=\'{self._data()}\'>',
            f'<div class="ch-h">{first}</div>{"".join(more)}<div class="ch-b"{columns}>',
            f'<div class="yt"><span>{longest}</span>',
            *(f'<b style="bottom:{_n(position / 10)}%">{_label(text)}</b>' for position, text in y_ticks),
            f'</div><div class="pl{" side" if self.sideways else ""}" style="{size}" tabindex="0" role="group" ',
            f'aria-label="{esc(self._summary(title))}"><div class="gr">{lines}</div><div class="vw"><div class="ly">',
            f'{self._drawing()}</div>{"".join(self.fixed)}</div></div>{self._x_ticks(x_ticks, room)}{self._axis_label("x")}</div>',
            f'<p class="note">Drawn from {self.thinned[0]:,} of {self.thinned[1]:,} points per line.</p>' if self.thinned else "",
            "</div>"])

    def _axis_label(self, which: str) -> str:
        axis = getattr(self.ax, which + "axis")
        text, factor = axis.get_label_text(), axis.get_offset_text().get_text()  # such as 1e6
        factor = "×" + factor if factor[:1].isdigit() and self.kinds[which][0] == "num" else factor
        label = " ".join(_label(part) for part in (text, f"({factor})" if factor and text else factor) if part)
        return f'<div class="{which}l">{label}</div>' if label else ""

    def _legend(self) -> str:
        if not self.with_legend:
            return ""
        legend = self.ax.get_legend()
        heading = legend.get_title().get_text() if legend else ""
        order = {name: place for place, (_, name) in enumerate(self.legend)}
        return '<div class="ch-l">' + (f'<span class="lg-t">{_label(heading)}</span>' if heading not in _NOTHING else "") + "".join(
            f'<button type="button" class="lg" data-s="{" ".join(map(str, members))}" aria-pressed="true" '
            f'style="{self.series[n].style}"><i class="{self.series[n].swatch}"></i>'
            f'<span>{_label(self.series[n].name)}</span></button>' for n, members in sorted(
                self.together.items(), key=lambda item: order.get(self.series[item[0]].name, len(order)))) + "".join(
            f'<span class="lg" style="{style}"><i class="{swatch}"></i><span>{_label(name)}</span></span>'
            for style, swatch, name in self.marks) + "</div>"

    def _summary(self, title: str) -> str:
        what = "Bar chart" if any(s.bars for s in self.series) else "Chart"
        names = ", ".join(_plain(name) for name in self.named)
        return f"{what}{': ' + _plain(title) if title else ''}{' of ' + names if names else ''}. Use the arrow keys to read the values."

    def _x_ticks(self, ticks, room: float) -> str:
        texts, lines = [(position, _label(text)) for position, text in ticks], max((text.count("\n") + 1 for _, text in ticks), default=1)
        widest = max((len(_strip(text)) for _, text in texts), default=0)
        needed, look, style = len(texts) * (widest * 6.6 + 8), ["xt"], ""
        if lines > 1:
            style = f' style="height:{lines * 17 + 6}px"'
        elif len(texts) > 1 and (needed > room or (needed > 300 and widest > 3)):  # tilted if they don't fit, maybe only on a phone
            texts, style = texts[::math.ceil(len(texts) / 40)], f' style="--h:{min(110, round(widest * 4.4) + 18)}px"'
            look += ["tilt" if needed > room else "tilt-n"] + (["many"] if len(texts) > 14 else [])
        # The last label may need more room to its right than there is.
        spill = widest * 3.3 - 18 - (1000 - texts[-1][0]) * room / 1000 if texts and look[-1] in ("xt", "tilt-n") else 0
        shift = [""] * (len(texts) - 1) + [f";margin-left:-{spill:.0f}px" if spill > 1 else ""]
        return (f'<div class="{" ".join(look)}"{style}><div>' + "".join(
            f'<b style="left:{_n(position / 10)}%{more}">{text}</b>' for (position, text), more in zip(texts, shift)) + "</div></div>")

    def _drawing(self) -> str:
        styles = [s.style for s in self.series]
        bars, svg = [], [shape for style, shape in self.shapes if style not in styles]
        for n, s in enumerate(self.series):
            own = "".join(shape for style, shape in self.shapes if style == s.style) if styles.index(s.style) == n else ""
            if s.bars:
                bars.append(f'<div class="sr" data-s="{n}" style="{s.style}{";" + s.fade if s.fade else ""}">{s.bars}</div>')
            if own or s.svg:
                fade = f' style="{s.fade}"' if s.fade else ""
                svg.append(f'<g class="sr" data-s="{n}" style="{s.style}">{own}<g{fade}>{s.svg}</g></g>')
        return (f'{"".join(self.back)}{"".join(bars)}<svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">'
                f'{"".join(svg)}</svg>{"".join(self.front)}')

    def _data(self) -> str:
        """What the script needs, as JSON in an attribute. For bars to the right, "x" stands for their names."""
        out: Dict[str, Any] = {"m": "y" if self.sideways else "xy" if any(s.nearest for s in self.series) else "x"}
        for key, which in zip("xy", "yx" if self.sideways else "xy"):
            kind, _ = self.kinds[which]
            out[key] = {"k": kind, "n": _plain(getattr(self.ax, which + "axis").get_label_text()), "u": self.unit[which]}
            if kind == "num" and getattr(self.ax, f"get_{which}scale")() == "linear":
                out[key]["d"] = [float(limit) * self.scale[which] for limit in getattr(self.ax, f"get_{which}lim")()]
        out["s"] = []
        for n, s in enumerate(self.series):
            same = next((k for k, other in enumerate(self.series[:n]) if len(s.x) > 5 and other.x == s.x), None)
            one = {"n": _plain(s.name), "x": s.x if same is None else same, "y": s.y}
            if not s.in_path:
                one["p"] = [_short(value) for point in s.at.tolist() for value in point]
            out["s"].append(one)
        text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        return text.replace("&", "&amp;").replace("<", "&lt;").replace("'", "&#39;")


# -- helpers ---------------------------------------------------------------------

def _unnamed(name: Any) -> bool:
    return not name or str(name).startswith("_")


def _value(text: str) -> float:
    """What a tick's label says, if it is a number."""
    try:
        return float(text.replace("−", "-"))
    except ValueError:
        return math.nan


def _short(value: float):
    value = round(value, 1)
    return int(value) if value == int(value) else value


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") if abs(value) >= .005 else "0"


def _numbers(values) -> List[Any]:
    """Numbers with the digits that matter, because all of them become part of the page."""
    values = [float(value) for value in values]
    finite = [value for value in values if math.isfinite(value)]
    size, span = max(map(abs, finite), default=0), max(finite, default=0) - min(finite, default=0)
    digits = min(17, 7 + (max(0, math.ceil(math.log10(size / span))) if span and size else 0))
    out: List[Any] = []
    for value in values:
        if math.isfinite(value) and value != int(value):
            value = float(f"{value:.{digits}g}")
        out.append(None if not math.isfinite(value) else int(value) if value == int(value) and abs(value) < 1e15 else value)
    return out


def _ranges(edges) -> List[str]:
    """Where the bars of a histogram start and end, with just enough digits."""
    error = min(end - start for start, end in edges) / 100
    digits = next((d for d in range(15) if all(abs(round(edge, d) - edge) <= error for pair in edges for edge in pair)), 15)
    return [" to ".join(f"{round(edge, digits) + 0:.{digits}f}".replace("-", "−") for edge in pair) for pair in edges]


def _path(points) -> str:
    out, pen = [], "M"
    for x, y in points.tolist():
        if math.isfinite(x) and math.isfinite(y):
            out.append(f"{pen}{_short(x)} {_short(1000 - y)}")
            pen = "L"
        else:
            pen = "M"
    return "".join(out)


def _dot_paths(points, size: float) -> str:
    """Round dots: lines without a length, with round ends. A rim keeps them apart where they overlap."""
    path = "".join(f"M{_short(x)} {_short(1000 - y)}h0" for x, y in points.tolist() if math.isfinite(x) and math.isfinite(y))
    rim = f'<path class="rim" d="{path}" stroke-width="{size + 3:.3g}"/>' if size > 5 else ""
    return f'{rim}<path d="{path}" stroke-width="{size:.3g}"/>' if path else ""


def _thin(np, placed, limit: int) -> List[int]:
    """Which points to keep of a long line: the first, lowest, highest and last of every narrow strip, and the gaps."""
    edges = np.linspace(0, len(placed), limit // 4 + 1).astype(int)
    missing = ~np.isfinite(placed).all(axis=1)
    keep = set(np.flatnonzero(missing & ~np.r_[False, missing[:-1]]).tolist())
    if len(keep) > limit:
        raise _Picture("a line that is mostly gaps")
    for start, end in zip(edges[:-1], edges[1:]):
        keep.update((int(start), int(end) - 1))
        if not missing[start:end].all():
            heights = placed[start:end, 1]
            keep.update((int(start + np.nanargmin(heights)), int(start + np.nanargmax(heights))))
    return sorted(keep)


def _stairs(np, points, style: str):
    """The corners of a line drawn in steps."""
    a, b = points[:-1], points[1:]
    if style == "steps-mid":
        middle = (a[:, 0] + b[:, 0]) / 2
        corners = [np.column_stack([middle, a[:, 1]]), np.column_stack([middle, b[:, 1]])]
    elif style == "steps-post":
        corners = [np.column_stack([b[:, 0], a[:, 1]])]
    else:  # "steps" and "steps-pre"
        corners = [np.column_stack([a[:, 0], b[:, 1]])]
    return np.concatenate([points[:1], np.stack([*corners, b], axis=1).reshape(-1, 2)])


def _label(text: str) -> str:
    """A label as HTML. Of matplotlib's formulas ($x^2$), only simple ones are understood."""
    parts = re.split(r"(?<!\\)\$", str(text))
    if len(parts) % 2 == 0:  # a lone $ is just a dollar
        return esc(str(text).replace(r"\$", "$"))
    for i, part in enumerate(parts):
        part = part.replace(r"\$", "$")
        if i % 2:
            part = re.sub(r"\\math(?:default|regular|rm|it|bf)\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", part)
            part = re.sub(r"\\([A-Za-z]+)", lambda m: _SYMBOLS.get(m.group(1), m.group(0)), part).replace("-", "−")
        part = esc(part)
        if i % 2:
            part = re.sub(r"\^(?:\{([^{}]*)\}|(\S))", lambda m: f"<sup>{m.group(1) or m.group(2)}</sup>", part)
            part = re.sub(r"_(?:\{([^{}]*)\}|(\S))", lambda m: f"<sub>{m.group(1) or m.group(2)}</sub>", part)
            if re.search(r"[\\{}^]", part):
                raise _Picture("a formula")
        parts[i] = part
    return "".join(parts)


def _strip(label: str) -> str:
    return html.unescape(re.sub("<[^>]*>", "", label))


def _plain(text: str) -> str:
    """A label without markup, for the script."""
    return _strip(_label(text))


def _readable(colour: str, on_dark: bool) -> Tuple[str, str]:
    """A colour for the light and for the dark theme: as it is, unless it would fade into the background."""
    rgb = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    if max(rgb) - min(rgb) < 20:  # black, white and greys stand for ink, or for paper
        ink = sum(rgb) / 3 if not on_dark else 255 - sum(rgb) / 3
        style = "--text" if ink < 80 else "--faint" if ink < 175 else "--bar-rest" if ink < 245 else "--panel"
        return f"var({style})", f"var({style})"
    return _against(rgb, (255, 255, 255), 0, 1.9), _against(rgb, (26, 27, 31), 255, 3.0)


def _against(rgb, background, towards: int, enough: float) -> str:
    """The colour, moved *towards* black (0) or white (255) until it stands out *enough*."""
    def light(colour):
        channels = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in colour]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2] + 0.05

    for _ in range(12):
        a, b = light(rgb), light(background)
        if max(a, b) / min(a, b) >= enough:
            break
        rgb = [c + (towards - c) * 0.12 for c in rgb]
    return "#" + "".join(f"{round(c):02x}" for c in rgb)
