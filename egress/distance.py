"""Walking distance on a plan grid.

Dijkstra over walkable grid cells with 16 move directions (the 8 neighbours plus
the 8 "knight" moves). With only 8 directions, a straight diagonal-ish route can be
overestimated by up to about 8%; 16 directions cut that to about 2-3%, which is
well inside the tolerance of a sanity check. Moves may not cut wall corners.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from shapely.geometry.base import BaseGeometry

# Half of the 16-neighbourhood; the graph is undirected, so the other half is implied.
_OFFSETS = [(0, 1), (1, -1), (1, 0), (1, 1), (1, -2), (1, 2), (2, -1), (2, 1)]


def _passes_through(dr: int, dc: int) -> list[tuple[int, int]]:
    """Cells (relative to the start) a move sweeps across besides its two end cells."""
    if abs(dr) == 1 and abs(dc) == 1:  # diagonal: both orthogonal neighbours
        return [(dr, 0), (0, dc)]
    if abs(dr) == 1 and abs(dc) == 2:
        s = 1 if dc > 0 else -1
        return [(0, s), (dr, s)]
    if abs(dr) == 2 and abs(dc) == 1:
        return [(1, 0), (1, dc)]
    return []


@dataclass
class DistanceField:
    """Distances (m) from every walkable cell to the nearest source cell."""

    dist: np.ndarray  # (rows, cols) float, NaN where not walkable or unreachable
    predecessors: np.ndarray  # flat index of the previous node per node, -9999 at sources
    index: np.ndarray  # (rows, cols) node index, -1 where not walkable
    cells: np.ndarray  # (n, 2) row/col for each node
    component: np.ndarray  # (rows, cols) connected-area label, -1 where not walkable

    def path_to_source(self, r: int, c: int) -> list[tuple[int, int]]:
        """Cells from (r, c) back to its nearest source, inclusive."""
        node = int(self.index[r, c])
        if node < 0:
            return []
        out = []
        while node >= 0:
            out.append((int(self.cells[node, 0]), int(self.cells[node, 1])))
            node = int(self.predecessors[node])
        return out


def geodesic_distance(
    walkable: np.ndarray,
    sources: np.ndarray,
    cell_size: float,
    *,
    barrier: BaseGeometry | None = None,
    origin: tuple[float, float] = (0.0, 0.0),
    anchors: np.ndarray | None = None,
) -> DistanceField:
    """Shortest distance to a source, optionally requiring its component to contain an anchor."""
    walkable = walkable.astype(bool)
    sources = sources.astype(bool) & walkable
    if barrier is not None:
        shapely.prepare(barrier)
    rows, cols = walkable.shape
    index = np.full(walkable.shape, -1, dtype=np.int64)
    cells = np.argwhere(walkable)
    index[cells[:, 0], cells[:, 1]] = np.arange(len(cells))

    src_rows, dst_rows, weights = [], [], []
    r0, c0 = cells[:, 0], cells[:, 1]
    for dr, dc in _OFFSETS:
        r1, c1 = r0 + dr, c0 + dc
        ok = (r1 >= 0) & (r1 < rows) & (c1 >= 0) & (c1 < cols)
        ok[ok] &= walkable[r1[ok], c1[ok]]
        for pr, pc in _passes_through(dr, dc):
            rr, cc = r0 + pr, c0 + pc
            inside = (rr >= 0) & (rr < rows) & (cc >= 0) & (cc < cols)
            ok &= inside
            ok[ok] &= walkable[rr[ok], cc[ok]]
        if barrier is not None:
            # An edge can clip a jamb even when all the cell centres around it are walkable.
            start = np.column_stack((c0[ok], r0[ok]))
            end = start + (dc, dr)
            segments = shapely.linestrings((np.stack((start, end), axis=1) + 0.5) * cell_size + origin)
            ok[ok] &= ~shapely.intersects(barrier, segments)
        src_rows.append(index[r0[ok], c0[ok]])
        dst_rows.append(index[r1[ok], c1[ok]])
        weights.append(np.full(ok.sum(), hypot(dr, dc) * cell_size))

    n = len(cells)
    graph = coo_matrix(
        (np.concatenate(weights), (np.concatenate(src_rows), np.concatenate(dst_rows))), shape=(n, n)
    ).tocsr()
    component = np.full(walkable.shape, -1, dtype=np.int64)
    if n:
        _, labels = connected_components(graph, directed=False)
        component[cells[:, 0], cells[:, 1]] = labels
    if anchors is not None:
        anchored_labels = np.unique(component[anchors & walkable])
        sources[sources] = np.isin(component[sources], anchored_labels)
    source_nodes = index[sources]
    if len(source_nodes) == 0:
        dist = np.full(walkable.shape, np.nan)
        return DistanceField(dist, np.full(n, -9999), index, cells, component)

    d, pred, _ = dijkstra(graph, directed=False, indices=source_nodes,
                          return_predecessors=True, min_only=True)
    dist = np.full(walkable.shape, np.nan)
    finite = np.isfinite(d)
    dist[cells[finite, 0], cells[finite, 1]] = d[finite]
    return DistanceField(dist, pred, index, cells, component)
