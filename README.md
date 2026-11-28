# 形体觉醒系统 | Physique Awakening System

一个中文优先、可移植的 AI 健身教练 Skill，融合逐组指导、运动营养、恢复、训练档案及游戏化成长。无需运行服务器。不是医疗软件，也不是自动追踪身体数据的应用。

## 快速使用
- 普通 ChatGPT：上传 `START-HERE.md`（整合版），发送「启动形体觉醒系统，先建立我的个人档案」。也可放入项目资料，要求每次训练沿用规则。
- 支持 Agent Skills 的环境：将整个 `physique-awakening` 目录放入该环境指定的 Skills 目录或通过其导入功能安装。`SKILL.md` 是入口，依赖相对路径的 references 和 templates；具体导入方式随宿主而异。
- GitHub：解压后将目录中的文件上传至新仓库根目录，保留子目录结构。可选择公开或私有仓库。不要把个人训练档案、照片、健康信息提交到公共仓库。

## 核心功能
1. 个性化训练周期与逐组处方（重量、次数、RIR、休息、动作质量）。
2. 练前动态活动、专项热身、练后可选拉伸/泡沫轴。
3. 每日饮食、外食替换、蛋白质与热量估算及动态调整。
4. 等级、经验、任务、个人纪录、六维档案与每日结算。
5. 周期复盘、真实数据校验与安全停止机制。
6. 训练与饮食历史、按可比正式组绘制力量曲线、每周数据汇总。

## v1.1 数据日志

本地日志使用 Python 3.10+ 标准库。可导入由聊天助手整理并经用户确认的 JSON，按日期查历史、导出备份、生成 Markdown 周报与 SVG 力量曲线。默认数据库位于用户主目录的 `.physique-awakening/journal.sqlite3`，可用 `--db` 指定独立文件。

从项目目录运行，使用包内的虚构样例和单独的演示数据库。

```powershell
python -X utf8 scripts/journal.py --db demo.sqlite3 import templates/journal-example.json
python -X utf8 scripts/journal.py --db demo.sqlite3 history --from 2026-01-05 --to 2026-01-11
python -X utf8 scripts/journal.py --db demo.sqlite3 weekly --week-of 2026-01-11 --out demo-week.md
python -X utf8 scripts/journal.py --db demo.sqlite3 strength --exercise 哑铃卧推 --equipment 平板凳A --load-basis per_hand --reps 10 --rir 2 --out demo-strength.svg
```

普通聊天可直接使用 `START-HERE.md` 记录数据并导出 JSON。周报在请求时生成。可在具备本地调度能力的环境中复用同一周报命令。字段、旧记录迁移和汇总口径见 [数据日志](references/journal.md)。

## 使用示例（虚构演示，不是推荐负荷）
- 「今天开始练背，只有45分钟」
- 「高位下拉正式第1组，40kg，12次，RIR 2，休息未记录，背部发力，无不适」
- 「午餐吃了鸡腿饭，米饭约180g，鸡腿去皮，帮我估算并安排晚餐」
- 「今天训练结束，生成每日结算」
- 「本周复盘，比较同器械的训练记录」

## 能力与限制
项目以 Skill、普通聊天指令与可选本地脚本交付。富交互倒计时、表单、跨聊天记忆和定时提醒取决于宿主能力。普通聊天可用文本记录及手机计时替代。所有示例均为通用或虚构数据。

## 文件结构
- SKILL.md：入口与工作流
- references/protocol.md：训练与营养规则
- references/game-system.md：经验与结算规则
- references/journal.md：数据格式、迁移与统计口径
- scripts/journal.py：本地日志、曲线及周报
- templates/：档案、逐组记录、日报
- START-HERE.md：普通聊天的一体化版本
- CHANGELOG.md：版本记录

## 版本
v1.1.0 数据管理版。发布者可在公开上传前选择许可证。
