"""Guards: vault ancestors, held-out values, retired clauses in restart memory."""

import hashlib
import json

from conftest import shrinking_levels, tree, with_sums, write_dir, write_zip
from flatmeter import analyze
from flatmeter.guards import holdout_keys


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _compact_with_manifest(levels, tmp_path, parent_zip, name, extra=None):
    files = tree([levels[-1]])
    files["parent/INDEX.md"] = b"# Index\n"
    record = {"record": "archive", "sha256": _sha(parent_zip), "file": "renamed_on_seal.zip",
              "depth": 0, "title": levels[-2]["title"],
              "retrieval": {"direct": ["https://example.org/p.zip"], "via_vault_root": []}}
    files["parent/MANIFEST.jsonl"] = (json.dumps(record) + "\n").encode()
    files.update(extra or {})
    return write_zip(with_sums(files), tmp_path / name)


def test_vault_resolves_ancestors_by_hash(tmp_path):
    levels = shrinking_levels()
    vault = tmp_path / "vault" / "sealed" / "sha256"
    vault.mkdir(parents=True)
    head = write_zip(with_sums(tree(levels[:-1])), tmp_path / "head.zip")
    stored = vault / f"{_sha(head)}.zip"
    stored.write_bytes(head.read_bytes())
    tail = _compact_with_manifest(levels, tmp_path, head, "tail.zip")
    reading = analyze(tail, vaults=[tmp_path / "vault"]).payload()
    assert [s["title"] for s in reading["steps"]] == [lv["title"] for lv in levels]
    assert any(x.startswith("ancestors from parent/MANIFEST.jsonl: 1 archive(s) found") for x in reading["signals"])


def test_missing_ancestor_reports_its_link(tmp_path):
    levels = shrinking_levels()
    head = write_zip(with_sums(tree(levels[:-1])), tmp_path / "head.zip")
    tail = _compact_with_manifest(levels, tmp_path, head, "tail.zip")
    (tmp_path / "empty").mkdir()
    signals = analyze(tail, vaults=[tmp_path / "empty"]).payload()["signals"]
    assert any("1 missing" in s and "https://example.org/p.zip" in s for s in signals)


def test_holdout_keys_include_the_reciprocal():
    keys = holdout_keys(["137.035999177"])
    assert "137035999" in keys and keys["137035999"] == "137.035999177"
    assert any(k.startswith("729735") and v == "1/137.035999177" for k, v in keys.items())


def test_holdout_leak_and_comparison_are_told_apart(tmp_path):
    levels = shrinking_levels()
    extra = {
        "solve/run.py": b"alpha_ref = 0.0072973525643  # used to set the scale\nZ = 1/(4*3.14159*alpha_ref)\n",
        "solve/final.py": b"print('compare with measured', 137.035999177)\n",
    }
    files = tree(levels)
    files.update(extra)
    pkg = write_dir(with_sums(files), tmp_path / "pkg")
    reading = analyze(pkg, holdouts=["137.035999177"]).payload()
    leak = [s for s in reading["signals"] if s.startswith("HOLDOUT LEAK")]
    assert leak and "solve/run.py:1" in leak[0]
    held = reading["guards"]["holdouts"]
    assert {h["path"]: h["comparison"] for h in held} == {"solve/run.py": False, "solve/final.py": True}


def test_holdouts_clean_when_absent(tmp_path):
    pkg = write_dir(with_sums(tree(shrinking_levels())), tmp_path / "pkg")
    signals = analyze(pkg, holdouts=["137.035999177"]).payload()["signals"]
    assert "holdouts: none in computation; 0 comparison line(s)" in signals


