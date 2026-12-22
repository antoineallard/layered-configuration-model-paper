"""
Laplacian eigenvalues computation.

Antoine Allard
antoineallard.github.io
December 2025
"""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import eigsh


def read_laplacian(edgelist_file):
    edges = np.loadtxt(edgelist_file, comments='#', dtype=np.int32)
    u, v = edges[:, 0], edges[:, 1]

    n = edges.max() + 1
    degree = np.bincount(np.concatenate([u, v]), minlength=n)

    rows = np.concatenate([u, v, np.arange(n)])
    cols = np.concatenate([v, u, np.arange(n)])
    data = np.concatenate([-np.ones(2 * len(u), dtype=np.float64), degree.astype(np.float64)])

    return csr_matrix((data, (rows, cols)), shape=(n, n)), n


def compute_eigenvalues_from_edgelist(edgelist_file):
    L, n = read_laplacian(edgelist_file)

    eigenvalues = eigsh(L, k=n - 1, which='LM', return_eigenvectors=False)
    eigenvalues = np.sort(eigenvalues)
    eigenvalues = np.concatenate([[0.0], eigenvalues])

    return eigenvalues
