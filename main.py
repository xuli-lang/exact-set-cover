#!/usr/bin/env python3
"""Exact Set Cover Benchmark (Python) - make.fun entry.

Reads a batch of set cover instances from /input/<id>.in (or, when run
locally without that directory, from standard input) and writes the exact
minimum number of subsets covering the universe for each instance, one
integer per line, to /output/<id>.out (or standard output).

Algorithm (exact, deterministic):
  * bitmask representation (Python ints, U <= 40)
  * preprocessing: drop empty subsets, deduplicate, drop dominated subsets
    (a subset contained in another can never be part of a minimum cover)
  * greedy cover for a tight upper bound
  * lower bound: max(ceil(remaining / largest set), packing bound - a set
    of elements no two of which share a subset, each needing its own set)
  * iterative deepening depth-first search from the lower bound upward,
    with forced-element propagation (an element covered by only one
    remaining subset forces that subset), most-constrained-element
    branching, ceil lower-bound pruning, dominance filtering among the
    branching candidates, and memoisation of failed uncovered masks
    (kept across deepening levels). Each search node does a single
    fused pass over the sets and elements instead of rescanning them.
  * the upper bound comes from a greedy cover plus a few seeded
    randomised greedy restarts, which sometimes close the gap to the
    lower bound and skip the search entirely.
"""

import os
import sys

# ---------------------------------------------------------------- I/O

def find_io():
    """Return (input_path, output_path) for grader file mode, or
    (None, None) to use stdin/stdout (local brief-style runs)."""
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    except OSError:
        return None, None
    if not names:
        return None, None
    name = names[0]
    stem = name[:-3]
    return os.path.join(in_dir, name), os.path.join(out_dir, stem + ".out")


def read_cases(data):
    nums = list(map(int, data.split()))
    if not nums:
        return []
    t = nums[0]
    pos = 1
    cases = []
    for _ in range(t):
        u, m = nums[pos], nums[pos + 1]
        pos += 2
        sets = []
        for _ in range(m):
            k = nums[pos]
            pos += 1
            mask = 0
            for _ in range(k):
                mask |= 1 << nums[pos]
                pos += 1
            sets.append(mask)
        cases.append((u, sets))
    return cases


# ------------------------------------------------------------- solver

def greedy_cover(uncovered, sets):
    """Greedy cover size for `uncovered` using `sets`; None if impossible."""
    left = uncovered
    used = 0
    while left:
        best = 0
        best_gain = 0
        for s in sets:
            g = (s & left).bit_count()
            if g > best_gain:
                best_gain = g
                best = s
        if best_gain == 0:
            return None
        left &= ~best
        used += 1
    return used


def greedy_cover_variant(uncovered, sets, elem_mask, seed):
    """Seeded randomised greedy: ties broken by a fixed pseudo-random
    priority, so repeated runs explore different covers deterministically."""
    left = uncovered
    used = 0
    rnd = seed
    while left:
        best = 0
        best_key = None
        for i, s in enumerate(sets):
            g = (s & left).bit_count()
            if g == 0:
                continue
            # deterministic pseudo-random tie-break
            rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF
            key = (g, rnd)
            if best_key is None or key > best_key:
                best_key = key
                best = s
        if best_key is None:
            return None
        left &= ~best
        used += 1
    return used


def packing_bound(uncovered, elem_mask, sets):
    """Max number of uncovered elements no two of which share a subset.

    Each such element needs a distinct subset in any cover, so the count
    is a lower bound. Greedy: repeatedly take an uncovered element and
    discard every element sharing a subset with it.
    """
    left = uncovered
    bound = 0
    while left:
        b = left & -left
        e = b.bit_length() - 1
        bound += 1
        blocked = b
        cm = elem_mask[e]
        while cm:
            cb = cm & -cm
            blocked |= sets[cb.bit_length() - 1]
            cm ^= cb
        left &= ~blocked
    return bound


