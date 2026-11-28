# Task AG2 (Antigravity, optional): add the project to the portfolio site

Open the folder `<portfolio-repo>`. Read its `README.md` first: projects are added by creating an image folder and adding one entry to `public/data/projects.json`; no page code changes are needed. **Do not deploy** (`npm run deploy` is done by the owner), do not change any page code, login code or settings, and do not touch `.dev.vars`.

## Add this project
- id / folder: `2026-ifc-egress-agent`
- Images: copy from `docs\img\` (and, if they exist, `docs\qa\img\readme_*.png`). Convert to JPG, long side about 2000 px, 300 KB–1 MB each. Make `cover.jpg` a 1:1 crop of the TU Wien floor plan figure (`tuwien_floor0.png`), focused on the heatmap. Then `01.jpg` = `readme_overview.png` if present, otherwise `tuwien_floor0.png` (size "full"); `02.jpg` = `dead_end_l1.png` and `03.jpg` = `office_l1.png` (size "half").
- Entry for `projects.json`, using exactly this text:
  - title: `IFC Egress Agent`
  - title_cn: `IFC 疏散合规检查 Agent`
  - subtitle: `AI Agent for BIM Compliance | Independent project`
  - summary: `Checks exit-door width and travel distance in IFC models against the Hong Kong fire code; an AI agent explains findings and fixes model data after confirmation.`
  - year: 2026, category: `research`, featured: true
  - info: `["Rules", "Exit door width (Table B2); travel distance (B11.2/B11.3), HK FS Code 2011 (2024 ed.)"]`, `["Stack", "Python, IfcOpenShell, MCP, Claude Code, Codex"]`, `["Code", "GITHUB_URL_TODO"]`, `["Video", "VIDEO_URL_TODO"]`
  - text (two paragraphs):
    1. `A small tool for the HKU AI+BIM capability test. It reads an IFC model, checks whether each exit door is wide enough for the occupants it serves and how far every room is from the nearest exit, and draws the result as a walking-distance heatmap with the route from each failing room. Thresholds come from Hong Kong's Code of Practice for Fire Safety in Buildings, each cited by clause and page.`
    2. `Pass or fail is decided by deterministic code; an AI agent, through MCP tools, explains each finding and proposes fixes to the model data, such as marking which doors are exits, and only writes them to a copy after the user confirms. Testing on three published models showed that exits are rarely marked in real IFC files, which shaped the design.`
  - text_cn: `["港大 AI+BIM 能力测试的小原型。读取 IFC 模型，按香港《建筑物消防安全守则》检查疏散门净宽和房间到出口的距离，以热力图和最远点路径显示结果。合格与否由代码判断；AI agent 通过 MCP 工具解释问题、提出修改建议，用户确认后才写入模型副本。"]`
- Images list as described above, captions empty.

## Check
Run `npm install` if needed and `npm run dev`, open http://localhost:8788, log in with the local test account the README describes, and confirm the card appears on the home page and the project page shows all images. Report what you changed and leave `GITHUB_URL_TODO` / `VIDEO_URL_TODO` for the owner to fill in.
