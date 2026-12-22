"""
Eigenvector centrality computation.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np
import rustworkx as rx

from graph_common import build_graph_from_edgelist


def compute_eigenvector_centrality_from_edgelist(edgelist_file):
    G = build_graph_from_edgelist(edgelist_file)
    n = len(G)
    if n == 0:
        return np.zeros(0)

    # max_iter/tol left at rustworkx's defaults elsewhere in the pipeline;
    # bumped here since power iteration can need more steps on samples
    # with near-degenerate leading eigenvalues. Raises rx.FailedToConverge
    # if it still doesn't settle, which will surface as a failed task.
    ec = rx.eigenvector_centrality(G, max_iter=10000)
    return np.array([ec[i] for i in range(n)])
