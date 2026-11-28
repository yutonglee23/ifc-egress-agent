# Independent review R1 (Codex, read-only)

> Paths in this review were made repository-relative before publication; line numbers refer to the version that was reviewed.

Prompt: [prompts/codex/R1_review.md](../../prompts/codex/R1_review.md). Reviewed commit f88a173. Unedited output; file links point to the reviewer's local checkout.

## 1. 正确性问题

**优先修会产生假通过的路径。** 两个最直接的反例是：一个房间只有部分区域能到达出口，程序仍给出 `pass`；一个落在路网之外的出口标记，能把同一条 22.2 m 路线从 `fail` 变成 `pass`。

| 优先级 | 问题与触发场景 | 建议修改 |
|---|---|---|
| **P1** | **房间只要有一部分可达，就可能通过。** 我用一面贯通隔墙把同一个 `IfcSpace` 分成两半，只有一半通出口。不可达网格是 `NaN`，`np.nanargmax` 忽略它们，整间房得到 **5.9 m、`pass`**。类似地，IFC 读取时 `_largest_polygon` 会直接丢掉同一空间较小的分片。 [travel_distance.py:153](../../egress/rules/travel_distance.py) · [ifc_loader.py:116](../../egress/ifc_loader.py) | 保留空间所有分片，先检查应覆盖区域的可达性，再计算最远距离。确认有不可达区域时给出 `fail`，几何不足以判断时给出 `data_issue`。 |
| **P1** | **没有进入路网的门也能把限值从 18 m 放宽到 36 m。** `len(exits)` 在生成 `sources` 之前就决定限值。我给单出口场景加了一扇位置在计算范围之外的标记门，距离仍是 **22.2 m**，结果从 **`fail` 变为 `pass`**。 [travel_distance.py:105](../../egress/rules/travel_distance.py) · [travel_distance.py:121](../../egress/rules/travel_distance.py) · [travel_distance.py:139](../../egress/rules/travel_distance.py) | 按门保留有效源点及其连通分量。无法接入路网的门单独报告，只有实际服务该区域的出口才参与限值选择。 |
| **P1** | **路网能穿过电梯井或被门误打通的隔墙。** `skip_reason` 在路网建成后才执行。我用一个 `Lift shaft` 连接两间房，路径直接穿过井道。另一组内存用例里，一扇只有 `ObjectPlacement` 的门，其方形补洞把旁边一堵无门隔墙打通，房间得到 `pass`。 [travel_distance.py:67](../../egress/rules/travel_distance.py) · [travel_distance.py:129](../../egress/rules/travel_distance.py) · [travel_distance.py:148](../../egress/rules/travel_distance.py) | 区分“可作为路线经过的区域”和“需要单独出结果的空间”，建图时排除井道。优先用 `IfcOpeningElement` 及宿主墙关系恢复通行口。仅有放置点时，把连通性标为待核。 |
| **P1** | **仅改变建筑的 Z 基准，实墙就会从路网消失。** 墙体网格采用世界坐标，`IfcBuildingStorey.Elevation` 却直接作为世界标高。我把合成模型 `dead_end_l1` 的 `IfcBuilding.ObjectPlacement` 在内存中整体抬高 100 m，平面不变，`205 East Workshop` 的距离从 **37.6 m 降到 33.1 m**。 [ifc_loader.py:184](../../egress/ifc_loader.py) · [ifc_loader.py:213](../../egress/ifc_loader.py) · [travel_distance.py:77](../../egress/rules/travel_distance.py) · [buildingSMART 的楼层标高定义](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcBuildingStorey.html) | 从楼层的完整放置链或可验证的完成面推导世界标高，再与同一坐标系下的墙体比较。用刚体平移前后结果一致作为回归断言。 |
| **P1** | **部分空间缺几何时，门宽会按偏低的人数档通过。** 180 m² 有几何，另有 360 m² 的空间无可用几何时，代码只算 20 人，800 mm 门得到 `pass`。补齐同一空间的几何后变为 60 人，要求 850 mm，结果转为 `fail`。旅行距离规则会报告缺几何，门宽规则仍会独立给出通过。 [door_width.py:24](../../egress/rules/door_width.py) · [door_width.py:70](../../egress/rules/door_width.py) | 把部分面积标记为下限。优先采用可信的 IFC 面积数量或人工确认人数。覆盖不完整时，保留已能确定的失败，暂停给出通过。 |
| **P1** | **未测量的空间被报告为已检查且通过。** 本地 TU Wien 原始 IFC 有 **5 条无出口的 `data_issue`、0 条通过 finding**，但同一份 JSON 把 **109 个空间**写成 `checked: true`、`status: pass`，距离全部为 `null`。原因是提前返回没有逐空间状态，而 `worst([])` 默认 `pass`。CLI 对该模型也返回 `0`。 [travel_distance.py:108](../../egress/rules/travel_distance.py) · [report.py:62](../../egress/report.py) · [findings.py:27](../../egress/findings.py) · [report.py:131](../../egress/report.py) · [results.schema.json:106](../../contracts/results.schema.json) | 在结果契约中区分已测量、不适用和证据不足，逐空间填状态。CLI 提供可区分的未完成退出码，或为 CI 增加将 `data_issue` 视为阻断的严格模式。 |
| **P1** | **MCP 写回可能修改未获确认的门，也可能覆盖已有副本。** 两扇门共享同一个实例属性集时，只编辑 A 的 `FireExit`，A、B 都变成 `true`，已在内存 IFC 中复现。输出路径保护只比较输入路径，重复应用会重新写入已有的 `<name>.fixed.ifc`。 [mcp_server.py:183](../../egress/mcp_server.py) · [mcp_server.py:195](../../egress/mcp_server.py) | 编辑共享属性集前为目标门解除共享。输出用独占创建，同名时生成新文件名或报错。增加断言，验证未选中的门属性保持原值。 |
| **P2** | **IFC 归层失败会静默把对象塞进第一层。** 在两层模型中，无法解析到 `IfcBuildingStorey` 的门被归入 L1，没有警告。上层门可能因此成为下层的出口。另一个可复现问题是门宽数量的显式单位被忽略。米制项目里，显式为 `900 mm` 的 `IfcQuantityLength` 被读成 **900,000 mm**。 [ifc_loader.py:227](../../egress/ifc_loader.py) · [ifc_loader.py:145](../../egress/ifc_loader.py) | 未解析归层的元素单列为数据问题，避免参与楼层判定。读取 `IfcQuantityLength.Unit`，未指定时才用项目单位。 |
| **P2** | **最远网格点恰好是出口源点时，整次检查会崩溃。** 一个小空间仅采到一个可行走格、该格恰好为源点时，`path_to_source` 返回一个坐标，`LineString` 抛出 `GEOSException`。现有 `or` 回退只处理空列表。 [distance.py:43](../../egress/distance.py) · [travel_distance.py:171](../../egress/rules/travel_distance.py) | 单点用 `point` 几何，两个及以上点用 `path`，并保留该空间的判定结果。 |
| **P2** | **MCP 的检查结果和提案可引用同一路径的不同模型版本。** 原路径被设计软件重新导出后，`check_model` 会读新文件，`_ifc` 仍返回首次打开的文件。提案可能显示旧值，应用时却在新文件上执行。 [mcp_server.py:58](../../egress/mcp_server.py) · [mcp_server.py:148](../../egress/mcp_server.py) · [mcp_server.py:187](../../egress/mcp_server.py) | 给检查结果和提案绑定文件版本，应用前核对版本及属性旧值。长度提案的 `current` 和 `new` 统一以 mm 显示。 |

