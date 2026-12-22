"""
Closeness centrality computation.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np
import rustworkx as rx

from graph_common import build_graph_from_edgelist


def compute_closeness_centrality_from_edgelist(edgelist_file):
    G = build_graph_from_edgelist(edgelist_file)
    n = len(G)
    if n == 0:
        return np.zeros(0)

    cc = rx.closeness_centrality(G)
    return np.array([cc[i] for i in range(n)])
