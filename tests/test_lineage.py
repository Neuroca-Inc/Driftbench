import pytest

from conftest import level, number, shrinking_levels, tree, with_sums, write_dir, write_zip
from flatmeter import FlatmeterError, analyze, load_lineage


def test_zip_lineage_reads_oldest_first(lineage_zip):
    steps = load_lineage(lineage_zip)
    assert [s.title for s in steps] == [f"Run {i}" for i in range(5)]
    assert [s.depth for s in steps] == [4, 3, 2, 1, 0]


def test_directory_and_zip_give_the_same_reading(tmp_path):
    files = with_sums(tree(shrinking_levels()))
    from_zip = analyze(write_zip(files, tmp_path / "p.zip")).payload()
    from_dir = analyze(write_dir(files, tmp_path / "dir")).payload()
    assert from_zip["steps"] == from_dir["steps"]
    assert from_zip["signals"] == from_dir["signals"]


def test_unlisted_data_files_are_excluded(tmp_path):
    files = tree(shrinking_levels())
    sums = with_sums(files, skip=("results/values.csv",))
    steps = load_lineage(write_zip(sums, tmp_path / "p.zip"))
    assert steps[-1].unverified_data == 1
    assert steps[-1].data == set()


def test_mismatched_hashes_are_excluded(tmp_path):
    files = with_sums(tree(shrinking_levels()))
    files["results/values.csv"] = b"value\n0.12345678\n"
    steps = load_lineage(write_zip(files, tmp_path / "p.zip"))
    assert steps[-1].unverified_data == 1


def test_titles_fall_back_to_the_report_heading(tmp_path):
    files = with_sums(tree([level("Heading only", [number(0, 0)], ["Done."])]))
    files["PACKAGE.json"] = b"{}"
    steps = load_lineage(write_zip(files, tmp_path / "p.zip"))
    assert steps[0].title == "Heading only"


def test_a_package_without_reports_raises(tmp_path):
    path = write_zip({"README.md": b"hello"}, tmp_path / "empty.zip")
    with pytest.raises(FlatmeterError):
        load_lineage(path)


def test_a_missing_path_raises(tmp_path):
    with pytest.raises(FlatmeterError):
        load_lineage(tmp_path / "absent.zip")
