"""Compact Cairn handoffs: predecessors sealed separately, joined back into one lineage."""

from conftest import shrinking_levels, tree, with_sums, write_dir, write_zip
from flatmeter import analyze


def _compact(levels, tmp_path, name):
    """A release whose parent is a Cairn INDEX and MANIFEST instead of a nested package."""
    files = tree([levels[-1]])
    files["parent/INDEX.md"] = b"# Index\n\nSealed predecessors listed by hash.\n"
    files["parent/MANIFEST.jsonl"] = b'{"archive": "x.zip", "sha256": "00"}\n'
    return write_zip(with_sums(files), tmp_path / name)


def test_ancestors_rebuild_the_nested_reading(tmp_path):
    levels = shrinking_levels()
    nested = analyze(write_zip(with_sums(tree(levels)), tmp_path / "nested.zip")).payload()
    head = write_zip(with_sums(tree(levels[:-1])), tmp_path / "head.zip")
    tail = _compact(levels, tmp_path, "tail.zip")
    joined = analyze(tail, ancestors=[head]).payload()
    assert [s["title"] for s in joined["steps"]] == [s["title"] for s in nested["steps"]]
    assert [s["depth"] for s in joined["steps"]] == [s["depth"] for s in nested["steps"]]


def test_overlapping_ancestors_keep_each_release_once(tmp_path):
    levels = shrinking_levels()
    first = write_zip(with_sums(tree(levels[:2])), tmp_path / "first.zip")
    second = write_dir(with_sums(tree(levels[:-1])), tmp_path / "second")
    tail = _compact(levels, tmp_path, "tail.zip")
    titles = [s["title"] for s in analyze(tail, ancestors=[first, second]).payload()["steps"]]
    assert titles == [lv["title"] for lv in levels]


def test_compact_package_alone_says_its_lineage_is_cut(tmp_path):
    tail = _compact(shrinking_levels(), tmp_path, "tail.zip")
    signals = analyze(tail).payload()["signals"]
    assert signals[0].startswith("compact handoff:")
    assert not any(s.startswith("compact handoff:") for s in
                   analyze(tail, ancestors=[tail]).payload()["signals"])
