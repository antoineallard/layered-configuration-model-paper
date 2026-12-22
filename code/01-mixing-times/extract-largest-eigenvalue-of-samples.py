from pathlib import Path
import shutil
import subprocess

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import eigsh, ArpackNoConvergence


def compute_largest_eigenvalue(edgelist_path: Path, dense_threshold: int = 100) -> float:
    """
    Largest eigenvalue of the (symmetric, unweighted) adjacency matrix.

    The edge list is loaded once into two integer arrays (u, v) rather than a
    dense matrix, so memory stays proportional to the number of edges. For
    small graphs a dense eigensolver is used directly (ARPACK's Lanczos
    iteration can be unreliable on tiny sparse matrices); larger graphs use
    scipy's ARPACK-based eigsh, which converges to the dominant eigenvalue in
    far fewer matrix-vector products than plain power iteration.
    """
    edges_u = []
    edges_v = []
    max_node = -1

    with edgelist_path.open('r') as f:
        for line in f:
            if line.startswith('#'):
                continue
            u, v = map(int, line.strip().split())
            edges_u.append(u)
            edges_v.append(v)
            if u > max_node:
                max_node = u
            if v > max_node:
                max_node = v

    if max_node < 0:
        return 0.0

    n = max_node + 1
    u_arr = np.asarray(edges_u, dtype=np.int64)
    v_arr = np.asarray(edges_v, dtype=np.int64)

    if n <= dense_threshold:
        A = np.zeros((n, n))
        A[u_arr, v_arr] = 1.0
        A[v_arr, u_arr] = 1.0
        return float(np.linalg.eigvalsh(A)[-1])

    # Build the symmetric sparse adjacency matrix (each edge contributes both directions)
    rows = np.concatenate([u_arr, v_arr])
    cols = np.concatenate([v_arr, u_arr])
    data = np.ones(len(rows))
    A = csr_matrix((data, (rows, cols)), shape=(n, n))

    try:
        eigenvalue = eigsh(A, k=1, which='LA', return_eigenvectors=False)[0]
    except ArpackNoConvergence:
        # Fall back to a dense solve rather than fail the whole sample
        eigenvalue = np.linalg.eigvalsh(A.toarray())[-1]

    return float(eigenvalue)



def main():

    root     = Path(__file__).parent.parent.parent
    data_dir = root / "data" / "raw-results"
    for folder in sorted(data_dir.iterdir()):
        if folder.is_dir():

            subfolder_el = folder / "mixing-times" / "edgelists"
            if subfolder_el.exists():
                for file in sorted(subfolder_el.glob(f"{folder.name}-mixing-times-samples-ccm-*.tar.zst")):

                    if file.stat().st_size == 0:
                        continue

                    edgelist_dir = subfolder_el / file.with_suffix("").stem
                    if edgelist_dir.exists():
                        continue

                    subfolder_ev = folder / "mixing-times" / "largest-eigenvalue"
                    subfolder_ev.mkdir(parents=True, exist_ok=True)

                    eigenvalue_path = subfolder_ev / (file.with_suffix("").stem + "-largest-eigenvalue.txt")
                    if not eigenvalue_path.exists():

                        with eigenvalue_path.open("w") as eigenvalue_f:

                            print(file.name)

                            subprocess.run(
                                ["tar", "--zst", "-xf", str(file), "-C", str(subfolder_el)],
                                check=True
                            )

                            for edgelist_file in sorted(edgelist_dir.glob(f"{folder.name}-*-edgelist.txt")):
                                eigenvalue_f.write("{:.6f}".format(compute_largest_eigenvalue(edgelist_file)))
                                eigenvalue_f.write("\n")

                            if edgelist_dir.exists():
                                shutil.rmtree(edgelist_dir)


if __name__ == "__main__":
    main()