另有一处确定的绘图偏差。`_field_json` 隔格取样后扩大 `cell_size`，却沿用原点。按 schema 的格心公式渲染，0.25 m 网格二倍降采样后，热力图会相对原采样点在 X、Y 各偏 **0.125 m**。修正取样后的原点，或改成对每个新格做聚合。 [report.py:39](../../egress/report.py) · [results.schema.json:137](../../contracts/results.schema.json)

## 2. README 与实现不一致

- **Quick start 的交互页面尚未交付。** 当前 `web/static/` 只有 `sample_results.json`。实测 `GET /` 返回 **404**，样例 API 返回 **200**。上传、选样例、平面图和热力图目前属于 README 描述的目标体验。 [README.md:18](../../README.md) · [web/app.py:76](../../web/app.py)
- **“三个模型都没有标出口”需要区分 `FireExit` 与程序实际认定的出口。** 本地原始 Duplex 的 `Level 1` 有 **4 扇门**因 `IsExternal=true` 被直接计为出口。README 可以说“未给出 `FireExit` 标记”，但如果是在解释检查器为何报无出口，应逐模型说明判定结果。 [README.md:64](../../README.md) · [ifc_loader.py:169](../../egress/ifc_loader.py)
- **“量到门中心”和“误差约 2–3%”需要注明各自的范围。** 当前路径到距门位置 `0.75 × cell` 内的零代价格心就结束，无门体时还会直接把 `ObjectPlacement` 原点当门位置。2–3% 只描述邻接方向造成的距离误差，房间边界采样、粗网格、门洞和墙体处理都可能改变距离，甚至改变连通性。 [README.md:75](../../README.md) · [README.md:78](../../README.md) · [ifc_loader.py:242](../../egress/ifc_loader.py) · [travel_distance.py:139](../../egress/rules/travel_distance.py)
- **“换辖区或用途只需换 YAML”只适用于计算逻辑相同的规则。** YAML 能换数值、引文和说明，但程序写死了规则 ID、全楼统一人数系数，以及按出口数二选一的测距逻辑。需要改变适用条件、测距起终点或人数计算方式时，要改代码。 [README.md:73](../../README.md) · [report.py:51](../../egress/report.py) · [door_width.py:45](../../egress/rules/door_width.py) · [travel_distance.py:86](../../egress/rules/travel_distance.py)
- **“明确确认”和“总写入新文件”是两种不同的保证。** 向人展示清单并等待同意由客户端工作流约定，服务端只收到调用方传入的 `confirm` 布尔值。新文件保证则有上文所述的同名覆盖问题。README 应分别写清。 [README.md:77](../../README.md) · [egress-review/SKILL.md:23](../../.claude/skills/egress-review/SKILL.md) · [mcp_server.py:170](../../egress/mcp_server.py)

