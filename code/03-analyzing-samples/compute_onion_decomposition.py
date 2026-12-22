"""
Onion decomposition of a network (Hebert-Dufresne, Grochow and Allard,
Scientific Reports 6, 31708, 2016). Computes, for each node:
  - onion_layers: the layer of the node in the onion decomposition
  - coreness: the core number of the node in the k-core decomposition

Both are members of the "onion-decomposition" family (see
properties_registry.py), so each edgelist is read and turned into a graph
only once. Entry i of each array corresponds to node i.

The networks are assumed to have no self-loops.

Antoine Allard
antoineallard.github.io
December 2026
"""

import networkx as nx
import numpy as np


def compute_onion_decomposition_from_edgelist(edgelist_file):
    edges = np.loadtxt(edgelist_file, comments='#', dtype=np.int32, ndmin=2)
    if edges.size == 0:
        return {"onion_layers": np.zeros(0, dtype=np.int32),
                "coreness": np.zeros(0, dtype=np.int32)}

    # Same node set as graph_common.py: 0, ..., largest id in the edgelist.
    n = int(edges.max()) + 1
    G = nx.Graph()
    G.add_nodes_from(range(n))
    G.add_edges_from(edges.tolist())

    layers = nx.onion_layers(G)
    coreness = nx.core_number(G)

    return {
        "onion_layers": np.array([layers[i] for i in range(n)], dtype=np.int32),
        "coreness": np.array([coreness[i] for i in range(n)], dtype=np.int32),
    }
