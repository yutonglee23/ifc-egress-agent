"""Safe property edits: only the chosen element changes, and outputs never replace a file."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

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


def write_new_model(model: ifcopenshell.file, path: Path, *, next_free: bool = False) -> Path:
    """Write to a path claimed exclusively, optionally trying -2, -3, and so on."""
    format = ifcopenshell.guess_format(path)
    if format == ".ifcXML":
        raise NotImplementedError("Writing .ifcXML files is not supported")
    data = model.to_string().encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate, n = path, 2
    while True:
        try:
            output = candidate.open("xb")
        except FileExistsError:
            if not next_free:
                raise
            candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
            n += 1
        else:
            break
    with output:
        if format == ".ifcZIP":
            with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
                archive.writestr(candidate.with_suffix(".ifc").name, data)
        else:
            output.write(data)
    return candidate