## 3. 规范理解上的疑点

1. **18 m 和 36 m 的关系。** B11.2(c)(i) 对符合适用条件的死端段落检查至受保护出口或可选择方向的点。B11.3(a)(iii) 的 36 m 检查全程，包含死端段落。B11.7 还对替代方向规定了至少 30° 的条件。README 已承认省略多出口楼层的死端检查，因此该场景的 `pass` 应只表达 36 m 这个子项的结果。 [rules.yaml:45](../../rules.yaml) · [屋宇署 B11.2](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=46) · [B11.3](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=47) · [B11.7](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=48)
2. **出口门标记、规范终点和测量方式。** `IsExternal` 表示门面向室外，例如通往无疏散去路的阳台也可以为真。`FireExit` 也未说明该门是否通往所需的受保护出口。Part A 的终点可能是相应防火门中心、无门时的楼梯首级，或通往最终安全地点的排放点。原文要求沿出口路线中心线测量，网格最短路加 90% 预警可以用于初筛，但没有证据表明该比例始终覆盖两种量法的差异。 [ifc_loader.py:169](../../egress/ifc_loader.py) · [rules.yaml:65](../../rules.yaml) · [buildingSMART 的门属性定义](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/Pset_DoorCommon.html) · [屋宇署 Part A](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=27)
3. **表 B2 的宽度列和人数归属。** B7.1 对房间或防火分区，按其人数查出口门列。B8.1 针对楼层，查的是疏散路线列。把整层人数套给所有标记门，会混淆房间出口门和楼层疏散路线的两个检查对象。表 B1 用的是可用楼面面积，且 4a 下普通办公室为 9 m²/人，会议室等另有 10 m²/人一栏。把所有 `IfcSpace` 面积相加后统一除以 9，是原型的估算。 [door_width.py:24](../../egress/rules/door_width.py) · [屋宇署表 B1](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=34) · [B7.1](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=41) · [B8.1](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=42) · [表 B2](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=43)
4. **名义宽度与净宽。** 表 B2 注 2 量的是门框竖向构件之间的最小净宽。`OverallWidth` 描述洞口总体尺寸，50 mm 预警带没有验证过门框扣减量，所以警戒带之外的 `pass` 也可能偏乐观。B13.4 的 750 mm 对应人数超过 3 人的房间或楼层，并另有双扇门每扇至少 600 mm 的条件。若交付只检查总净宽，引用 B13.4 时应明确覆盖到哪一句。 [door_width.py:86](../../egress/rules/door_width.py) · [buildingSMART 的 `OverallWidth` 定义](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcDoor.html) · [屋宇署表 B2 注 2](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=43) · [B13.4](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/fs_code2011.pdf#page=52)

## 4. 最值得做的三项改进

1. **先让结果准确表达“测到了什么”。** 把未测量和不可达做成可断言的结果状态，优先加三条回归用例：房间部分不可达、无有效出口的楼层、路网外的第二扇标记门。对出口和宽度保留来源，方便复核为什么用了这个值。
2. **交付一个从 Quick start 打开就能用的样例页。** 用仓库内的单出口合成 IFC 首屏展示一条超限路径，点击后能看到实测值、限值和条文。切到公开原始模型时，把缺出口证据的空间清楚画成未完成检查。给 `GET /` 和从平面点进 finding 的流程加冒烟测试。
3. **把 MCP 演示限定在可核实的数据纠正。** 用一扇已核实但漏标的出口门，演示证据、属性差异、确认、新文件、重检。验收时比对前后 IFC，验证变化只落在获批的元素和属性上。这样也能清楚交代修改 `OverallWidth` 与实际加宽门洞之间的区别。

审查基于 `f88a173` 和当前工作树，未修改文件。9 个规则单测通过；两份合成 IFC、三份公开原始 IFC 和一份已有的 TU Wien 标记版本均只读复跑，输出通过当前 JSON Schema 校验。带临时文件写入的完整测试套件和实际 MCP 落盘流程未执行。