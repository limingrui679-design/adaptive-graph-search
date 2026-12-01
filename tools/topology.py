"""Audit downward reachability independently from the C++ traversal using SciPy CSR graphs."""

import struct

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order


def read_topology(path):
    with path.open("rb") as f:
        header = struct.Struct("<8sIIIIQQIII")
        magic, _dim, n, m, _ef, _seed, _fingerprint, entry, top, slots = header.unpack(
            f.read(header.size)
        )
        if magic != b"AGSIDX01" or not 0 <= entry < n:
            raise ValueError("unexpected graph header")

        def array(dtype, shape):
            data = np.fromfile(f, dtype=dtype, count=int(np.prod(shape)))
            return data.reshape(shape)

        levels = array("u1", (n,))
        base_counts = array("u1", (n,))
        offsets = array("<u4", (n,))
        base = array("<u4", (n, 2 * m))
        tower_counts = array("u1", (slots,))
        tower = array("<u4", (slots, m))
        if f.read(1):
            raise ValueError("unaccounted graph bytes")

    def flood(layer, seeds):
        if layer:
            eligible = np.flatnonzero(levels >= layer)
            addresses = offsets[eligible] + (layer - 1)
            degrees = tower_counts[addresses]
            edges = tower[addresses][np.arange(m) < degrees[:, None]]
            counts = np.zeros(n, np.int32)
            counts[eligible] = degrees
        else:
            counts = base_counts
            edges = base[np.arange(2 * m) < base_counts[:, None]]
        # The final row is a temporary super-source linking every valid entry from the level above.
        indptr = np.empty(n + 2, np.int32)
        indptr[0] = 0
        np.cumsum(counts, dtype=np.int32, out=indptr[1 : n + 1])
        indptr[-1] = len(edges) + len(seeds)
        indices = np.concatenate(
            (edges.astype(np.int32, copy=False), seeds.astype(np.int32, copy=False))
        )
        graph = csr_matrix(
            (np.ones(len(indices), dtype=np.uint8), indices, indptr),
            shape=(n + 1, n + 1),
        )
        visited = breadth_first_order(
            graph, n, directed=True, return_predecessors=False
        )
        return visited[visited != n]

    seeds = np.array([entry])
    base_only = len(flood(0, seeds))
    for layer in range(top, -1, -1):
        seeds = flood(layer, seeds)
    seen = np.zeros(n, dtype=bool)
    seen[seeds] = True
    return {
        "rows": n,
        "reachable_from_base_entry": base_only,
        "reachable_via_layers": len(seeds),
        "exact_tail_ids": np.flatnonzero(~seen).tolist(),
        "base_edges": int(base_counts.sum()),
    }
