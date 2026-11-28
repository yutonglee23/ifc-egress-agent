# Independent review R2 (Codex, read-only)

> Paths in this review were made repository-relative before publication; line numbers refer to the version that was reviewed.

Prompt: [prompts/codex/R2_review.md](../../prompts/codex/R2_review.md). Reviewed the fixes for R1 (f8cc24f) and the web front end. Unedited output.

R1 的 10 项 P1/P2 中，**2 项已修复，8 项部分修复**。仍能复现疏散距离和门宽的假通过，也能复现 MCP 修改未经确认的门。前端没有发现可执行的 IFC 名称或消息注入点。上传接口的 50 MB 限制在 multipart 解析之后才生效。

## P1｜假通过与未经确认的写回

| R1 项目 | 判定与反例 |
|---|---|
| 空间部分不可达、分片被丢弃 | **部分修复。** 一间 `5 × 5 m` 的房间加一块完全隔离的 `0.25 m²` 分片，仍报 **5.3 m、`pass`**。主片改成 `100 m²`、隔离片改成 `1.5625 m²`，仍报 **10.9 m、`pass`**。两例分别落在 `0.5 m²` 和 `2%` 的豁免内。读取 IFC 时还会丢弃小于 `0.05 m²` 的分片。 [travel_distance.py:182](../../egress/rules/travel_distance.py) · [travel_distance.py:210](../../egress/rules/travel_distance.py) · [ifc_loader.py:118](../../egress/ifc_loader.py) |
| 路网外的出口放宽限值 | **部分修复。** 远在网格之外的门已被排除。同一个 `IfcSpace` 若跨两个互不连通的区域，代码取两区出口数的最大值。实测只有一个出口的长区走 **22.9 m**，另一短区有两个出口，整间房便以 **36 m** 判为 `pass`。另一个反例是在连续外墙外放一扇带门体但没有对应墙洞的标记门。门自己的补洞缓冲穿过外墙，使原来的 **22.9 m / 18 m、`fail`** 变成 **11.7 m / 36 m、`pass`**。 [travel_distance.py:146](../../egress/rules/travel_distance.py) · [travel_distance.py:172](../../egress/rules/travel_distance.py) · [travel_distance.py:190](../../egress/rules/travel_distance.py) |
| 电梯井可通行、无门体的门误开墙 | **部分修复。** 仅有放置点的门已不会打洞。实测一座 **1 m 宽**的井道，两侧门体的补洞缓冲在井内相接，另一侧房间仍经井道到达出口，得到 **8.9 m、`pass`**。如果其他空间的轮廓覆盖井道，从空间列表排除井道也不会在这块重叠处形成阻挡。 [travel_distance.py:74](../../egress/rules/travel_distance.py) · [travel_distance.py:139](../../egress/rules/travel_distance.py) |
| 整栋抬高后，实墙从路网消失 | **部分修复。** 两份合成 IFC 保留楼层 `ObjectPlacement` 时，整体抬高 100 m 前后的 findings 完全一致。在内存中让 `dead_end_l1` 的楼层缺少 `ObjectPlacement`、保留 `Elevation=0` 后，再抬高建筑，`205 East Workshop` 重现 **37.6 → 33.1 m**。回退分支把相对标高与世界坐标墙体直接比较。 [ifc_loader.py:261](../../egress/ifc_loader.py) · [travel_distance.py:83](../../egress/rules/travel_distance.py) |
| 缺面积时按偏低人数通过门宽 | **部分修复。** R1 的 20 人用例已变成 `data_issue`。已知面积 **18 m²**、另一空间面积未知时，已知人数为 **2**，**800 mm** 的门在检查 `missing` 之前就返回 `pass`。补上另一空间的 **360 m²** 后为 **42 人**，要求 **850 mm**，同一扇门转为 `fail`。 [door_width.py:32](../../egress/rules/door_width.py) · [door_width.py:83](../../egress/rules/door_width.py) |
| 无出口楼层的未测空间被标成通过，CLI 返回 0 | **已修复。** 复跑 R1 的 TU Wien 原始 IFC，109 个空间均为 `checked: false`，其中 96 个为 `data_issue`，13 个为不适用空间。CLI 返回 **2**。 [travel_distance.py:127](../../egress/rules/travel_distance.py) · [report.py:64](../../egress/report.py) · [report.py:132](../../egress/report.py) |
| MCP 修改共享属性集、覆盖已有副本 | **部分修复。** 两扇门分别通过各自的 `IfcRelDefinesByProperties` 引用同一个 Pset 时，每条关系的 `RelatedObjects` 都只有一项。内存实测只编辑 A，A、B 的 `FireExit` 仍同时变为 `true`。输出顺序重跑会换文件名，但路径检查与写入之间没有独占创建。两个进程可同时选中同一空闲路径，后写入者可覆盖先写入者的结果。 [ifc_edit.py:11](../../egress/ifc_edit.py) · [ifc_edit.py:24](../../egress/ifc_edit.py) · [mcp_server.py:196](../../egress/mcp_server.py) |

