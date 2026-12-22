"""
Computes one or more properties for a single (model, order) group of one
graph's samples, producing ONE aggregated output per property that covers
every archive (id) belonging to that group.

Antoine Allard
antoineallard.github.io
December 2025

Usage: python compute-properties-for-group.py <graph_name> <model> <order> [property ...]

Design:
  - Archives are processed ONE AT A TIME: extract -> compute every
    requested property that's still missing for it -> delete -> move to
    the next archive. Only one archive is ever decompressed at once for
    this (graph, model, order) group.
  - Since one SLURM job/array-task handles one whole group, the number of
    folders open at once for a given graph is bounded by how many of that
    graph's groups currently have a task running - controlled directly by
    the array's throttle (e.g. --array=1-N%1 in the launcher for exactly
    one group, hence one open folder, per graph at a time).
  - All requested properties are computed from the SAME extraction, so
    decompression cost is paid once, not once per property. Some
    properties additionally share an expensive intermediate computation
    with each other (a "family" - see properties_registry.py); those are
    also computed together, once per edgelist, rather than once per
    property (see compute_family_for_archive()).
  - Fully resumable at archive granularity: each archive's per-property
    result is written to a private staging location and only made visible
    via an atomic rename() once complete. If the job runs out of walltime
    partway through, re-running the exact same command later skips every
    archive that already has a result and continues with what's left.
  - Once every archive in the group has a result for a given property,
    those per-archive results are packaged into that property's single
    final output for the group, and the accumulation directory is removed.

IMPORTANT file-count note: DRAC project filesystems enforce a file-COUNT
quota (500,000 files by default) on top of the storage-size quota, and it
counts every file/directory sitting in the accumulation area while a
group is still in progress - not just final outputs. An array-kind
property's per-archive result is therefore stored as ONE .npz file (one
named array per edgelist inside it), never as a directory of loose .npy
files: with N archives and M edgelists per archive, that's the difference
between N files and N*M files sitting on the quota'd filesystem for the
whole duration of the group's run, per array-kind property requested.
With several array-kind properties requested together (which is now the
default - see properties_registry.py), the *M directory-of-files version
blows through the 500k quota very quickly; the single-.npz-per-archive
version does not, since it removes the M factor entirely.

IMPORTANT filesystem note: os.rename() (which Path.rename() uses) only
works WITHIN a single filesystem - it fails with "Invalid cross-device
link" if source and destination are on different mounts. On DRAC,
$SLURM_TMPDIR is node-local scratch, while graph data lives on the
project filesystem - two different filesystems. So there are two
separate temp roots here, used for two different purposes:
  - `local_tmp_root` (= $SLURM_TMPDIR if set): used for extracting an
    archive's contents (read then deleted) AND for re-expanding a
    property's per-archive .npz files back into .npy at finalize time
    (read then tar'd then deleted) - nothing in either case is ever
    rename()'d anywhere, so it's fine that it's a different filesystem,
    and it means neither step counts against the project filesystem's
    file-count quota, even briefly.
  - `project_tmp_root` (always a subfolder of the graph's own samples/
    directory, i.e. always on the SAME filesystem as the final outputs):
    used for every staging file that later gets rename()'d into permanent
    storage (accumulation markers, and the final per-group outputs). This
    is what makes the atomic-rename trick actually work.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from properties_common import get_graph_folder, find_archives_for_group, get_accumulation_dir
from properties_registry import (
    PROPERTIES, output_path_for_group, get_compute_function, get_family, get_family_compute_function,
)


def scalar_marker(accumulation_dir, id_):
    """A single archive's scalar results: one text file, one line per edgelist."""
    return accumulation_dir / f"{id_}.txt"


def array_marker(accumulation_dir, id_):
    """
    A single archive's array results: ONE .npz file containing one named
    array per edgelist (NOT a directory of separate .npy files - see the
    IMPORTANT file-count note in the module docstring above for why).
    """
    return accumulation_dir / f"{id_}.npz"


def is_done(kind, accumulation_dir, id_):
    marker = scalar_marker(accumulation_dir, id_) if kind == "scalar" else array_marker(accumulation_dir, id_)
    return marker.exists()


def _write_scalar_marker(lines, dest_marker, project_tmp_root):
    """Writes lines to a temp file (same filesystem as dest_marker), then renames atomically."""
    fd, tmp_path_str = tempfile.mkstemp(prefix=dest_marker.name + "-", dir=str(project_tmp_root))
    tmp_path = Path(tmp_path_str)
    try:
        with os.fdopen(fd, "w") as f:
            f.writelines(lines)
        tmp_path.rename(dest_marker)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _write_array_marker(arrays, dest_marker, project_tmp_root):
    """
    Writes a dict of {name: array} to a single .npz file (temp file, same
    filesystem as dest_marker), then renames atomically. One file for
    however many arrays this archive has, instead of one file per array.
    """
    fd, tmp_path_str = tempfile.mkstemp(prefix=dest_marker.name + "-", dir=str(project_tmp_root))
    tmp_path = Path(tmp_path_str)
    try:
        with os.fdopen(fd, "wb") as f:
            np.savez(f, **arrays)
        tmp_path.rename(dest_marker)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def compute_scalar_for_archive(edgelist_files, compute_fn, dest_marker, project_tmp_root):
    lines = [f"{compute_fn(edgelist_file):.6f}\n" for edgelist_file in edgelist_files]
    _write_scalar_marker(lines, dest_marker, project_tmp_root)