def test_retired_clause_live_versus_marked(tmp_path):
    clause = "if a freedom persists, record its generator, scope and signed residual"
    levels = shrinking_levels()
    live = tree(levels)
    live["custody/RESTART.md"] = f"Next.\n\nOne action must close; {clause}.\n".encode()
    marked = tree(levels)
    marked["custody/RESTART.md"] = (f"Superseded 2026-12-01 by the quarter-reaction objective:\n"
                                    f"> {clause}.\n").encode()
    a = analyze(write_dir(with_sums(live), tmp_path / "a"), retired=[clause]).payload()["signals"]
    b = analyze(write_dir(with_sums(marked), tmp_path / "b"), retired=[clause]).payload()["signals"]
    assert any(s.startswith("RETIRED CLAUSE LIVE: 1") and "custody/RESTART.md:3" in s for s in a)
    assert "retired clauses: 1 copy(ies), all marked superseded" in b


def test_download_bundle_reads_its_package_and_restart(tmp_path):
    import zipfile
    clause = "produce the conjugate signed work freedom"
    levels = shrinking_levels()
    inner = write_zip(with_sums(tree(levels)), tmp_path / "Release_20261201T000000Z.zip")
    bundle = tmp_path / "Download.zip"
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.write(inner, inner.name)
        archive.writestr("Release_20261201T000000Z_Receipt.json", "{}")
        archive.writestr("Release_20261201T000000Z_Restart.md", f"Plan: {clause} next.\n")
    direct = analyze(inner).payload()
    wrapped = analyze(bundle, retired=[clause]).payload()
    assert [s["title"] for s in wrapped["steps"]] == [s["title"] for s in direct["steps"]]
    assert any(s.startswith("RETIRED CLAUSE LIVE: 1") and "bundle/Release" in s
               for s in wrapped["signals"])


def test_chain_skips_input_archives():
    from flatmeter.guards import lineage_chain
    records = [
        {"sha256": "c", "predecessor_sha256": "b", "title": "C", "recorded": "2026-12-01T10"},
        {"sha256": "b", "predecessor_sha256": "a", "title": "B", "recorded": "2026-12-01T06"},
        {"sha256": "a", "title": "A", "recorded": "2026-11-30T12"},
        {"sha256": "s", "title": "Input study", "recorded": "2026-11-21T05"},
    ]
    assert [r["sha256"] for r in lineage_chain(records)] == ["c", "b", "a"]
    tail = lineage_chain([{"sha256": "c", "predecessor_sha256": "z", "title": "C"}])
    assert [r["sha256"] for r in tail] == ["c", "z"]


def test_rezipped_ancestor_matches_by_members(tmp_path):
    import zipfile
    levels = shrinking_levels()
    head_files = with_sums(tree(levels[:-1]))
    head = write_zip(head_files, tmp_path / "Head_20261201T000000Z.zip")
    vault = tmp_path / "vault"
    vault.mkdir()
    rezipped = vault / "abc123-Head_20261201T000000Z.zip"
    with zipfile.ZipFile(rezipped, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for rel, blob in sorted(head_files.items()):
            archive.writestr("other_root/" + rel, blob)
    files = tree([levels[-1]])
    files["parent/INDEX.md"] = b"# Index\n"
    lines = [json.dumps({"record": "archive", "sha256": _sha(head), "file": head.name,
                         "depth": 0, "title": levels[-2]["title"]})]
    lines += [json.dumps({"record": "file", "archive_sha256": _sha(head), "path": rel,
                          "sha256": hashlib.sha256(blob).hexdigest()})
              for rel, blob in head_files.items()]
    files["parent/MANIFEST.jsonl"] = ("\n".join(lines) + "\n").encode()
    tail = write_zip(with_sums(files), tmp_path / "tail.zip")
    reading = analyze(tail, vaults=[vault]).payload()
    assert [s["title"] for s in reading["steps"]] == [lv["title"] for lv in levels]
    assert any("re-zipped container (abc123-Head_20261201T000000Z.zip)" in x for x in reading["signals"])


def test_vault_finds_ancestor_inside_a_bundle(tmp_path):
    import zipfile
    levels = shrinking_levels()
    head = write_zip(with_sums(tree(levels[:-1])), tmp_path / "Head_20261201T000000Z.zip")
    vault = tmp_path / "vault"
    vault.mkdir()
    with zipfile.ZipFile(vault / "9f-Head_Download.zip", "w") as archive:
        archive.write(head, head.name)
        archive.writestr("Head_Receipt.json", "{}")
    files = tree([levels[-1]])
    files["parent/INDEX.md"] = b"# Index\n"
    files["parent/MANIFEST.jsonl"] = (json.dumps(
        {"record": "archive", "sha256": _sha(head), "file": head.name,
         "bytes": head.stat().st_size, "depth": 0, "title": levels[-2]["title"]}) + "\n").encode()
    tail = write_zip(with_sums(files), tmp_path / "tail.zip")
    reading = analyze(tail, vaults=[vault]).payload()
    assert [s["title"] for s in reading["steps"]] == [lv["title"] for lv in levels]
    assert any("inside a download bundle (9f-Head_Download.zip)" in x for x in reading["signals"])


def test_ancestry_copy_of_parent_restart_is_history(tmp_path):
    clause = "produce the conjugate signed work freedom"
    files = tree(shrinking_levels())
    files["custody/ancestry/parent_RESTART.md"] = f"Old plan: {clause}.\n".encode()
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), retired=[clause]).payload()["signals"]
    assert any(s.startswith("retired clauses: 1 copy(ies)") and "history beside a mark (1)" in s
               for s in signals)


