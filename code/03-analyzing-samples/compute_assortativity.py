"""
Degree-assortativity computation.

Antoine Allard
antoineallard.github.io
December 2025
"""

from collections import defaultdict


def compute_assortativity_from_edgelist(edgelist_file):
    """
    Two-pass algorithm - even more memory efficient.
    First pass: count degrees
    Second pass: compute assortativity
    """
    # First pass: compute degrees
    degree = defaultdict(int)
    num_edges = 0

    with open(edgelist_file, 'r') as f:
        for line in f:
            if line.startswith('#'):
                continue
            u, v = map(int, line.strip().split())
            degree[u] += 1
            degree[v] += 1
            num_edges += 1

    # Second pass: compute assortativity statistics
    sum_jk = 0
    sum_j_sq = 0
    sum_j = 0

    with open(edgelist_file, 'r') as f:
        for line in f:
            if line.startswith('#'):
                continue
            u, v = map(int, line.strip().split())

            j = degree[u]
            k = degree[v]

            sum_jk += j * k
            sum_j_sq += (j * j + k * k) / 2
            sum_j += (j + k) / 2

    M = num_edges
    numerator = sum_jk / M - (sum_j / M) ** 2
    denominator = sum_j_sq / M - (sum_j / M) ** 2

    return numerator / denominator if denominator != 0 else 0
