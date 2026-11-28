# Review R3 (Codex, read-only): ready to publish?

This repository is about to be pushed to a **public** GitHub repository for a job application. Do not modify any file. Use any read-only commands (git log/show/grep over all history, tests, scripts that only read).

## 1. Privacy and secrets — over the full git history, not just the current tree
Search every commit (`git log -p --all`, `git grep` over each revision, or `git rev-list --all` + `git grep`) for:
- e-mail addresses, phone numbers (e.g. international dialling codes), postal addresses, ID or passport numbers, personal names other than "Yutong Li" / "Li Yutong";
- absolute local paths that reveal the machine or user (`<local path>`, `<application-folder>`, other drive paths), and Chinese text outside `prompts/`, `docs/reviews/`, `docs/qa/` that looks like personal application material;
- API keys, tokens, passwords, `.env` files, cookies;
- the Buildings Department PDF or images of its pages (they must not be redistributed), and any IFC file from `data/raw/` (only `samples/synthetic/*.ifc` may be committed);
- files over 5 MB in any commit.
Also report the commit author/committer names and e-mails used in the history.

## 2. Public-release hygiene
- Every relative link and image path in `README.md`, `PROGRESS.md`, `docs/**/*.md`, `prompts/README.md` resolves to a tracked file.
- `LICENSE` and the README's Credits/Licence sections are consistent with `samples/open_samples.json`.
- CI (`.github/workflows/tests.yml`): would every test pass on a clean clone **without** `data/raw/`? Read the tests and the sample index; list any that would fail or that silently test nothing.
- `.gitignore` covers generated and local-only files (outputs, data, caches, worktree leftovers).

## 3. Last correctness check
Briefly, against `docs/reviews/R2_codex.md`: is any R2 counter-example still reproducible on the current `main`? Any README statement that is not true of the current code?

Answer in Chinese. Rank findings: **必须在发布前处理** / **建议处理** / **可以不管**. For each: file (and commit, for history findings), what was found, and the exact fix (including, for history findings, whether a history rewrite is needed). Report only what you are confident about; mark uncertain items 不确定.