def compute_array_for_archive(edgelist_files, compute_fn, property_name, dest_marker, project_tmp_root):
    arrays = {
        edgelist_file.name.removesuffix("-edgelist.txt") + f"-{property_name}": compute_fn(edgelist_file)
        for edgelist_file in edgelist_files
    }
    _write_array_marker(arrays, dest_marker, project_tmp_root)


def compute_family_for_archive(edgelist_files, family_fn, members, accumulation_dirs, id_, project_tmp_root):
    """
    Like compute_scalar_for_archive() / compute_array_for_archive(), but
    for a whole family of properties at once: family_fn is called ONCE
    per edgelist file (instead of once per property), returning a dict
    covering every family member; each requested member's results are
    then buffered across all edgelist_files and written out with its own
    atomic rename() at the end - exactly as if it had been computed
    standalone, so per-property resumability is unaffected: a crash
    partway through leaves every already-finished member's marker
    (from a previous run) untouched, and no partial marker is ever
    visible for the member that was in progress.
    """
    scalar_members = [p for p in members if PROPERTIES[p]["kind"] == "scalar"]
    array_members = [p for p in members if PROPERTIES[p]["kind"] == "array"]

    scalar_lines = {p: [] for p in scalar_members}
    array_results = {p: {} for p in array_members}  # property -> {name: array}

    for edgelist_file in edgelist_files:
        results = family_fn(edgelist_file)
        base_name = edgelist_file.name.removesuffix("-edgelist.txt")
        for p in scalar_members:
            scalar_lines[p].append(f"{results[p]:.6f}\n")
        for p in array_members:
            array_results[p][f"{base_name}-{p}"] = results[p]

    for p in scalar_members:
        _write_scalar_marker(scalar_lines[p], scalar_marker(accumulation_dirs[p], id_), project_tmp_root)
    for p in array_members:
        _write_array_marker(array_results[p], array_marker(accumulation_dirs[p], id_), project_tmp_root)


def finalize_scalar(accumulation_dir, output_fname, ids, project_tmp_root):
    fd, tmp_path_str = tempfile.mkstemp(prefix=output_fname.name + "-", dir=str(project_tmp_root))
    tmp_path = Path(tmp_path_str)
    with os.fdopen(fd, "w") as out_f:
        for id_ in ids:
            with open(scalar_marker(accumulation_dir, id_)) as in_f:
                out_f.write(in_f.read())
    tmp_path.rename(output_fname)


def finalize_array(accumulation_dir, output_fname, ids, project_tmp_root, local_tmp_root):
    """
    Re-expands each archive's single .npz marker back into individual
    .npy files, then packages all of them into ONE final tar.zst for the
    whole group - preserving the same one-.npy-per-edgelist layout inside
    the final archive that downstream code already expects, even though
    each archive's intermediate storage is a single .npz file. This
    re-expansion happens on node-local scratch (local_tmp_root) rather
    than the project filesystem, and nothing in it is ever rename()'d
    anywhere - so, like archive extraction, it never touches the project
    filesystem's file-count quota, not even briefly.
    """
    staging_dir = Path(tempfile.mkdtemp(prefix=f"{output_fname.stem}-finalize-", dir=str(local_tmp_root)))
    try:
        for id_ in ids:
            with np.load(array_marker(accumulation_dir, id_)) as npz:
                for name in npz.files:
                    np.save(staging_dir / f"{name}.npy", npz[name])

        npy_files = sorted(staging_dir.glob("*.npy"))

        fd, tmp_path_str = tempfile.mkstemp(prefix=output_fname.name + "-", dir=str(project_tmp_root))
        os.close(fd)
        tmp_path = Path(tmp_path_str)
        tmp_path.unlink()  # tar refuses to write to an already-existing (empty) file target cleanly; just need the name

        subprocess.run(
            ["tar", "--zst", "-cf", str(tmp_path), "-C", str(staging_dir)]
            + [f.name for f in npy_files],
            check=True,
        )
        tmp_path.rename(output_fname)
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