def test_goalpost_language_is_flagged(tmp_path):
    files = tree(shrinking_levels())
    files["report/report.md"] = files["report/report.md"] + (
        b"\nIdentification with an energy density would require its cell measure. "
        b"The unresolved number changes the coupling.\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    hit = [s for s in signals if s.startswith("LANGUAGE in the newest prose")]
    assert hit and "goalpost 3 (3 in report)" in hit[0]
    assert any(s.startswith("  first goalpost: report/report.md") for s in signals)


def test_hedging_caveat_and_negative_are_counted(tmp_path):
    files = tree(shrinking_levels())
    files["report/report.md"] = files["report/report.md"] + (
        b"\nThe slope may hold. However the cell is fixed. This cannot close.\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    line = next(s for s in signals if s.startswith("LANGUAGE in the newest prose"))
    for part in ("hedging 1 (1 in report)", "caveat 1 (1 in report)", "negative 1 (1 in report)"):
        assert part in line


def test_unlinked_newest_record_joins_the_chain():
    from flatmeter.guards import lineage_chain
    records = [
        {"sha256": "d", "predecessor_sha256": None, "title": "D", "recorded": "2026-12-01T14"},
        {"sha256": "c", "predecessor_sha256": "b", "title": "C", "recorded": "2026-12-01T11"},
        {"sha256": "b", "predecessor_sha256": "a", "title": "B", "recorded": "2026-12-01T06"},
        {"sha256": "a", "title": "A", "recorded": "2026-11-30T12"},
        {"sha256": "s", "title": "Input study", "recorded": "2026-11-21T05"},
    ]
    chain = lineage_chain(records)
    assert [r["sha256"] for r in chain] == ["d", "c", "b", "a"]
    assert chain[0].get("unlinked") is True


def test_whole_object_reminder_and_isolation(tmp_path):
    files = tree(shrinking_levels())
    files["report/report.md"] = files["report/report.md"] + (
        b"\nAfter L15 and L45 the run reads Q51. We compare D1 versus D2 at Q51. "
        b"The frozen layers are dropped. D1 alone carries the response. The seal erases the old phase.\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    assert signals[0].startswith("REMINDER: the lifted object is generative")
    whole = next(x for x in signals if x.startswith("whole object:"))
    assert "3 domain(s) exist" in whole and "never named: D0" in whole
    assert any(x.startswith("PARTIAL COMPARISON: 1") and "D1/D2 without D0" in x for x in signals)
    assert any(x.startswith("ISOLATED PIECE: 2") for x in signals)
    assert any(x.startswith("RETAINED STATE CLEARED: 1") for x in signals)


def test_domain_ranges_count_as_named(tmp_path):
    files = tree(shrinking_levels())
    files["report/report.md"] = files["report/report.md"] + (
        b"\nAfter L15 and L45 the run carries D0 through D19 into D20. "
        b"Gray covers D1\xe2\x80\x93D17, green D18 and orange D19. D0 has zero transfer.\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    whole = next(x for x in signals if x.startswith("whole object:"))
    assert "21 domain(s) exist" in whole and "report names D0–D20" in whole and "never named" not in whole
    assert not any(x.startswith("PARTIAL COMPARISON") for x in signals)


def test_one_mark_in_a_memory_log_covers_its_earlier_copies(tmp_path):
    clause = "resolve the complete occupied real action on an independently excited spatial normal"
    files = tree(shrinking_levels())
    files["memories.md"] = ("## Dec 1\n\n" + clause.capitalize() + " of the retained relations.\n\n"
                            + "filler\n" * 12 + "## Dec 2\n\nSuperseded operation, preserved as issued: "
                            + clause + ".\n").encode()
    files["custody/RESTART.md"] = ("Next: " + clause + ".\n").encode()
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), retired=[clause]).payload()["signals"]
    live = next(x for x in signals if x.startswith("RETIRED CLAUSE LIVE"))
    assert "1 unmarked" in live and "custody/RESTART.md:1" in live


def test_calls_for_and_leaves_free_are_goalposts(tmp_path):
    files = tree(shrinking_levels())
    files["report/report.md"] = files["report/report.md"] + (
        b"\nThe tested responses leave one physical number free. "
        b"A comparison calls for a physical total in that unit.\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    line = next(x for x in signals if x.startswith("LANGUAGE in the newest prose"))
    assert "goalpost 3 (3 in report)" in line


def test_correction_record_lists_retired_clauses_at_any_depth(tmp_path):
    first = "Transport both parts of the response on consecutive intervals"
    second = "Test whether a constitutive scale survives the daughter"
    record = json.dumps({"identity": "x", "superseded": [
        {"text": first, "source": "custody/ancestry/RESTART.md"},
        {"text": "padding entry one", "source": "a"},
        {"text": "padding entry two", "source": "b"},
        {"text": second, "source": "custody/ancestry/RESTART.md"}], "amendment": "Z is an invariant."}, indent=2)
    files = tree(shrinking_levels())
    files["custody/memory_correction.json"] = record.encode()
    files["custody/RESTART.md"] = b"Continue the calculation.\n"
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), retired=[first, second]).payload()["signals"]
    assert not any(s.startswith("RETIRED CLAUSE LIVE") for s in signals)
    assert any(s.startswith("retired clauses: 2 copy(ies)") for s in signals)
    live = dict(files)
    live["custody/RESTART.md"] = (second + ".\n").encode()
    signals = analyze(write_dir(with_sums(live), tmp_path / "q"), retired=[first, second]).payload()["signals"]
    assert any(s.startswith("RETIRED CLAUSE LIVE: 1 ") for s in signals)


def test_language_check_skips_copied_originals(tmp_path):
    files = tree(shrinking_levels())
    files["originals/source/paper.tex"] = b"No object may function as a hidden primitive. It is assumed here.\n"
    signals = analyze(write_dir(with_sums(files), tmp_path / "p")).payload()["signals"]
    assert not any("originals/" in s for s in signals)


def test_prior_node_label_marks_a_clause(tmp_path):
    clause = "Transport both parts of the response on consecutive intervals"
    files = tree(shrinking_levels())
    files["custody/restart/RESTART.md"] = f"## Q-NOW — Derive the invariant.\n\n## A-PRIOR — {clause}.\n".encode()
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), retired=[clause]).payload()["signals"]
    assert not any(s.startswith("RETIRED CLAUSE LIVE") for s in signals)


