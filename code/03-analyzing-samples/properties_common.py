"""
Shared utilities: locating a graph's folder, parsing sample archive names
into their (model, order, id) components, and grouping archives by
(model, order).

Antoine Allard
antoineallard.github.io
December 2025
"""

from pathlib import Path


def get_graph_folder(graph_name):
    """
    Resolves the folder for a given graph.

    This is the ONE place that encodes where graph data lives on disk
    (currently data/raw-results/<graph_name>, two levels up from wherever
    these scripts are run from). If that location ever changes, this is
    the only function that needs to be updated.
    """
    base_dir = (Path.cwd().parents[1] / "data" / "raw-results").resolve()
    return base_dir / graph_name


def find_sample_archives(folder):
    """Yields the non-empty sample edgelist archives (.tar.zst) for a graph folder."""
    edgelists_dir = folder / "samples" / "edgelists"
    if edgelists_dir.exists():
        for archive in sorted(edgelists_dir.glob(f"{folder.name}-samples-*.tar.zst")):
            if archive.stat().st_size > 0:
                yield archive


def parse_archive_name(archive, graph_name):
    """
    Parses an archive's base name of the form
    <graph_name>-samples-<model>-<order>-<id> into (model, order, id).

    ASSUMPTION: <order> and <id> do NOT themselves contain hyphens, which
    is what lets them be split off from the right; <model> may contain
    hyphens freely. If your naming scheme puts hyphens in <order> or
    <id>, this needs to change.
    """
    base_name = archive.with_suffix("").stem  # strips the .zst, then the .tar
    prefix = f"{graph_name}-samples-"
    if not base_name.startswith(prefix):
        raise ValueError(f"{base_name!r} doesn't start with expected prefix {prefix!r}")

    remainder = base_name[len(prefix):]
    parts = remainder.rsplit("-", 2)
    if len(parts) != 3:
        raise ValueError(f"Couldn't parse model/order/id out of {remainder!r}")

    model, order, id_ = parts
    return model, order, id_


def _id_sort_key(id_):
    """Sorts numeric ids numerically ('2' before '10'), falls back to plain string sort otherwise."""
    return (0, int(id_)) if id_.isdigit() else (1, id_)


def find_groups(folder, graph_name):
    """Returns the sorted list of distinct (model, order) pairs among this graph's sample archives."""
    groups = set()
    for archive in find_sample_archives(folder):
        model, order, _id = parse_archive_name(archive, graph_name)
        groups.add((model, order))
    return sorted(groups)


def find_archives_for_group(folder, graph_name, model, order):
    """Returns [(id, archive_path), ...] for one (model, order) group, sorted by id."""
    matches = []
    for archive in find_sample_archives(folder):
        m, o, id_ = parse_archive_name(archive, graph_name)
        if m == model and o == order:
            matches.append((id_, archive))
    matches.sort(key=lambda pair: _id_sort_key(pair[0]))
    return matches


def get_accumulation_dir(folder, property_name, graph_name, model, order):
    """
    Where partial, per-archive results for one property/group are kept
    while a group's archives are still being worked through. Removed once
    the property is fully finalized for the group.
    """
    return folder / "samples" / ".accumulating" / property_name / f"{graph_name}-{property_name}-{model}-{order}"
