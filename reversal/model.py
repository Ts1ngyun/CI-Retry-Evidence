"""Attainable margin for terminal and ever-failure contrasts under fixed batch budgets."""

def capacity(counts, k):
    if len(counts) != 3 or not all(type(x) is int and x >= 0 for x in counts):
        raise ValueError('three nonnegative integer category sizes required')
    n = sum(counts)
    if type(k) is not int or not 0 <= k <= n:
        raise ValueError('a feasible integer budget is required')
    return tuple(min(k, n - k, x, n - x) for x in counts)


def maximum(batches):
    terminal = recovered = other = 0
    for counts, budget in batches:
        t, r, o = capacity(counts, budget)
        terminal += t
        recovered += r
        other += o
    return min(terminal, other, recovered // 2)
