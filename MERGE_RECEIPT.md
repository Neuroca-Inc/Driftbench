# Flatmeter 0.10.5 merge receipt

## Inputs

| Artifact | SHA-256 |
|---|---|
| Previously audited Flatmeter 0.10.2 | `41835a17627c35bcab48127aeac5e876b5abfdea5f05a6148a61c2f3ac6fb17d` |
| Justin's Flatmeter 0.10.4 upload | `9136e7995e8cdc9c89b2a4cfd7fcbf4fe29e31979845d67f3793b6be72cf505a` |
| Latched Lattice sealed archive | `ad9505d97c54575685b15cf9a8193c9c48cda1173849c69f01d93896b096c3f5` |
| Beacon 1.0.0 test input | `9bcfe896133f6dc2442228e258e178f5b6edf98ee2472fb6c8fe45d0322798d8` |

0.10.4 contains the audited 0.10.2 CLI, lineage, whole-object, and suggestion code unchanged. The merge retains those features and carries forward its measured-value trace. Four regression tests defend against a same-name output masking a held-out input, a write to a copied original masking its reader, a generated numerical coincidence becoming a leak, and a reciprocal alias masking the explicit benchmark label.

## Reproduce

From the extracted `flatmeter/` directory:

```sh
python -m pip install -e '.[dev]'
BEACON_SRC=/path/to/extracted/beacon python -m pytest -q

flatmeter read /path/to/Latched_Lattice_and_the_Field_of_Unit_Charge_20261202T075933Z.zip \
  --targets Z,Y,alpha --holdout '0.0072973525643,137.035999177,322.883' \
  --retired 'if a freedom persists, record its generator, scope and signed residual' \
  --retired 'produce the conjugate signed work freedom' --suggest 3
```

Supply `--vault /path/to/sealed-predecessors` to include available ancestors. Counts depend on the verified ancestors supplied. Fable's cited 29-package lineage and this replay use different archive sets.

The Latched Lattice trace locates one comparison read, `field/compare.py:19` from `originals/comparison/CODATA.json`. Source inspection places all candidate-row calculations above that read and the signed subtraction immediately below it, at line 20. Flatmeter produces a static trace; the source inspection is the evidence for this order. The field calculation still uses a calibrated electric input and leaves native physical α open.

## Executed checks

- Clean ZIP extraction: 114 pytest checks passed, including both Beacon integration tests.
- Installed CLI replay with the sealed Latched Lattice input: exactly one comparison hit at `field/compare.py:19`, zero additional holdout hits, 41 domains, and three partial comparisons. `read --suggest 3` returned three leads; `suggest --top 3 --per-lead 2 --beacon-out` exported six queries.
- Vault replay with five hash-matched predecessors: six reports, 32 new close numbers, all traced; body classified as advancing; same comparison location and count. The vault left 23 named ancestors unavailable, so this is a partial lineage replay.
