# Review R1 (Codex, read-only; Gemini was unavailable)

请以资深 BIM / 建筑消防合规工具评审者的身份，对这个仓库做一次只读代码审查。你看不到我们的对话，以下是背景。

## 背景
这是一个参加"港大 AI+BIM 能力测试"的小原型：读取 IFC 模型，检查两条疏散规则——(1) 疏散门净宽（按香港《建筑物消防安全守则》2011（2024 版）表 B2 按人数取最小宽度，不低于 B13.4 的 750 mm）；(2) 从每个房间最远点到最近出口门中心的步行距离（单出口楼层 18 m，B11.2(c)(i)；两个及以上出口 36 m，B11.3(a)(iii)）。合格与否由确定性代码判断；AI agent 通过 MCP 工具解释结果、提出属性修改建议，经用户确认后写入模型副本。

## 请重点看这些文件（相对于仓库根目录）
- README.md（特别是 "What running it on real models taught me"、"Design decisions"、"Limitations"）
- rules.yaml
- egress/ifc_loader.py、egress/distance.py、egress/exits.py
- egress/rules/door_width.py、egress/rules/travel_distance.py
- egress/report.py、egress/mcp_server.py
- contracts/results.schema.json

## 想要你回答
1. **正确性问题**：会导致结果错误、崩溃或误判合格/不合格的 bug。每条给出文件和行号、具体的触发场景、建议怎么改。按严重程度排序。
2. **README 里没有被代码支撑的说法**：README 说了但代码其实没做到、或做法和描述不一致的地方。
3. **规范理解上的疑点**：代码对规范条文的理解可能有偏差的地方（只指出疑点，说明理由；不要凭记忆编造条文内容）。
4. 最多 3 条最值得做的改进建议（面向评审者会看重的"可运行 + 有思考 + 有品味"）。

请只报告你有把握的问题；不确定的标注"不确定"。不需要夸奖，不需要复述代码做了什么。用中文回答，代码标识符保持英文。
