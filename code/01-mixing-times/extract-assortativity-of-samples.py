from collections import defaultdict
from pathlib import Path
import shutil
import subprocess
import sys


def compute_assortativity(edgelist_path: Path):
    """
    Two-pass algorithm - even more memory efficient.
    First pass: count degrees
    Second pass: compute assortativity
    """
    # First pass: compute degrees
    degree = defaultdict(int)
    num_edges = 0

    with edgelist_path.open('r') as f:
        for line in f:
            if line.startswith('#'):
                continue
            u, v = map(int, line.strip().split())
            degree[u] += 1
            degree[v] += 1
            num_edges += 1

    # Second pass: compute assortativity statistics
    sum_jk = 0
    sum_j_sq = 0
    sum_j = 0

    with edgelist_path.open('r') as f:
        for line in f:
            if line.startswith('#'):
                continue
            u, v = map(int, line.strip().split())

            j = degree[u]
            k = degree[v]

            sum_jk += j * k
            sum_j_sq += (j*j + k*k) / 2
            sum_j += (j + k) / 2

    M = num_edges
    numerator = sum_jk / M - (sum_j / M) ** 2
    denominator = sum_j_sq / M - (sum_j / M) ** 2

    return numerator / denominator if denominator != 0 else 0


def process_folder(folder: Path):

    subfolder_el = folder / "mixing-times" / "edgelists"
    if not subfolder_el.exists():
        return

    for file in sorted(subfolder_el.glob(f"{folder.name}-mixing-times-samples-*.tar.zst")):

        if file.stat().st_size == 0:
            continue

        edgelist_dir = subfolder_el / file.with_suffix("").stem
        if edgelist_dir.exists():
            continue

        subfolder_as = folder / "mixing-times" / "assortativity"
        subfolder_as.mkdir(parents=True, exist_ok=True)

        assortativity_path = subfolder_as / (file.with_suffix("").stem + "-assortativity.txt")
        if not assortativity_path.exists():

            with assortativity_path.open("w") as assortativity_f:

                print(file.name)

                subprocess.run(
                    ["tar", "--zst", "-xf", str(file), "-C", str(subfolder_el)],
                    check=True
                )

                for edgelist_file in sorted(edgelist_dir.glob(f"{folder.name}-*-edgelist.txt")):
                    assortativity_f.write("{:.6f}".format(compute_assortativity(edgelist_file)))
                    assortativity_f.write("\n")

                if edgelist_dir.exists():
                    shutil.rmtree(edgelist_dir)


def main():

    if len(sys.argv) != 2:
        print("Usage: python extract-assortativity-of-samples.py <graph_name>")
        sys.exit(1)

    root       = Path(__file__).parent.parent.parent
    data_dir   = root / "data" / "raw-results"
    graph_name = sys.argv[1]

    folder = data_dir / graph_name
    if not folder.is_dir():
        print(f"Error: graph folder '{folder}' does not exist.")
        sys.exit(1)

    process_folder(folder)


if __name__ == "__main__":
    main()