## P2｜其余 R1 项目、前端与上传

- **R1 · 归层与显式单位，部分修复。** 两层模型的未归层对象会进入 `__unassigned__`，但仍被当作同层计算，且加载警告没有进入结果 JSON。实测解除 Office L1 的归层关系后，这个分组仍给出 **7 个 `pass`**。显式的 `900 mm` 已读对，前缀换算仍不完整。实测 `0.09 dam` 被读成 **90 mm**，应为 **900 mm**。面积也有独立错误，`20,000 cm²` 被读成 **200 m²**，应为 **2 m²**。 [ifc_loader.py:139](../../egress/ifc_loader.py) · [ifc_loader.py:279](../../egress/ifc_loader.py) · [ifc_loader.py:318](../../egress/ifc_loader.py) · [report.py:103](../../egress/report.py)
- **R1 · 单格路线崩溃，已修复。** 最远格即出口源点时，实测返回 **0.0 m** 和 `point` 几何。 [travel_distance.py:202](../../egress/rules/travel_distance.py)
- **R1 · MCP 模型版本混用，部分修复。** 宽度提案的 `current` 和 `new` 已统一用 mm，普通时间戳变更也能触发 IFC 缓存刷新。但 `get_finding` 仍可把旧报告与新模型属性拼在一起，实测同一响应显示旧 finding **750 mm**、当前属性 **1.5 m**。版本只比较 `st_mtime`，用保留同一时间戳的内存替换模拟重导出后，重新检查也未阻止提案显示旧宽度。 [mcp_server.py:62](../../egress/mcp_server.py) · [mcp_server.py:107](../../egress/mcp_server.py) · [mcp_server.py:163](../../egress/mcp_server.py) · [mcp_server.py:194](../../egress/mcp_server.py)
- **前端 · 同层有两种限值时，图例误报缺数据。** 单一限值楼层之间切换正常，模拟 DOM 实测 **18 → 36 → 18 m**，包括用 finding 跳回原楼层。若同层两个连通区分别适用 18 m 和 36 m，详情仍显示各 finding 的限值，图例却说 `No travel limit reported for this storey.`。楼层标题还会把后端判定未接入路网的标记门计入出口数。 [lib.js:56](../../web/static/lib.js) · [plan.js:151](../../web/static/plan.js) · [app.js:211](../../web/static/app.js)
- **前端 · 路线可以落在图上没有画出的房间分片。** 结果 JSON 只保留空间最大分片的外环。实测两片空间的房间轮廓止于 `x=10`，失败路线却从另一片的 `x=43.875` 开始。检查器计算了该分片，审图者无法在房间轮廓上定位它。 [report.py:64](../../egress/report.py) · [results.schema.json:98](../../contracts/results.schema.json)
- **上传 · 50 MB 上限无法保护接收阶段。** FastAPI 先解析 multipart，Starlette 会把较大的文件部分写入临时存储，随后 `check_upload` 才读取 `50 MiB + 1` 字节检查大小。超限请求仍可先消耗临时盘。**不确定**实际部署是否在应用前另设了请求体上限。 [web/app.py:62](../../web/app.py) · FastAPI routing.py:468 (installed package source) · Starlette formparsers.py:263 (installed package source)

