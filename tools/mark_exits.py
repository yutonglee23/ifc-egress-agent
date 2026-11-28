"""List likely exit doors (dry run), or write them as FireExit=true into a copy of the model.

This is the non-interactive version of what the agent does with list_doors / propose_fix /
apply_fixes, kept so the demo models can be rebuilt reproducibly.

uv run python tools/mark_exits.py MODEL.ifc            # list candidates and reasons
uv run python tools/mark_exits.py MODEL.ifc --write OUT.ifc
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset

from egress.exits import candidates
from egress.ifc_loader import load_model


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--write", help="output path for the copy with exits marked")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    model = load_model(a.model)
    found = [(st.name, c) for st in model.storeys for c in candidates(st)]
    for storey, c in found:
        print(f"{storey:<12} {c['name'] or c['global_id']:<20} {'; '.join(c['reasons'])}")
    if not a.write:
        print(f"{len(found)} candidate exits (dry run; pass --write OUT.ifc to mark them)")
        return 0
    out = Path(a.write).resolve()
    if out == Path(a.model).resolve():
        raise SystemExit("Refusing to overwrite the input model.")
    ifc = ifcopenshell.open(a.model)
    for _, c in found:
        door = ifc.by_guid(c["global_id"])
        rel = next((r for r in door.IsDefinedBy if r.is_a("IfcRelDefinesByProperties")
                    and r.RelatingPropertyDefinition.Name == "Pset_DoorCommon"), None)
        pset = rel.RelatingPropertyDefinition if rel else ifcopenshell.api.pset.add_pset(ifc, product=door, name="Pset_DoorCommon")
        ifcopenshell.api.pset.edit_pset(ifc, pset=pset, properties={"FireExit": True})
    ifc.write(str(out))
    print(f"Marked {len(found)} doors as FireExit in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
