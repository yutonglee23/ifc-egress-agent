# Brief given to the lead agent (Claude Code)

## The test (from the HKU AI+BIM team)
Build, within 7 days, a web micro-prototype or an intelligent agent that performs basic compliance and sanity checks on architectural models or designs; implementing 1–2 rules is enough. Submit a GitHub repository (code + prompts) and a walkthrough video under 3 minutes. Evaluation: "functional + thoughtful + tasteful" – clean code structure, practical and user-friendly human–AI interaction, sound engineering judgement behind design choices, genuinely helpful data visualisation. Learning velocity and judgement matter more than prior domain knowledge.

## Decisions made by the author before building
- Rules: **exit-door clear width** and **room-to-exit travel distance**.
- Input: IFC models (open samples plus synthetic models with known violations).
- Code source for thresholds: Hong Kong Code of Practice for Fire Safety in Buildings 2011, Part B. Every threshold is taken from the document with clause and page, and checked by the author; nothing is filled in from memory.
- Pass/fail is decided by deterministic code, never by the language model. The AI agent explains findings and proposes fixes; a human confirms before anything is written, and writes go to a copy of the model.
- The web page must run without an API key, so a reviewer can `git clone` and use it.
- Division of work: Claude Code leads and builds the core (contracts, IFC parsing, both rules, MCP server and skill, integration, tests, README) and reviews everything else; Codex CLI does research and the synthetic-model generator; Antigravity builds the web front end against a JSON contract; Gemini CLI gives a read-only second review. The author decides, verifies thresholds, tests the UI as a user and records the video.
- Public GitHub repository; every prompt is kept in `prompts/`.
