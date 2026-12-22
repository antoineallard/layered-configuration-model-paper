"""
Shared helper for building a rustworkx graph from an edgelist file. Used
by every property that operates on the graph itself rather than a raw
edgelist (path-based measures, closeness centrality, eigenvector
centrality, largest component size).

This is a shared utility module, NOT itself a property - it is not
listed in properties_registry.py.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np
import rustworkx as rx


def build_graph_from_edgelist(edgelist_file):
    """Builds an (undirected, unweighted) rustworkx graph from an edgelist file."""
    edges = np.loadtxt(edgelist_file, comments='#', dtype=np.int32)
    if edges.size == 0:
        return rx.PyGraph()
    if edges.ndim == 1:
        edges = edges.reshape(1, -1)

    n = int(edges.max()) + 1
    G = rx.PyGraph()
    G.add_nodes_from(range(n))
    G.extend_from_edge_list([tuple(e) for e in edges.tolist()])
    return G
