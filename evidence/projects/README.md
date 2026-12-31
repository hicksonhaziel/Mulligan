# What happened on 32 projects?

Mulligan reproduced **11 of 20 published order dependencies** on the
installed worker. It proved the state change in **3 of those 11**.
Four pairs missed and five could not collect. In 12 additional test
modules, no failing test passed on its own. This is a selected sample.
It says little about the frequency of these bugs in other projects.

[Every result](data/summary.txt) · [Pinned inputs](sources.json) ·
[Worker](logs/host.txt) · [Plain controls](plain/projects) ·
[Repeat the experiment](repeat.md) · [Two follow-ups](followup.md)

Check the receipts and whole result table offline from the repository root.
This uses the Python 3.11+ standard library. It never imports the projects.

```sh
python3 evidence/projects/scripts/sample.py
```

## Twenty published pairs

For each selected repository we took the first detected victim in the
[iPFlakies table](https://github.com/ailen-wrx/ipflakies_artifact/blob/2aba916debf2ee8c1e0f09dea2a6b06ab8e626b4/summary/Minimized.csv)
with one Python predecessor. The [catalog](sources.json) lists the CSV row,
commit and two node IDs. We supplied that pair. This measures whether
the dependency repeats and whether a change can explain it. We did
not search a whole project to discover these pairs.

The victim must pass alone and when first. The predecessor must pass.
After it, the victim must fail. The search runs the victim alone 20
times, checks the prefix and confirms the same failure in five more
pairs with clean controls. That earns **found**. To earn **proved**, the
named change must also pass [undo and replay](../../docs/changes.md) five
times each. The three proved cases passed a cleanup in the original
two-test order. That covers just these pairs.

| Project and raw result | Outcome | What happened |
|---|---|---|
| [DotDot](logs/dotdot/result.jsonl) | Proved | `sys.path[0]` changed. Swapping the tests also broke the other test. |
| [PyGraph](logs/pygraph/result.jsonl) | Found | No stable readable change. |
| [PyJsonFriendly](logs/pyjsonfriendly/result.jsonl) | Found | No stable readable change. |
| [accessify](logs/accessify/result.jsonl) | Proved | `DISABLE_ACCESSIFY` appeared in the environment. |
| [colltools](logs/colltools/result.jsonl) | Found | The failure changed during the later state check. |
| [config-better](logs/config-better/result.jsonl) | Miss | The search could not confirm the original failure. |
| [configparse](logs/configparse/result.jsonl) | Miss | The predecessor failed. |
| [engfmt](logs/engfmt/collection.log) | No collection | The regular expression used a global flag inside the pattern. |
| [freezegun](logs/freezegun/collection.log) | No collection | The expected private `uuid` functions were missing. |
| [json-storage-manager](logs/json-storage-manager/result.jsonl) | Miss | The predecessor failed. |
| [ljson](logs/ljson/result.jsonl) | Found | The subset search reached its limit. |
| [logzero](logs/logzero/result.jsonl) | Found | No stable readable change. |
| [mdutils](logs/mdutils/result.jsonl) | Found | No tested change worked in both directions. |
| [observed](logs/observed/result.jsonl) | Found | No tested change worked in both directions. |
| [poly_decomp.py](logs/poly_decomp.py/result.jsonl) | Proved | The list `tests.test_poly_decomp.poly` changed. |
| [pythondi](logs/pythondi/result.jsonl) | Found | No stable readable change. |
| [six](logs/six/result.jsonl) | Miss | The predecessor failed. |
| [uberdict](logs/uberdict/collection.log) | No collection | `collections.Mapping` was missing. |
| [yamicache](logs/yamicache/collection.log) | No collection | `collections.MutableMapping` was missing. |
| [yunomi](logs/yunomi/collection.log) | No collection | `collections.MutableMapping` was missing. |

[A later run](followup.md) explained the missing directory in mdutils.
Grouping shared writes in ljson left a different failure on replay.
Those runs keep their own counts.

The [summary](data/summary.txt) counts the three proved pairs separately
from the eight found without proof. The five collection errors are exact
excerpts from the plain controls. Their [installed reports](logs) show
a pre-mark failure and retirement. They have zero returns and stay in
the denominator.

## Twelve release modules

We chose one module from each source distribution. Each ran in collection
order, reverse order and a shuffle with seed 17. Every failure or error
also got an individual trial. Skips and expected failures stay separate.

| Release and raw results | Test file | Items |
|---|---|---:|
| [tomli 2.5.0](logs/tomli/result.jsonl) | `tests/test_data.py` | 2 |
| [tomli-w 1.2.0](logs/tomli-w/result.jsonl) | `tests/test_valid.py` | 247 |
| [iniconfig 2.3.1](logs/iniconfig/result.jsonl) | `testing/test_iniconfig.py` | 54 |
| [platformdirs 4.16.0](logs/platformdirs/result.jsonl) | `tests/test_api.py` | 446 |
| [pluggy 1.7.0](logs/pluggy/result.jsonl) | `testing/test_hookcaller.py` | 23 |
| [colorama 0.4.6](logs/colorama/result.jsonl) | `colorama/tests/ansitowin32_test.py` | 23 |
| [packaging 26.4](logs/packaging/result.jsonl) | `tests/test_version.py` | 51,524 |
| [more-itertools 11.2.1](logs/more-itertools/result.jsonl) | `tests/test_recipes.py` | 145 |
| [humanize 4.17.0](logs/humanize/result.jsonl) | `tests/test_number.py` | 241 |
| [pathspec 1.1.1](logs/pathspec/result.jsonl) | `tests/test_05_pathspec.py` | 37 |
| [tabulate 0.10.0](logs/tabulate/result.jsonl) | `test/test_api.py` | 3 |
| [wcwidth 0.9.7](logs/wcwidth/result.jsonl) | `tests/test_clip.py` | 359 |

The [three orders](data/summary.txt) yielded 159,150 passes, 12 failures,
144 skips, six expected failures, no errors and no unexpected passes.
Packaging dominates the count. Its 5,072,165-byte record keeps every
node ID and every verdict so the order hashes can be checked. Four
Platformdirs tests failed in all three orders and alone. There is no
evidence here for a new order dependency in those modules.

## How much agreed with plain QEMU?

Each collected project ran one forward order in a separate unmarked
guest. [All 53,134 outcomes](data/summary.txt) matched by test ID. The
[Tomli-W names](plain/projects/tomli-w-names.json) were collected in a
different order. The checker verifies the full permutation before
matching IDs. The other 26 collections matched in order too.

Eight failing outcomes had different failure fingerprints between
boots. Four were in Platformdirs and one each in config-better, ljson,
observed and PyGraph. We can compare pass or fail across those machines.
A causal proof still requires the same fingerprint on the same mark.

The original sample used [853 returns, 280 full RAM checks](data/summary.txt).
A test order, even one with 51,524 items, is a single return. Every
[run directory](logs) contains the controller report, raw VMM lines
and an inventory audit.
