# Exact Set Cover Benchmark (Python)

[![make.fun](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918)
[![Rank](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918/xuli-lang/exact-set-cover/rank.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918)
[![Reward](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918/xuli-lang/exact-set-cover/reward.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918)

Entry for the [Exact Set Cover Benchmark (Python)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918) bounty on make.fun: given a batch of set cover instances, output the **exact** minimum number of subsets covering the universe `{0..U-1}` for each instance (or `-1` if impossible). Least CPU time wins among exact solutions.

## How to run

The grader runs the entry as `python3 -P -s main.py`, with one test file mounted at `/input/<id>.in`; the program writes its answers to `/output/<id>.out`. Locally the same behaviour is triggered with the `MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR` environment variables, and without them the program reads the batch from standard input and writes answers to standard output (the brief's format):

```bash
python3 main.py < sample_in.txt > sample_out.txt
```

Input format: line 1 is `T` (number of instances), then per instance a line `U M` followed by `M` lines, each `k` followed by `k` element indices. Output: one integer per line, in instance order.

## Algorithm

`main.py` (Python 3, standard library only) solves every instance exactly:

1. **Bitmask representation** — each subset is a Python `int` bitmask (U ≤ 40), so set operations are single machine-word ops.
2. **Preprocessing** — empty subsets and duplicates are dropped; a subset contained in another (*dominated*) can never belong to a minimum cover and is removed.
3. **Upper bound** — a greedy cover (repeatedly take the subset covering the most still-uncovered elements).
4. **Lower bounds** — the larger of `ceil(uncovered / largest set)` and a *packing bound*: a set of elements no two of which share a subset, each needing its own subset.
5. **Iterative deepening DFS** — try covers of size = lower bound, then +1, … until one is found, so the first success is provably optimal. Each search step applies:
   - *forced propagation*: an element covered by only one remaining subset forces that subset in;
   - *most-constrained branching*: branch on the uncovered element with the fewest candidate subsets, trying largest-coverage sets first;
   - *lower-bound pruning* and *memoisation* of failed `(uncovered-mask, sets-left)` states.

If the lower bound already equals the greedy upper bound, the answer is returned without any search. Impossible instances (some element in no subset) are detected immediately and answered `-1`.

## Verification

Tested against all four public examples in the kit (brief example, 40 edge instances, 61-instance practice batch, 60-instance large batch) with exact matches to the reference outputs, plus random instances cross-checked against a brute-force solver. See the repository history for the test runs.

## License

MIT — see [LICENSE](LICENSE).
