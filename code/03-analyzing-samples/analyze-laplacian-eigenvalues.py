"""
Computes properties derived from Laplacian eigenvalues (number of
connected components, number of spanning forests, spectral gap, total
effective resistance) for every (model, order) group of a graph.

Antoine Allard
antoineallard.github.io
December 2025

Usage: python analyze-laplacian-eigenvalues.py <graph_name>

Reads from the already-grouped <graph>-laplacian-eigenvalues-<model>-
<order>.tar.zst files produced by 01-launch-properties-calculation.py
(one archive per group), and writes one output file per property per
group - same "one final file per model/order" convention already used for
assortativity, etc.

Runs sequentially over every group in a single process - no parallelism
needed here, since these computations (loading precomputed eigenvalues
and doing simple numpy reductions) are cheap.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from properties_common import get_graph_folder


SOURCE_PROPERTY = "laplacian-eigenvalues"


def parse_group_archive_name(archive, graph_name, property_name):
    """
    Parses an already-grouped property archive's base name of the form
    <graph_name>-<property_name>-<model>-<order> into (model, order).

    ASSUMPTION: <order> doesn't itself contain hyphens.
    """
    base_name = archive.with_suffix("").stem
    prefix = f"{graph_name}-{property_name}-"
    if not base_name.startswith(prefix):
        raise ValueError(f"{base_name!r} doesn't start with expected prefix {prefix!r}")
    remainder = base_name[len(prefix):]
    model, order = remainder.rsplit("-", 1)
    return model, order


def main():
    if len(sys.argv) != 2:
        print("Usage: python analyze-laplacian-eigenvalues.py <graph_name>")
        sys.exit(1)

    graph_name = sys.argv[1]

    folder = get_graph_folder(graph_name)
    if not folder.is_dir():
        print(f"Graph folder not found: {folder}")
        sys.exit(1)

    source_dir = folder / "samples" / SOURCE_PROPERTY
    if not source_dir.exists():
        print(f"No '{SOURCE_PROPERTY}' folder found for graph '{graph_name}' - "
              f"run 01-launch-properties-calculation.py for it first.")
        sys.exit(1)

    # Fast, node-local scratch for extraction only.
    local_tmp_root = Path(os.environ.get("SLURM_TMPDIR", folder / "samples" / ".tmp-extract"))
    local_tmp_root.mkdir(parents=True, exist_ok=True)

    # Project-filesystem staging area - must be on the same filesystem as
    # the final outputs under samples/, since results get rename()'d there
    # (os.rename fails across filesystems, e.g. $SLURM_TMPDIR vs /project).
    project_tmp_root = folder / "samples" / ".tmp"
    project_tmp_root.mkdir(parents=True, exist_ok=True)

    for source_fname in sorted(source_dir.glob(f"{graph_name}-{SOURCE_PROPERTY}-*.tar.zst")):
        if source_fname.stat().st_size == 0:
            continue

        model, order = parse_group_archive_name(source_fname, graph_name, SOURCE_PROPERTY)

        outputs = {
            "number-of-connected-components":
                folder / "samples" / "number-of-connected-components" /
                f"{graph_name}-number-of-connected-components-{model}-{order}.txt",
            "number-of-spanning-forests":
                folder / "samples" / "number-of-spanning-forests" /
                f"{graph_name}-number-of-spanning-forests-{model}-{order}.txt",
            "spectral-gap":
                folder / "samples" / "spectral-gap" /
                f"{graph_name}-spectral-gap-{model}-{order}.txt",
            "total-effective-resistance":
                folder / "samples" / "total-effective-resistance" /
                f"{graph_name}-total-effective-resistance-{model}-{order}.txt",
        }
        formats = {
            "number-of-connected-components": "{:d}",
            "number-of-spanning-forests": "{:.6e}",
            "spectral-gap": "{:.6e}",
            "total-effective-resistance": "{:.6e}",
        }

        missing = [name for name, path in outputs.items() if not path.exists()]
        if not missing:
            continue

        print(f"Processing {source_fname.name} (needed for: {', '.join(missing)})")

        extract_dir = Path(tempfile.mkdtemp(prefix=f"{graph_name}-{model}-{order}-", dir=str(local_tmp_root)))
        try:
            subprocess.run(
                ["tar", "--zst", "-xf", str(source_fname), "-C", str(extract_dir)],
                check=True,
            )

            # The archive nests files under per-original-archive-id
            # subfolders, so this needs to search recursively.
            npy_files = sorted(extract_dir.rglob(f"*-{SOURCE_PROPERTY}.npy"))
            if not npy_files:
                print(f"  Warning: no *-{SOURCE_PROPERTY}.npy files found inside {source_fname.name}")
                continue

            results = {name: [] for name in missing}
            for npy_file in npy_files:
                eigenvalues = np.load(npy_file)

                if "number-of-connected-components" in results:
                    results["number-of-connected-components"].append(
                        int(np.sum(eigenvalues < 1e-12)))

                if "number-of-spanning-forests" in results:
                    results["number-of-spanning-forests"].append(
                        float(np.sum(np.log(eigenvalues[eigenvalues > 1e-12])) - np.log(len(eigenvalues))) )

                if "spectral-gap" in results:
                    results["spectral-gap"].append(
                        float(eigenvalues[eigenvalues > 1e-12].min()))

                if "total-effective-resistance" in results:
                    results["total-effective-resistance"].append(
                        float(len(eigenvalues) * np.sum(1.0 / eigenvalues[eigenvalues > 1e-12])))

            for name in missing:
                output_fname = outputs[name]
                output_fname.parent.mkdir(parents=True, exist_ok=True)

                fd, tmp_path_str = tempfile.mkstemp(prefix=output_fname.name + "-", dir=str(project_tmp_root))
                tmp_path = Path(tmp_path_str)
                with os.fdopen(fd, "w") as f:
                    for value in results[name]:
                        f.write(formats[name].format(value) + "\n")
                tmp_path.rename(output_fname)
                print(f"  Wrote {output_fname.name}")
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
