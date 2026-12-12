from conftest import STALL, level, number, shrinking_levels, tree, with_sums, write_zip
from flatmeter import analyze, load_lineage
from flatmeter.measure import measure, near_old, series


def test_every_report_number_traces_to_its_own_data(lineage_zip):
    reading = analyze(lineage_zip)
    assert all(s.anchored_share == 1.0 for s in reading.steps)


def test_new_traced_numbers_count_only_values_new_to_the_lineage(lineage_zip):
    steps = load_lineage(lineage_zip)
    measure(steps)
    assert [len(s.new_anchored) for s in steps[1:]] == [12, 8, 5, 3]


def test_near_copies_of_ancestor_values_count_as_old(tmp_path):
    levels = shrinking_levels()
    nudged = [f"{float(number(3, j)) * (1 + 3e-6):.12g}" for j in range(5)]
    levels[-1] = level("Run 4", nudged, [STALL], levels[-1]["terminal"])
    steps = load_lineage(write_zip(with_sums(tree(levels)), tmp_path / "p.zip"))
    measure(steps)
    assert steps[-1].near_duplicates == 5
    assert steps[-1].new_anchored == []


def test_near_old_uses_relative_distance():
    ordered = [0.5, 1.0, 2.0]
    assert near_old(1.00005, ordered)
    assert not near_old(1.01, ordered)


def test_closing_progress_skips_hedged_sentences(tmp_path):
    levels = shrinking_levels()
    fresh = [number(9, j) for j in range(3)]
    hedged = f"The total coupling remains open beside {', '.join(fresh)}."
    levels[-1] = level("Run 4", fresh, [hedged], levels[-1]["terminal"])
    steps = load_lineage(write_zip(with_sums(tree(levels)), tmp_path / "hedged.zip"))
    measure(steps)
    assert steps[-1].close_new_anchored == 3
    assert steps[-1].close_radial == []

    plain = f"The total coupling reads {fresh[0]}."
    levels[-1] = level("Run 4", fresh, [plain], levels[-1]["terminal"])
    steps = load_lineage(write_zip(with_sums(tree(levels)), tmp_path / "plain.zip"))
    measure(steps)
    assert len(steps[-1].close_radial) == 1


def test_shrinking_gains_project_a_finite_tail(lineage_zip):
    steps = load_lineage(lineage_zip)
    measure(steps)
    ser = series(steps)
    assert ser["r"] < 1
    assert ser["projected_future_total"] > 0
    assert all(d < 0 for d in ser["first_difference"])


def test_asymptote_signature_appears_when_gains_shrink_around_one_item(lineage_zip):
    signals = analyze(lineage_zip).signals
    assert any(s.startswith("asymptote signature present") for s in signals)
    assert any("same deferred item across the last 4 closes" in s for s in signals)


def test_shapes_are_relative_to_the_lineage_median(lineage_zip):
    shapes = [s.pattern for s in analyze(lineage_zip).steps]
    assert shapes[0] == "origin"
    assert all(":" in shape for shape in shapes[1:])
