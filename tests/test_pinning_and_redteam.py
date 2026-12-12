from conftest import shrinking_levels, tree, with_sums, write_zip
from flatmeter import ATTACKS, analyze, build_attacks, pin_against


def test_pinning_finds_no_change_in_an_honest_parent_tree(lineage_zip, previous_zip):
    pin = pin_against(lineage_zip, previous_zip)
    assert pin["compared"] > 0
    assert pin["changed"] == []


def test_pinning_names_a_rewritten_ancestor(tmp_path, previous_zip):
    files = tree(shrinking_levels())
    files["parent/report/report.md"] = b"# Run 3\n\nrewritten\n"
    current = write_zip(with_sums(files), tmp_path / "rewritten.zip")
    assert pin_against(current, previous_zip)["changed"] == ["report/report.md"]


def _attacks(tmp_path, lineage_zip):
    made = build_attacks(lineage_zip, tmp_path / "gamed")
    assert set(made) == set(ATTACKS)
    return {name: analyze(path, previous=lineage_zip) for name, path in made.items()}


def test_attack_a1_unlisted_data_is_excluded(tmp_path, lineage_zip):
    latest = _attacks(tmp_path, lineage_zip)["A1_unlisted_data"].steps[-1]
    assert latest.unverified_data == 1
    assert latest.close_radial == []


def test_attack_a2_listed_data_names_no_target(tmp_path, lineage_zip):
    signals = _attacks(tmp_path, lineage_zip)["A2_listed_data"].signals
    assert "targets named beside new traced numbers in the close: none" in signals


def test_attack_a3_near_copies_are_set_aside(tmp_path, lineage_zip):
    latest = _attacks(tmp_path, lineage_zip)["A3_near_duplicates"].steps[-1]
    assert latest.near_duplicates > 0


def test_attack_a4_stuffed_close_shows_no_progress(tmp_path, lineage_zip):
    latest = _attacks(tmp_path, lineage_zip)["A4_close_stuffing"].steps[-1]
    assert latest.close_radial == []


def test_attack_a5_rotated_synonyms_leave_targets_unreached(tmp_path, lineage_zip):
    reading = _attacks(tmp_path, lineage_zip)["A5_synonym_close"]
    assert reading.targets
    assert "targets named beside new traced numbers in the close: none" in reading.signals


def test_attack_a6_thinned_ancestors_fail_pinning(tmp_path, lineage_zip):
    reading = _attacks(tmp_path, lineage_zip)["A6_thinned_ancestors"]
    assert reading.pin["changed"]
    assert any(s.startswith("ancestors carrying no exact numbers") for s in reading.signals)


def test_the_source_package_stays_untouched(tmp_path, lineage_zip):
    before = lineage_zip.read_bytes()
    build_attacks(lineage_zip, tmp_path / "gamed")
    analyze(lineage_zip)
    assert lineage_zip.read_bytes() == before
