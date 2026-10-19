"""Plots: explicit plot(), automatic plt.show() capture, and no interference with the user's figures."""
import pytest

from html_report.reporter import HTMLReporter

plt = pytest.importorskip("matplotlib.pyplot")


def plots(rep):
    return [e for e in rep.entries if e["type"] == "plot"]


def test_plot_closes_the_figure_by_default_and_can_keep_it():
    rep = HTMLReporter(run_info=False, autosave=False)
    fig, ax = plt.subplots()
    ax.plot([1, 2, 3])
    rep.plot(fig, title="kept", close=False)
    assert plt.fignum_exists(fig.number)
    rep.plot(fig, title="closed")
    assert not plt.fignum_exists(fig.number)
    assert [p["title"] for p in plots(rep)] == ["kept", "closed"]
    assert all(p["data"] for p in plots(rep))


def test_plot_with_no_open_figure_adds_nothing():
    plt.close("all")
    rep = HTMLReporter(run_info=False, autosave=False)
    with pytest.warns(UserWarning, match="no open matplotlib figure"):
        rep.plot()
    assert plots(rep) == []


def test_plot_rejects_non_figures():
    with pytest.raises(TypeError, match="matplotlib Figure"):
        HTMLReporter(run_info=False, autosave=False).plot(object())


def test_show_captures_every_open_figure_once(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        rep = report.init(filename="p.html")
        import matplotlib.pyplot as plt          # imported after init(): still hooked
        plt.figure(); plt.plot([1, 2]); plt.title("first")
        plt.figure(); plt.plot([2, 1]); plt.suptitle("second")
        plt.show()
        plt.show()                               # nothing changed: no duplicates
        plt.figure(1); plt.plot([3, 3])          # changed: captured again
        plt.show()
        print("open after show:", plt.get_fignums())
        print("titles:", [e["title"] for e in rep.entries if e["type"] == "plot"])
    """)
    assert proc.returncode == 0, proc.stderr
    assert "open after show: [1, 2]" in proc.stdout  # show() no longer closes your figures first
    assert "titles: ['first', 'second', 'first']" in proc.stdout


def test_show_is_left_alone_when_not_capturing(run_py):
    proc = run_py("""
        import html_report as report
        import matplotlib.pyplot as plt
        report.init(autosave=False)
        report.stop()
        plt.plot([1]); plt.show()
        print("plots:", sum(e["type"] == "plot" for e in report.get_reporter().entries))
    """)
    assert "plots: 0" in proc.stdout, proc.stderr
