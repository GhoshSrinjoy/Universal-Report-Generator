"""table(): every documented input shape, formatting, limits and snapshots."""
import pytest

from html_report.reporter import HTMLReporter
from html_report.tables import format_cell, format_number, normalize


def texts(rows):
    return [[text for text, _ in row] for row in rows]


def add_table(data, **kwargs):
    rep = HTMLReporter(run_info=False, autosave=False)
    rep.table(data, **kwargs)
    return rep.entries[-1], rep.generate_html()


def test_dict_of_scalars_becomes_key_value_table():
    entry, _ = add_table({"accuracy": 0.95, "loss": 0.12})
    assert entry["columns"] == ["Key", "Value"]
    assert texts(entry["rows"]) == [["accuracy", "0.95"], ["loss", "0.12"]]


def test_dict_of_columns_with_uneven_lengths_is_padded():
    entry, _ = add_table({"Name": ["Alice", "Bob"], "Score": [95]})
    assert texts(entry["rows"]) == [["Alice", "95"], ["Bob", ""]]


def test_list_of_dicts_keeps_every_record_and_key():
    entry, _ = add_table([{"id": 1}, {"id": 2, "tag": "x"}, {"id": 3}])
    assert entry["columns"] == ["id", "tag"]
    assert texts(entry["rows"]) == [["1", ""], ["2", "x"], ["3", ""]]


def test_list_of_rows_uses_first_row_as_header():
    entry, _ = add_table([["Name", "Age"], ["Alice", 25], ["Bob", 30]])
    assert entry["columns"] == ["Name", "Age"]
    assert texts(entry["rows"]) == [["Alice", "25"], ["Bob", "30"]]


def test_list_of_rows_with_explicit_headers_keeps_all_rows():
    entry, _ = add_table([["Alice", 25], ["Bob", 30]], headers=["Name", "Age"])
    assert texts(entry["rows"]) == [["Alice", "25"], ["Bob", "30"]]


def test_flat_list_and_generator_become_one_column():
    entry, _ = add_table(x * x for x in range(3))
    assert entry["columns"] == ["value"] and texts(entry["rows"]) == [["0"], ["1"], ["4"]]


def test_unsupported_input_raises_a_clear_error():
    with pytest.raises(TypeError, match="table\\(\\) accepts"):
        normalize(None)
    with pytest.raises(TypeError):
        normalize("a string")


def test_rows_are_capped_with_a_note():
    entry, page = add_table([[i] for i in range(1000)], headers=["n"], max_rows=10)
    assert len(entry["rows"]) == 10 and entry["total_rows"] == 1000
    assert "Showing the first 10 of 1,000 rows." in page


def test_table_is_a_snapshot():
    data = {"a": [1, 2]}
    entry, _ = add_table(data)
    data["a"].append(3)
    assert len(entry["rows"]) == 2


def test_numbers_are_formatted_and_marked_for_sorting():
    assert format_cell(3) == ("3", 3.0)
    assert format_cell(True) == ("True", None)
    assert format_cell(None) == ("", None)
    assert format_cell(float("nan")) == ("NaN", None)
    assert format_number(85.0) == "85"
    assert format_number(0.123456789) == "0.123457"
    assert format_number(1234567.891) == "1234567.89"
    assert format_number(1e-7) == "1e-07"
    _, page = add_table({"n": [1.5, 2]})
    assert '<td class="num" data-v="1.5">1.5</td>' in page
    assert '<th scope="col" class="num">n</th>' in page


def test_numpy_arrays():
    np = pytest.importorskip("numpy")
    entry, _ = add_table(np.array([[1, 2], [3, 4]]))
    assert entry["columns"] == ["0", "1"] and texts(entry["rows"]) == [["1", "2"], ["3", "4"]]
    entry, _ = add_table(np.array([1.5, 2.5]))
    assert texts(entry["rows"]) == [["1.5"], ["2.5"]]
    assert format_cell(np.float32(0.5)) == ("0.5", 0.5)
    assert format_cell(np.int64(7)) == ("7", 7.0)
    with pytest.raises(TypeError, match="1-D or 2-D"):
        normalize(np.zeros((2, 2, 2)))


def test_pandas_frames_and_series():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"A": [1, 2, 3], "B": [0.5, 0.25, 0.125]})
    entry, _ = add_table(df)
    assert entry["columns"] == ["A", "B"] and entry["index_columns"] == 0  # default index hidden

    entry, page = add_table(df.corr())
    assert entry["columns"] == ["", "A", "B"] and entry["index_columns"] == 1
    assert [row[0][0] for row in entry["rows"]] == ["A", "B"]  # row labels kept
    assert '<th scope="row">A</th>' in page

    entry, _ = add_table(df.describe())
    assert [row[0][0] for row in entry["rows"]][:2] == ["count", "mean"]

    entry, _ = add_table(pd.Series([3, 1], index=["x", "y"], name="hits"))
    assert entry["columns"] == ["", "hits"] and texts(entry["rows"]) == [["x", "3"], ["y", "1"]]

    multi = pd.DataFrame([[1, 2]], columns=pd.MultiIndex.from_tuples([("a", "x"), ("a", "y")]))
    entry, _ = add_table(multi)
    assert entry["columns"] == ["a / x", "a / y"]

    entry, _ = add_table(pd.DataFrame({"n": range(10_000)}), max_rows=5)
    assert len(entry["rows"]) == 5 and entry["total_rows"] == 10_000
