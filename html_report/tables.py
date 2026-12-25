"""Turn the many shapes ``table()`` accepts into column names plus rows of cells.

pandas and numpy are optional: their objects are recognised without importing them.
"""
from __future__ import annotations

import math
import sys
from collections.abc import Iterable, Mapping
from typing import Any, List, Optional, Sequence, Tuple

Cell = Tuple[str, Optional[float]]  # display text, numeric value (sorting / alignment)


def format_number(value: float) -> str:
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value == 0:
        return "0"
    if 1e6 <= abs(value) < 1e15:
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{value:.6g}"


def format_cell(value: Any) -> Cell:
    if getattr(value, "ndim", None) == 0 and hasattr(value, "item"):  # numpy scalar
        try:
            value = value.item()
        except Exception:
            pass
    if value is None:
        return "", None
    if isinstance(value, bool):
        return str(value), None
    if isinstance(value, int):
        return str(value), float(value)
    if isinstance(value, float):
        return format_number(value), (value if math.isfinite(value) else None)
    return str(value), None


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, bytes)) or not isinstance(value, Iterable)


def are_figures(data: Any, cells: Sequence[Sequence[Cell]]) -> bool:
    """Whether *data* is a few short single values, like ``{"accuracy": 0.95, "loss": 0.12}``.

    The report shows those as figures side by side instead of a long, thin table.
    """
    return (isinstance(data, Mapping) and 0 < len(data) <= 8 and all(_is_scalar(v) for v in data.values())
            and all(len(text) <= 24 for row in cells for text, _ in row))


def _label(column: Any) -> str:
    if isinstance(column, tuple):  # MultiIndex columns
        return " / ".join(str(part) for part in column if str(part))
    return str(column)


def _from_dataframe(df, max_rows: Optional[int]):
    total = len(df)
    if max_rows is not None:
        df = df.iloc[:max_rows]
    columns = [_label(c) for c in df.columns]
    rows = df.to_numpy(dtype=object).tolist()
    index = df.index
    default_index = (type(index).__name__ == "RangeIndex" and index.start == 0
                     and index.step == 1 and index.name is None)
    if default_index:
        return columns, rows, 0, total
    names = ["" if n is None else str(n) for n in index.names]
    labels = [list(v) if isinstance(v, tuple) else [v] for v in index.tolist()]
    return names + columns, [lab + row for lab, row in zip(labels, rows)], len(names), total


def normalize(data: Any, headers: Optional[Sequence[Any]] = None,
              max_rows: Optional[int] = None) -> Tuple[List[str], List[List[Any]], int, int]:
    """Return ``(columns, rows, index_columns, total_rows)``; rows are cut to *max_rows*."""
    pd = sys.modules.get("pandas")
    if pd is not None and isinstance(data, pd.Series):
        data = data.to_frame(name=data.name if data.name is not None else "value")
    if pd is not None and isinstance(data, pd.DataFrame):
        return _from_dataframe(data, max_rows)  # a DataFrame already names its columns

    if isinstance(data, Mapping):
        values = list(data.values())
        if all(_is_scalar(v) for v in values):  # {"accuracy": 0.95, "loss": 0.12}
            columns, rows = ["Key", "Value"], [[k, v] for k, v in data.items()]
        else:  # {"name": [...], "score": [...]}
            cols = [[v] if _is_scalar(v) else list(v) for v in values]
            height = max(len(c) for c in cols)
            rows = [[c[i] if i < len(c) else None for c in cols] for i in range(height)]
            columns = [str(k) for k in data]
    elif hasattr(data, "ndim") and hasattr(data, "tolist"):  # numpy array
        if data.ndim > 2:
            raise TypeError(f"table() needs a 1-D or 2-D array, got {data.ndim} dimensions")
        values = data.tolist()
        if data.ndim < 2:
            rows, columns = [[v] for v in (values if data.ndim else [values])], ["value"]
        else:
            rows, columns = values, [str(i) for i in range(data.shape[1])]
    elif isinstance(data, Iterable) and not isinstance(data, (str, bytes)):
        data = list(data)
        if not data:
            rows, columns = [], []
        elif isinstance(data[0], Mapping):  # list of records
            keys: dict = {}
            for record in data:
                for key in record:
                    keys.setdefault(key, None)
            columns = [str(k) for k in keys]
            rows = [[record.get(k) for k in keys] for record in data]
        elif not _is_scalar(data[0]):  # list of rows
            rows = [list(r) for r in data]
            columns = []
            if headers is None:  # first row holds the column names (documented in v1)
                columns, rows = [str(c) for c in rows[0]], rows[1:]
        else:
            rows, columns = [[v] for v in data], ["value"]
    else:
        raise TypeError(
            "table() accepts a pandas DataFrame or Series, a dict, a list of rows, a list of "
            f"dicts or a 1-D/2-D array; got {type(data).__name__}")

    if headers is not None:
        columns = [str(h) for h in headers]
    total = len(rows)
    if max_rows is not None:
        rows = rows[:max_rows]
    width = max([len(columns)] + [len(r) for r in rows])
    columns = columns + [""] * (width - len(columns))
    rows = [r + [None] * (width - len(r)) for r in rows]
    return columns, rows, 0, total
