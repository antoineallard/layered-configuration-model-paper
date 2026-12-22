"""
Registry of sample properties that can be computed.

Antoine Allard
antoineallard.github.io
December 2025

To add a new STANDALONE property (the common case - nothing else needs
what it computes):
  1. Write compute_<name>.py, exposing a function that takes an edgelist
     file path and returns either a single scalar ("scalar" kind) or an
     array ("array" kind, gets packaged as .npy files inside a .tar.zst).
  2. Add one entry to PROPERTIES below with "module"/"function" pointing
     at it.

To add a property that shares an expensive intermediate computation with
one or more OTHER properties (e.g. several measures all built on the
same distance matrix):
  1. Write compute_<family_name>.py, exposing a function that takes an
     edgelist file path and returns a dict of {property_name: value},
     one entry per property in the family (see compute_path_based_measures.py
     for an example - one distance-matrix computation, five outputs).
  2. Add one entry to FAMILIES below with "module"/"function" pointing at
     it.
  3. Add one entry per property to PROPERTIES as usual, but with
     "family": "<family_name>" instead of "module"/"function".

Either way, that's it: 01-launch-properties-calculation.py will
automatically submit a parallel SLURM job for it, compute-properties-for-
group.py will know how to run it (standalone or shared) and where to
write its output, whether it's requested on its own or alongside other
members of its family.

This module intentionally does NOT import numpy/scipy/rustworkx/etc. at
the top level, so that 01-launch-properties-calculation.py (which runs on
the login node, outside of any virtual environment) can safely import it
just to read off property names and resource hints. The actual compute
functions are only imported lazily, inside a SLURM job's own virtual
environment, via get_compute_function() / get_family_compute_function().
"""

import importlib


PROPERTIES = {
    "assortativity": {
        "kind": "scalar",  # one float per sample -> single text file, one line per sample
        "module": "compute_assortativity",
        "function": "compute_assortativity_from_edgelist",
    },
    "betweenness-centrality": {
        "kind": "array",  # one array per sample -> packaged .tar.zst of .npy files
        "module": "compute_betweenness_centrality",
        "function": "compute_betweenness_centrality_from_edgelist",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "laplacian-eigenvalues": {
        "kind": "array",
        "module": "compute_laplacian_eigenvalues",
        "function": "compute_eigenvalues_from_edgelist",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    # The five properties below are all derived from the same all-pairs
    # shortest-path distance matrix, which is by far the expensive part
    # of computing any of them - so instead of five independent
    # compute_<name>.py files each rebuilding that matrix, they share
    # one family (see FAMILIES below and compute_path_based_measures.py).
    # Whichever of the five is requested, the matrix is still built only
    # once per edgelist.
    "shortest-path-distribution": {
        "kind": "array",  # histogram: counts[k-1] = # of node pairs at distance k
        "family": "path-based-measures",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "average-shortest-path-length": {
        "kind": "scalar",
        "family": "path-based-measures",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "network-diameter": {
        "kind": "scalar",
        "family": "path-based-measures",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "eccentricity-distribution": {
        "kind": "array",  # histogram: counts[k] = # of nodes with eccentricity k
        "family": "path-based-measures",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "average-eccentricity": {
        "kind": "scalar",
        "family": "path-based-measures",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "closeness-centrality": {
        "kind": "array",  # one value per node
        "module": "compute_closeness_centrality",
        "function": "compute_closeness_centrality_from_edgelist",
        "resources": {"mem": "8000M", "time": "23:59:59"},
    },
    "eigenvector-centrality": {
        "kind": "array",  # one value per node
        "module": "compute_eigenvector_centrality",
        "function": "compute_eigenvector_centrality_from_edgelist",
    },
    "largest-component-size": {
        "kind": "scalar",
        "module": "compute_largest_component_size",
        "function": "compute_largest_component_size_from_edgelist",
    },
    # Both come from the "onion-decomposition" family (see FAMILIES below).
    "onion_layers": {
        "kind": "array",  # one value per node
        "family": "onion-decomposition",
        "resources": {"mem": "8000M", "time": "11:59:59"},
    },
    "coreness": {
        "kind": "array",  # one value per node
        "family": "onion-decomposition",
        "resources": {"mem": "8000M", "time": "11:59:59"},
    },
}


# Families: one shared compute function producing several PROPERTIES at
# once (see the docstring above). The function takes an edgelist file
# path and returns a dict of {property_name: value} covering every
# property listed as a member of that family - callers pick out just the
# member(s) they currently need.
FAMILIES = {
    "path-based-measures": {
        "module": "compute_path_based_measures",
        "function": "compute_path_based_measures_from_edgelist",
    },
    "onion-decomposition": {
        "module": "compute_onion_decomposition",
        "function": "compute_onion_decomposition_from_edgelist",
    },
}


def output_path_for_group(folder, property_name, graph_name, model, order):
    """Where the final, aggregated output for one property/group lives."""
    kind = PROPERTIES[property_name]["kind"]
    ext = "txt" if kind == "scalar" else "tar.zst"
    return folder / "samples" / property_name / f"{graph_name}-{property_name}-{model}-{order}.{ext}"


def get_family(property_name):
    """Returns the family name a property belongs to, or None if it's computed standalone."""
    return PROPERTIES[property_name].get("family")


def get_compute_function(property_name):
    """
    Lazily imports and returns the compute_*_from_edgelist function for a
    STANDALONE property (one with no "family"). For a property that
    belongs to a family, use get_family_compute_function() instead - its
    shared function returns a dict covering every member of the family,
    not a single value for just this one property.
    """
    info = PROPERTIES[property_name]
    if "family" in info:
        raise ValueError(
            f"{property_name!r} belongs to family {info['family']!r}; "
            f"use get_family_compute_function() instead of get_compute_function()."
        )
    module = importlib.import_module(info["module"])
    return getattr(module, info["function"])


def get_family_compute_function(family_name):
    """
    Lazily imports and returns a family's shared compute function. Unlike
    get_compute_function(), the returned function takes an edgelist file
    and returns a dict of {property_name: value} covering every property
    in the family at once.
    """
    info = FAMILIES[family_name]
    module = importlib.import_module(info["module"])
    return getattr(module, info["function"])
