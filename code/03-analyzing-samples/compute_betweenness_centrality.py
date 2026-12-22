"""
Betweenness centrality computation.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np
import rustworkx as rx


def compute_betweenness_centrality_from_edgelist(edgelist_file):
    edges = np.loadtxt(edgelist_file, comments='#', dtype=np.int32)
    n = int(edges.max()) + 1

    G = rx.PyGraph()
    G.add_nodes_from(range(n))
    G.extend_from_edge_list([tuple(e) for e in edges.tolist()])

    bc = rx.betweenness_centrality(G, normalized=False)
    return np.array([bc[i] for i in range(n)])