## P3｜显示边界、文件名与 README

- **缺少图元的 finding。** 有有效 `storey_id` 时仍能切层、打开详情，并使用 finding 自带的有效几何。`geometry: null` 时会提示无几何。但契约也接受 `{"type":"path","coords":[]}`。实测该 finding 既无图元可高亮，也没有无几何提示。 [results.schema.json:201](../../contracts/results.schema.json) · [app.js:345](../../web/static/app.js) · [plan.js:253](../../web/static/plan.js)
- **Y 轴、降采样与未检查空间。** SVG、Canvas 和悬停坐标的 Y 翻转一致。0.25 m 网格二倍降采样后，导出原点偏移 **−0.125 m**，前端按 **0.50 m** 绘制和取值，R1 的格心错位已修复。悬停读数仍以原生精度的样式显示，同一个粗格会把一次采样值显示在相邻的原始空格上。`checked: false` 即使同时带 `status: pass`，平面仍显示灰色斜线和 `Not checked`。 [lib.js:90](../../web/static/lib.js) · [lib.js:111](../../web/static/lib.js) · [report.py:39](../../egress/report.py) · [plan.js:168](../../web/static/plan.js) · [plan.js:321](../../web/static/plan.js)
- **上传文件名与清理。** 独立的 `TemporaryDirectory` 覆盖正常返回和异常退出，`Path.name` 去掉路径前缀，未发现常规目录穿越。Windows 保留名仍能通过 `.ifc` 后缀检查，也会被 `Path.name` 原样保留。写入发生在 `_run` 的异常处理之外，文件名导致的写入错误不会变成可读的上传错误。 [web/app.py:37](../../web/app.py) · [web/app.py:62](../../web/app.py)
- **README。** 第 6、95 行仍按整层出口数解释限值，同层可以同时出现 18 m 和 36 m。第 74–80、89 行对不可达分片、有效出口、井道、标高、缺面积和写回的承诺超出了上述实际覆盖范围。第 30 行把退出码 `0` 写成全部已检查并通过，但仅有 warning 或零 findings 也会返回 `0`，仅含一个不适用井道的内存模型已复现后者。第 111 行把 Antigravity 浏览器审查写成已完成，当前提交没有 `docs/qa/`，同一行还标着 `pending`。 [README.md:6](../../README.md) · [README.md:30](../../README.md) · [README.md:74](../../README.md) · [README.md:89](../../README.md) · [README.md:111](../../README.md) · [report.py:138](../../egress/report.py)

**XSS 核查。** 未发现 IFC 门名、空间名或 finding 消息进入 HTML 或 SVG 标记解析。列表、详情、SVG 标题和悬停文案通过 `textContent` 写入，名称进入的属性是固定的 `data-*` 和 `aria-label`。模拟 DOM 验证了含标签的名称和消息走纯文本路径。题给的 `img` 字符串会作为文本显示，没有可执行的落点。 [app.js:36](../../web/static/app.js) · [app.js:345](../../web/static/app.js) · [plan.js:14](../../web/static/plan.js) · [plan.js:444](../../web/static/plan.js)

验证覆盖 **18 个 Python 测试、7 个 Node 测试**、两份合成 IFC 的契约校验、TU Wien 原始模型复跑，以及内存反例。浏览器交互用模拟 DOM 验证，需落盘的测试未执行。未修改文件，Git 工作树保持干净。