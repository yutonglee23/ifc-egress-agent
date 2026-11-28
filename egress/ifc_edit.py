"""Safe property edits: only the chosen element changes, and outputs never replace a file."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.util.element as uel


def own_pset(model: ifcopenshell.file, el, name: str):
    """The element's own copy of a property set, so editing it cannot change other elements
    that share the same set (common in exports where identical doors share one Pset)."""
    rel = next((r for r in el.IsDefinedBy if r.is_a("IfcRelDefinesByProperties")
                and r.RelatingPropertyDefinition.Name == name), None)
    if rel is None:
        return ifcopenshell.api.pset.add_pset(model, product=el, name=name)
    pset = rel.RelatingPropertyDefinition
    if len(uel.get_elements_by_pset(pset)) > 1:
        return ifcopenshell.api.pset.unshare_pset(model, products=[el], pset=pset)[0]
    return pset


def free_path(path: Path) -> Path:
    """path, or path with -2, -3 ... appended, whichever does not exist yet."""
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
        n += 1
    return candidate