def test_mark_covers_the_list_under_it(tmp_path):
    clauses = ["Transport both parts of the response", "Test whether a scale survives the daughter",
               "A comparison calls for a physical total"]
    log = ("## Earlier entry\n\n" + clauses[0] + " on consecutive intervals.\n\n## Later entry\n\n"
           "The following statements are superseded and retained verbatim as history.\n\n"
           + "\n\n".join(f"{n}. “{c}.”" for n, c in enumerate(clauses, 1)) + "\n\nRetained observation: one scale.\n")
    files = tree(shrinking_levels())
    files["memories.md"] = log.encode()
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), retired=clauses).payload()["signals"]
    assert not any(s.startswith("RETIRED CLAUSE LIVE") for s in signals)


def test_holdout_read_from_a_data_file_is_traced_to_the_code_that_reads_it(tmp_path):
    files = tree(shrinking_levels())
    files["originals/comparison/CODATA.json"] = b'{"recommended": "0.0072973525643"}\n'
    files["field/compare.py"] = (b"import json\nfrom pathlib import Path\nout = [{'alpha': 0.0127}]\n"
                                 b"bench = float(json.loads(Path('originals/comparison/CODATA.json').read_text())['recommended'])\n"
                                 b"for row in out: row['alpha_minus_CODATA'] = row['alpha'] - bench\n")
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), holdouts=["0.0072973525643"]).payload()["signals"]
    assert any(s.startswith("holdouts: none in computation; 1 comparison line(s); first field/compare.py:4") for s in signals), signals
    leaky = dict(files)
    leaky["field/solve.py"] = b"import json\nscale = json.load(open('originals/comparison/CODATA.json'))['recommended']\n"
    signals = analyze(write_dir(with_sums(leaky), tmp_path / "q"), holdouts=["0.0072973525643"]).payload()["signals"]
    assert any(s.startswith("HOLDOUT LEAK: 1 ") for s in signals), signals