class Solver:
    def __init__(self, u, sets):
        self.u = u
        self.full = (1 << u) - 1
        # drop empty subsets and duplicates
        uniq = sorted({s for s in sets if s}, key=lambda s: -s.bit_count())
        # drop dominated subsets: s is useless if some kept set contains it
        kept = []
        for s in uniq:
            dominated = False
            for k in kept:
                if s | k == k:  # s subset of k
                    dominated = True
                    break
            if not dominated:
                kept.append(s)
        self.sets = kept
        # element -> bitmask over set indices containing it
        self.elem_mask = [0] * u
        for i, s in enumerate(kept):
            m = s
            while m:
                b = m & -m
                self.elem_mask[b.bit_length() - 1] |= 1 << i
                m ^= b
        # failed[uncovered] = largest k with which it was proven uncoverable
        self.failed = {}

    def ceil_bound(self, uncovered):
        """ceil(uncovered elements / largest per-set gain); inf if stuck."""
        n = uncovered.bit_count()
        biggest = 0
        for s in self.sets:
            g = (s & uncovered).bit_count()
            if g > biggest:
                biggest = g
        if biggest == 0:
            return 1 << 30
        return -(-n // biggest)

    def lower_bound(self, uncovered):
        """Root lower bound: max of ceil bound and packing bound."""
        if not uncovered:
            return 0
        cb = self.ceil_bound(uncovered)
        pack = packing_bound(uncovered, self.elem_mask, self.sets)
        return cb if cb > pack else pack

    def can_cover(self, uncovered, k):
        """True iff `uncovered` can be covered with at most k sets.

        One fused pass per node computes the useful-set mask, the ceil
        lower bound, forced elements and the branching element, instead
        of rescanning the sets and elements several times.
        """
        sets = self.sets
        elem_mask = self.elem_mask
        failed = self.failed
        while True:
            if not uncovered:
                return True
            if k == 0:
                return False
            prev = failed.get(uncovered)
            if prev is not None and prev >= k:
                return False
            # fused pass over sets: useful mask + largest per-set gain
            um = 0
            biggest = 0
            for i, s in enumerate(sets):
                g = (s & uncovered).bit_count()
                if g:
                    um |= 1 << i
                    if g > biggest:
                        biggest = g
            if biggest == 0:
                if prev is None or k > prev:
                    failed[uncovered] = k
                return False
            if -(-uncovered.bit_count() // biggest) > k:
                if prev is None or k > prev:
                    failed[uncovered] = k
                return False
            # single pass over uncovered elements: forced / min candidates
            best_c = 1 << 30
            best_mask = 0
            forced = -1
            m = uncovered
            while m:
                b = m & -m
                e = b.bit_length() - 1
                m ^= b
                cm = elem_mask[e] & um
                if not cm:
                    if prev is None or k > prev:
                        failed[uncovered] = k
                    return False
                c = cm.bit_count()
                if c == 1:
                    forced = (cm & -cm).bit_length() - 1
                    break
                if c < best_c:
                    best_c = c
                    best_mask = cm
                    if c == 2:
                        break  # 1 is forced, so 2 is the best possible
            if forced >= 0:
                uncovered &= ~sets[forced]
                k -= 1
                continue
            break
        # branch on the element with the fewest candidate sets;
        # drop dominated candidates (one whose uncovered part is
        # contained in another candidate's is never needed)
        cands = []
        cm = best_mask
        while cm:
            b = cm & -cm
            i = b.bit_length() - 1
            cm ^= b
            cands.append((sets[i] & uncovered, i))
        keep = []
        for idx, (part, i) in enumerate(cands):
            dominated = False
            for jdx, (other, j) in enumerate(cands):
                # strictly larger, or identical but earlier: keeps one of
                # each set of identical candidates instead of dropping all
                if idx != jdx and part | other == other and (
                        other != part or jdx < idx):
                    dominated = True
                    break
            if not dominated:
                keep.append((-part.bit_count(), i))
        keep.sort()
        for _, i in keep:
            if self.can_cover(uncovered & ~sets[i], k - 1):
                return True
        prev = failed.get(uncovered)
        if prev is None or k > prev:
            failed[uncovered] = k
        return False

    def solve(self):
        union = 0
        for s in self.sets:
            union |= s
        if union != self.full:
            return -1
        if not self.sets:
            return -1 if self.full else 0
        for s in self.sets:
            if s == self.full:
                return 1
        ub = greedy_cover(self.full, self.sets)
        if ub is None:
            return -1
        lb = self.lower_bound(self.full)
        if lb >= ub:
            return ub
        # a few seeded randomised greedy runs can tighten the upper bound
        # and occasionally close the gap to the lower bound entirely
        for seed in range(1, 13):
            v = greedy_cover_variant(self.full, self.sets, self.elem_mask,
                                     0x9E3779B9 + seed * 7919)
            if v is not None and v < ub:
                ub = v
                if ub <= lb:
                    break
        if lb >= ub:
            return ub
        for k in range(lb, ub):
            if self.can_cover(self.full, k):
                return k
        return ub


def solve_case(u, sets):
    return Solver(u, sets).solve()


# ---------------------------------------------------------------- main

def main():
    in_path, out_path = find_io()
    if in_path is None:
        data = sys.stdin.buffer.read().decode("utf-8", "replace")
    else:
        with open(in_path, "rb") as f:
            data = f.read().decode("utf-8", "replace")
    cases = read_cases(data)
    answers = [str(solve_case(u, sets)) for u, sets in cases]
    out = "\n".join(answers)
    if answers:
        out += "\n"
    if out_path is None:
        sys.stdout.write(out)
    else:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
