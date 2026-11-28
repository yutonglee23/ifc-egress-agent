# Task C2 (Codex): locate the Hong Kong fire-code clauses for the two rules

You are helping build `ifc-egress-agent`, which checks two means-of-escape rules in IFC models:
1. **Exit door clear width** – the minimum clear width of a door that serves as an exit.
2. **Travel distance** – the maximum walking distance from any point in a room / floor to the nearest exit.

The rules should cite Hong Kong's **Code of Practice for Fire Safety in Buildings 2011** (Buildings Department, "FS Code"), Part B "Means of Escape", using its latest consolidated edition or amendments.

## What to do
1. Find the official PDF on the Buildings Department website (bd.gov.hk). Give the **direct PDF URL**, the edition / amendment date shown on the document, and the page count if visible.
2. Identify the clauses and tables that govern:
   - minimum width of exit doors (and any rule that the clear width is measured differently from the door leaf width);
   - maximum travel distance and/or direct distance, including how limits vary by use classification, by whether the room has one or more exits, and by sprinkler protection;
   - the definitions of "exit", "exit door", "travel distance" and "direct distance".
3. For each, give the clause / table number and, where you can see it, the page number in the PDF and a short quote (under 30 words) of the governing text.

## Rules
- **Do not download the PDF into the repository.** Only research.
- Report numeric values **only** together with the clause/table and page you read them from. Mark anything you could not confirm from the document itself as "unverified". Claude will check every value against the PDF before it is used, so a clearly marked gap is far more useful than a confident guess.
- If the 2011 code has been superseded, say so and give the current document instead.

## Output
Write the result to `sources/fs_code_clauses.md` (create the folder if needed). Do not create or modify any other file.
