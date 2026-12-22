"""
Size of the largest connected component.

Antoine Allard
antoineallard.github.io
December 2025
"""

import rustworkx as rx

from graph_common import build_graph_from_edgelist


def compute_largest_component_size_from_edgelist(edgelist_file):
    G = build_graph_from_edgelist(edgelist_file)
    if len(G) == 0:
        return 0.0

    components = rx.connected_components(G)
    return float(max(len(component) for component in components))