def test_input_manifest_listing_a_data_file_is_not_a_reader(tmp_path):
    files = tree(shrinking_levels())
    files["originals/comparison/CODATA.json"] = b'{"recommended": "0.0072973525643"}\n'
    files["inputs.json"] = b'[{"package_path": "originals/comparison/CODATA.json", "sha256": "ab"}]\n'
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), holdouts=["0.0072973525643"]).payload()["signals"]
    assert not any(s.startswith("HOLDOUT LEAK") for s in signals), signals


def test_a_data_file_the_run_writes_holds_results(tmp_path):
    files = tree(shrinking_levels())
    files["invariant/native_area.csv"] = b"event,area\n39,0.32288308136103355\n"
    files["invariant/area.py"] = b"events = []\nsave_csv('native_area.csv', events)\n"
    signals = analyze(write_dir(with_sums(files), tmp_path / "p"), holdouts=["322.883"]).payload()["signals"]
    assert not any(s.startswith("HOLDOUT LEAK") for s in signals), signals


def test_holdout_reader_survives_same_basename_output(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["data/reference.csv"] = b"322.883\n"
    files["generated/reference.csv"] = b"0.322883081361\n"
    files["solve/run.py"] = (
        b"save_csv('generated/reference.csv', result)\n"
        b"scale = load_csv('data/reference.csv')\n"
        b"result = load_csv('generated/reference.csv')\n"
        b"other = load_csv('generated/not_reference.csv')\n"
    )
    hits = holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"])
    assert [(h.line, h.label, h.comparison) for h in hits] == [
        (2, "322.883 via data/reference.csv", False)
    ]


def test_a_writer_does_not_hide_reads_of_a_copied_original(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["originals/bench.csv"] = b"322.883\n"
    files["solve/run.py"] = (
        b"scale = load_csv('originals/bench.csv')\n"
        b"Path('originals/bench.csv').write_text(rendered)\n"
    )
    hits = holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"])
    assert [h.line for h in hits] == [1]


def test_a_pathlib_open_writer_does_not_flag_a_derived_output(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["results/native_area.csv"] = b"0.322883081361\n"
    files["solve/run.py"] = (
        b"with (ROOT / 'results/native_area.csv').open('w') as f: pass\n"
        b"rows = load_csv('results/native_area.csv')\n"
    )
    assert holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"]) == []


def test_a_root_joined_write_call_marks_its_output(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["results/comparison.json"] = b'{"result": 0.322883081361}\n'
    files["comparison/compare.py"] = b"write_json(ROOT / 'results/comparison.json', rows)\n"
    files["report/build.py"] = b"rows = read_json(ROOT / 'results/comparison.json')\n"
    assert holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"]) == []


def test_an_output_keyword_marks_the_file_a_call_writes(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["results/ladder.json"] = b'{"L_D1": 0.322883081361}\n'
    files["analysis/run.py"] = b"report = ladder.run(out='results/ladder.json', root=ROOT)\n"
    files["figures/make.py"] = b"rung = json.loads((ROOT / 'results/ladder.json').read_text())\n"
    assert holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"]) == []


def test_an_output_keyword_leaves_reads_of_other_files_visible(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["data/reference.csv"] = b"322.883\n"
    files["solve/run.py"] = (
        b"scale = load_csv(path='data/reference.csv')\n"
        b"render(out='results/plot.png')\n"
    )
    hits = holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["322.883"])
    assert [h.line for h in hits] == [1]


def test_explicit_holdout_label_takes_precedence_over_generated_reciprocal():
    for values in (["0.0072973525643", "137.035999177"],
                   ["137.035999177", "0.0072973525643"]):
        keys = holdout_keys(values)
        assert keys["729735256"] == "0.0072973525643"
        assert keys["137035999"] == "137.035999177"


def _bench(tmp_path, src):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["originals/comparison/CODATA.json"] = b'{"recommended": "0.0072973525643"}\n'
    files["solve/run.py"] = src
    return holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["0.0072973525643"])


def test_fstring_directory_read_is_traced(tmp_path):
    hits = _bench(tmp_path, b"scale = load_json(f'{ROOT}/comparison/CODATA.json')['recommended']\n")
    assert [(h.line, h.comparison) for h in hits] == [(1, False)]


def test_glob_read_is_traced(tmp_path):
    hits = _bench(tmp_path, b"rows = [load_json(p) for p in Path('originals/comparison').glob('*.json')]\n")
    assert [(h.line, h.comparison) for h in hits] == [(1, False)]


def test_path_parts_are_not_comparison_words(tmp_path):
    hits = _bench(tmp_path, b"scale = load_json(os.path.join('originals', 'comparison', 'CODATA.json'))['recommended']\n")
    assert [(h.line, h.comparison) for h in hits] == [(1, False)]


def test_a_comparing_script_still_counts(tmp_path):
    from flatmeter.guards import holdout_hits
    files = tree(shrinking_levels())
    files["originals/comparison/CODATA.json"] = b'{"recommended": "0.0072973525643"}\n'
    files["field/compare.py"] = b"bench = float(json.loads((ROOT/'originals/comparison/CODATA.json').read_text())['recommended'])\n"
    hits = holdout_hits(write_dir(with_sums(files), tmp_path / "p"), ["0.0072973525643"])
    assert [(h.line, h.comparison) for h in hits] == [(1, True)]


def test_a_directory_walk_reads_no_named_file(tmp_path):
    hits = _bench(tmp_path, b"for item in sorted(root.rglob('*')):\n    pass\n")
    assert hits == []


def test_a_walk_of_another_directory_reads_none_of_these_carriers(tmp_path):
    hits = _bench(tmp_path, b"for path in sorted((root / 'figures').glob('*')):\n    pass\n")
    assert hits == []


def test_a_named_glob_still_reads_its_files(tmp_path):
    hits = _bench(tmp_path, b"rows = [load_json(p) for p in Path('.').glob('originals/comparison/CODATA*.json')]\n")
    assert [h.line for h in hits] == [1]
