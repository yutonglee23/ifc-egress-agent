# Prompts

The test asks for "code + prompts". This folder keeps every prompt handed to an AI tool while building this repo, unedited, so a reader can see what each tool was asked to do and compare it with what came back. Commit messages are prefixed with the tool that wrote the change: `[claude]`, `[codex]`, `[antigravity]`, `[human]`.

| File | Tool | Task | Outcome |
|---|---|---|---|
| `claude/00_brief.md` | Claude Code | The test brief and the decisions given to the lead agent | Plan, contracts, checker, MCP server, README |
| `codex/C1_ifc_samples.md` | Codex CLI | Find openly licensed IFC sample models | `sources/ifc_samples.md` |
| `codex/C2_fs_code_clauses.md` | Codex CLI | Locate the HK fire-code clauses for both rules | `sources/fs_code_clauses.md` |
| `codex/C3_make_test_ifc.md` | Codex CLI | Generator for synthetic IFC test models | `tools/make_test_ifc.py`, `samples/synthetic/` |
| `antigravity/A1_web_frontend.md` | Antigravity | Web front end built against the JSON contract | `web/static/` |
| `../.claude/skills/egress-review/SKILL.md` | Claude Code (runtime) | How the agent reviews a model with the MCP tools | — |

Outcomes and what was changed during review are recorded in `PROGRESS.md` and the README's "How this was built" section.
