# Task C1 (Codex): find open IFC sample models

You are helping build `ifc-egress-agent`, a small tool that checks two fire-egress rules in IFC building models: (1) exit-door clear width and (2) walking distance from any point in a room to the nearest exit. The checker needs models that contain **IfcSpace** elements (rooms with a footprint), **IfcDoor** elements (ideally with `OverallWidth`), and preferably `Pset_DoorCommon.IsExternal` or `FireExit` on exit doors.

## What to do
Research openly licensed IFC sample files that a public GitHub repo may use or link to. Good places to start: the buildingSMART `Sample-Test-Files` repository, the IfcOpenShell repository's test files, the KIT "FZK-Haus" models, the NIBS / buildingSMART "Common Building Information Model Files" (e.g. Duplex Apartment), and Open IFC model collections from universities.

For each candidate (aim for 5–8, prefer small single buildings under ~10 MB), record:
- name and short description
- **direct download URL** (the raw file, not just a landing page) and the landing page URL
- licence (quote the licence name; say "unclear" if you cannot find it) and whether redistribution in a public repo is allowed
- IFC schema (IFC2X3 / IFC4 / IFC4X3) and approximate file size
- what is documented or visible about content: number of storeys, whether it has IfcSpace, IfcDoor, door widths, Pset_DoorCommon
- anything that would make it a poor fit (e.g. infrastructure model, no spaces, huge MEP model)

## Rules
- **Do not download the files.** Only research. A human will approve downloads and Claude will verify each file's contents.
- If you are not sure about a fact, write "unverified" next to it rather than guessing.
- Recommend the best 2 candidates and say why in two or three sentences.

## Output
Write the result to `sources/ifc_samples.md` (create the folder if needed) as a Markdown table plus the recommendation. Do not create or modify any other file.
