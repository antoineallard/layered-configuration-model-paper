"""
Computes every "path-based" sample property from a SINGLE all-pairs
shortest-path distance matrix per edgelist:
  - shortest-path-distribution
  - average-shortest-path-length
  - network-diameter
  - eccentricity-distribution
  - average-eccentricity

These five are grouped into one shared function, rather than five
independent compute_<property>.py files, because building the O(n^2)
distance matrix is by far the expensive part of all five, and it is
IDENTICAL for all of them - keeping them as separate properties would
mean paying that cost up to five times over for the same edgelist.
compute_path_based_measures_from_edgelist() below builds it once and
derives all five results from it.

This is a "family" in properties_registry.py: its members are still
requestable, priced, and stored as five independent properties (each
gets its own final output file under samples/<property>/), only the
underlying computation is shared. See get_family_compute_function() in
properties_registry.py and compute_family_for_archive() in
compute-properties-for-group.py for how the pipeline calls this.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np

from graph_common import build_graph_from_edgelist
import rustworkx as rx


def _compute_distance_matrix(edgelist_file):
    """
    All-pairs shortest-path length matrix (unweighted, BFS-based).
    Pairs of nodes in different connected components are set to np.inf
    (rather than rustworkx's default of 0), so that every measure below
    can tell "not connected" apart from an actual distance of 0 just by
    filtering on np.isfinite(...).
    """
    G = build_graph_from_edgelist(edgelist_file)
    n = len(G)
    if n == 0:
        return np.zeros((0, 0))

    D = np.array(rx.distance_matrix(G, null_value=np.inf))
    np.fill_diagonal(D, 0.0)  # distance to self is always 0, never "unreachable"
    return D


def _compute_eccentricities(D):
    """
    Per-node eccentricity: the largest FINITE shortest-path distance from
    that node to any other node, i.e. its eccentricity within its own
    connected component. Isolated nodes (or single-node graphs) get
    eccentricity 0.
    """
    if D.shape[0] == 0:
        return np.zeros(0)

    masked = np.where(np.isfinite(D), D, -np.inf)
    return masked.max(axis=1)


def compute_path_based_measures_from_edgelist(edgelist_file):
    """
    Returns a dict with all five path-based measures for one edgelist:

      "shortest-path-distribution": array where counts[k-1] = number of
          node pairs at shortest-path distance k (unreachable pairs
          excluded, not counted as distance 0)
      "average-shortest-path-length": mean distance over all pairs of
          nodes that are connected to each other
      "network-diameter": largest finite pairwise distance in the graph
      "eccentricity-distribution": array where counts[k] = number of
          nodes with eccentricity k
      "average-eccentricity": mean eccentricity over all nodes

    Callers (compute_family_for_archive in compute-properties-for-group.py)
    pick out only the specific keys they currently need.
    """
    D = _compute_distance_matrix(edgelist_file)
    n = D.shape[0]

    if n < 2:
        return {
            "shortest-path-distribution": np.zeros(1),
            "average-shortest-path-length": 0.0,
            "network-diameter": 0.0,
            "eccentricity-distribution": np.zeros(1) if n == 0 else np.zeros(1),
            "average-eccentricity": 0.0,
        }

    iu = np.triu_indices(n, k=1)
    pair_distances = D[iu]
    finite_pairs = pair_distances[np.isfinite(pair_distances)]

    if finite_pairs.size > 0:
        max_len = int(finite_pairs.max())
        spd = np.bincount(finite_pairs.astype(np.int64), minlength=max_len + 1)[1:]
        avg_spl = float(finite_pairs.mean())
        diameter = float(finite_pairs.max())
    else:
        spd = np.zeros(1)
        avg_spl = 0.0
        diameter = 0.0

    ecc = _compute_eccentricities(D)
    max_ecc = int(ecc.max())
    ecc_dist = np.bincount(ecc.astype(np.int64), minlength=max_ecc + 1)
    avg_ecc = float(ecc.mean())

    return {
        "shortest-path-distribution": spd,
        "average-shortest-path-length": avg_spl,
        "network-diameter": diameter,
        "eccentricity-distribution": ecc_dist,
        "average-eccentricity": avg_ecc,
    }
