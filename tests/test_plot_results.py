import matplotlib.pyplot as plt

from tools.plot_results import plot


def test_plot_draws_only_failures_from_the_requested_storey(tmp_path, monkeypatch):
    fig, ax = plt.subplots()
    monkeypatch.setattr(plt, "subplots", lambda **kwargs: (fig, ax))
    results = {
        "model": {"file_name": "two_storeys.ifc"},
        "storeys": [{"id": "ground", "name": "Ground", "spaces": [], "doors": [], "walls": []}],
        "findings": [
            {"rule_id": "travel_distance", "required": {"value": 18}, "severity": "fail",
             "element": {"storey_id": "ground"}, "geometry": {"type": "path", "coords": [[0, 0], [2, 2]]}},
            {"rule_id": "travel_distance", "required": {"value": 36}, "severity": "fail",
             "element": {"storey_id": "upper"}, "geometry": {"type": "path", "coords": [[10, 10], [12, 12]]}},
        ],
    }
    plot(results, tmp_path / "ground.png")
    (path,) = ax.lines
    assert list(path.get_xdata()) == [0, 2]
    assert "1 fail" in ax.get_title() and "36 m" not in ax.get_title()