def main():
    if len(sys.argv) < 4:
        print("Usage: python compute-properties-for-group.py <graph_name> <model> <order> [property ...]")
        sys.exit(1)

    graph_name, model, order = sys.argv[1], sys.argv[2], sys.argv[3]
    properties = sys.argv[4:] or list(PROPERTIES)

    unknown = [p for p in properties if p not in PROPERTIES]
    if unknown:
        print(f"Unknown propert{'y' if len(unknown) == 1 else 'ies'}: {', '.join(unknown)}")
        print(f"Known properties: {', '.join(PROPERTIES)}")
        sys.exit(1)

    folder = get_graph_folder(graph_name)
    if not folder.is_dir():
        print(f"Graph folder not found: {folder}")
        sys.exit(1)

    archives = find_archives_for_group(folder, graph_name, model, order)
    if not archives:
        print(f"No archives found for graph={graph_name} model={model} order={order}")
        sys.exit(1)

    all_ids = [id_ for id_, _archive in archives]

    # Skip any property whose FINAL output for this whole group already exists.
    active_properties = [
        p for p in properties
        if not output_path_for_group(folder, p, graph_name, model, order).exists()
    ]
    if not active_properties:
        print(f"All requested properties already computed for {graph_name}/{model}/{order}")
        return

    print(f"Group {graph_name}/{model}/{order}: {len(archives)} archive(s); "
          f"computing: {', '.join(active_properties)}")

    # Fast, node-local scratch for extraction only - never has anything
    # rename()'d out of it, so it's fine that it's a different filesystem.
    local_tmp_root = Path(os.environ.get("SLURM_TMPDIR", folder / "samples" / ".tmp-extract"))
    local_tmp_root.mkdir(parents=True, exist_ok=True)

    # Project-filesystem staging area - MUST be on the same filesystem as
    # samples/ itself, since everything staged here gets rename()'d into
    # permanent storage under samples/.
    project_tmp_root = folder / "samples" / ".tmp"
    project_tmp_root.mkdir(parents=True, exist_ok=True)

    accumulation_dirs = {
        p: get_accumulation_dir(folder, p, graph_name, model, order) for p in active_properties
    }
    for d in accumulation_dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    for id_, archive in archives:
        pending = [
            p for p in active_properties
            if not is_done(PROPERTIES[p]["kind"], accumulation_dirs[p], id_)
        ]
        if not pending:
            continue  # every active property already has a result for this archive

        # Standalone properties each get their own compute_fn call per
        # edgelist, as before. Properties that belong to a family are
        # grouped by family instead, so their shared expensive
        # computation (e.g. a distance matrix) runs once per edgelist
        # rather than once per property - see compute_family_for_archive().
        pending_standalone = [p for p in pending if get_family(p) is None]
        pending_by_family = {}
        for p in pending:
            family = get_family(p)
            if family is not None:
                pending_by_family.setdefault(family, []).append(p)

        print(f"  Extracting {archive.name} (needed for: {', '.join(pending)})")
        extract_dir = Path(tempfile.mkdtemp(prefix=f"{id_}-", dir=str(local_tmp_root)))
        try:
            subprocess.run(
                ["tar", "--zst", "-xf", str(archive), "-C", str(extract_dir)],
                check=True,
            )
            base_name = archive.with_suffix("").stem
            edgelists_subdir = extract_dir / base_name
            edgelist_files = sorted(edgelists_subdir.glob("*-edgelist.txt"))

            for property_name in pending_standalone:
                compute_fn = get_compute_function(property_name)
                kind = PROPERTIES[property_name]["kind"]
                accumulation_dir = accumulation_dirs[property_name]

                if kind == "scalar":
                    compute_scalar_for_archive(
                        edgelist_files, compute_fn, scalar_marker(accumulation_dir, id_), project_tmp_root,
                    )
                else:
                    compute_array_for_archive(
                        edgelist_files, compute_fn, property_name,
                        array_marker(accumulation_dir, id_), project_tmp_root,
                    )

            for family, members in pending_by_family.items():
                family_fn = get_family_compute_function(family)
                compute_family_for_archive(
                    edgelist_files, family_fn, members, accumulation_dirs, id_, project_tmp_root,
                )
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)

    # Finalize any property for which every archive in the group now has a result.
    for property_name in active_properties:
        kind = PROPERTIES[property_name]["kind"]
        accumulation_dir = accumulation_dirs[property_name]

        if not all(is_done(kind, accumulation_dir, id_) for id_ in all_ids):
            print(f"  {property_name}: not every archive processed yet (job likely ran "
                  f"out of walltime) - re-run the same command to resume.")
            continue

        output_fname = output_path_for_group(folder, property_name, graph_name, model, order)
        output_fname.parent.mkdir(parents=True, exist_ok=True)
        print(f"  Finalizing {property_name} -> {output_fname.name}")

        if kind == "scalar":
            finalize_scalar(accumulation_dir, output_fname, all_ids, project_tmp_root)
        else:
            finalize_array(accumulation_dir, output_fname, all_ids, project_tmp_root, local_tmp_root)

        shutil.rmtree(accumulation_dir, ignore_errors=True)
        try:
            accumulation_dir.parent.rmdir()  # remove the per-property parent dir if now empty
        except OSError:
            pass  # not empty (other groups for this property still in progress) - fine


if __name__ == "__main__":
    main()
