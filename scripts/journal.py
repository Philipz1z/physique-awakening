"""Local training and nutrition journal for Physique Awakening."""

import argparse
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from html import escape
import json
import math
from pathlib import Path
import sqlite3


VERSION = 1
METRICS = {"kcal": "热量 kcal", "protein": "蛋白质 g", "carbs": "碳水 g", "fat": "脂肪 g"}
TRAINING = {"planned": "已计划", "completed": "已完成", "partial": "部分完成",
            "rest": "休息", "skipped": "未训练"}
LOADS = ("total", "per_hand", "per_side", "single_left", "single_right")
DEFAULT_DB = Path.home() / ".physique-awakening" / "journal.sqlite3"


def read_date(value):
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError("日期须为 YYYY-MM-DD")
    return parsed


def validate_record(row, kind):
    if not isinstance(row, dict):
        raise ValueError("每条记录须为 JSON 对象")
    rules = {
        "sets": {
            "id": str, "date": read_date, "exercise": str, "equipment": str,
            "type": ("warmup", "work"), "reps": int,
        },
        "meals": {"id": str, "date": read_date, "food": str},
        "days": {"date": read_date},
    }
    optional = {
        "sets": {"load_kg": float, "load_basis": LOADS, "rir": int, "rest_seconds": int,
                 "quality": ("standard", "minor_compensation", "compensated", "short_rom"),
                 "discomfort": bool, "notes": str},
        "meals": {**dict.fromkeys(METRICS, float), "source": ("reported", "estimated"),
                  "meal": str, "notes": str},
        "days": {"training": tuple(TRAINING), "nutrition_complete": bool,
                 "weight_kg": float, "waist_cm": float, "sleep_hours": float,
                 "steps": int, "notes": str},
    }
    required = rules[kind]
    allowed = required | optional[kind]
    unknown = row.keys() - allowed.keys()
    if unknown:
        raise ValueError(f"未知字段 {', '.join(sorted(unknown))}")
    for field, rule in allowed.items():
        value = row.get(field)
        if value is None and field not in required:
            continue
        if rule is read_date:
            valid = isinstance(value, str) and read_date(value)
        elif rule is str:
            valid = isinstance(value, str) and value.strip() and value == value.strip()
        elif rule is float:
            valid = type(value) in (int, float) and math.isfinite(value) and value >= 0
        elif rule is int:
            valid = type(value) is int and value >= (1 if field == "reps" else 0)
        elif rule is bool:
            valid = type(value) is bool
        else:
            valid = value in rule
        if not valid:
            raise ValueError(f"字段 {field} 的值无效")
    if kind == "sets" and row.get("load_kg") is not None and not row.get("load_basis"):
        raise ValueError("填写 load_kg 时须填写 load_basis")
    if kind == "meals" and any(row.get(key) is not None for key in METRICS) and not row.get("source"):
        raise ValueError("填写营养数值时须注明 source")
    return row.get("id", row["date"])


def load_batch(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    kinds = ("sets", "meals", "days")
    if (not isinstance(data, dict) or type(data.get("version")) is not int
            or data["version"] != VERSION or data.keys() - {"version", *kinds}):
        raise ValueError("需要 version 为 1 的日志 JSON，允许 sets、meals、days 三类记录")
    batch = []
    for kind in kinds:
        seen = set()
        rows = data.get(kind, [])
        if not isinstance(rows, list):
            raise ValueError(f"{kind} 须为数组")
        for index, row in enumerate(rows, 1):
            try:
                key = validate_record(row, kind)
                if key in seen:
                    raise ValueError(f"批次内重复标识 {key}")
                seen.add(key)
                payload = json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)
            except (ValueError, OverflowError) as error:
                raise ValueError(f"{kind}[第 {index} 条] {error}") from error
            batch.append((kind, key, row["date"], payload))
    return batch


def import_batch(db, batch):
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS records (
                kind TEXT NOT NULL, id TEXT NOT NULL, day TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (kind, id)
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS records_day ON records(day)")
        connection.executemany("""
            INSERT INTO records VALUES (?, ?, ?, ?)
            ON CONFLICT (kind, id) DO UPDATE SET day=excluded.day, payload=excluded.payload
        """, batch)


def read_records(db, start=date.min, end=date.max):
    result = {"version": VERSION, "sets": [], "meals": [], "days": []}
    if not db.is_file():
        return result
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        records = connection.execute(
            "SELECT kind, payload FROM records WHERE day BETWEEN ? AND ? ORDER BY day, id",
            (start.isoformat(), end.isoformat()),
        )
        for kind, payload in records:
            result[kind].append(json.loads(payload))
    return result


def nutrition_cells(meals, complete):
    cells = []
    for field in METRICS:
        known = [meal for meal in meals if meal.get(field) is not None]
        if not known:
            cells.append("未记录")
            continue
        value = sum(meal[field] for meal in known)
        labels = []
        if any(meal.get("source") == "estimated" for meal in known):
            labels.append("含估算")
        if not complete or len(known) != len(meals):
            labels.append("已知小计")
        suffix = f"（{'、'.join(labels)}）" if labels else ""
        cells.append(f"{value:.1f}{suffix}")
    return cells


def weekly_report(records, start, end):
    days = {row["date"]: row for row in records["days"]}
    sets_by_day = defaultdict(list)
    meals_by_day = defaultdict(list)
    for row in records["sets"]:
        sets_by_day[row["date"]].append(row)
    for row in records["meals"]:
        meals_by_day[row["date"]].append(row)
    lines = [f"# 训练与饮食周报 {start} 至 {end}", "",
             "| 日期 | 训练状态 | 正式组 | 饮食条目 | 全天确认 | " + " | ".join(METRICS.values()) + " |",
             "|---" * 9 + "|"]
    for offset in range(7):
        day = (start + timedelta(days=offset)).isoformat()
        entry = days.get(day, {})
        sets = sets_by_day[day]
        meals = meals_by_day[day]
        complete = entry.get("nutrition_complete") is True
        status = TRAINING.get(entry.get("training"), "有组记录，完成状态待确认" if sets else "未记录")
        work = sum(row["type"] == "work" for row in sets)
        work_count = str(work) if sets or entry.get("training") in ("rest", "skipped") else "未记录"
        lines.append("| " + " | ".join([
            day, status, work_count, str(len(meals)) if meals else "未记录",
            {True: "已确认", False: "未完整"}.get(entry.get("nutrition_complete"), "未确认"),
            *nutrition_cells(meals, complete),
        ]) + " |")
    completed = sum(row.get("training") == "completed" for row in days.values())
    lines += ["", f"明确完成训练 {completed} 天。正式组共 {sum(row['type'] == 'work' for row in records['sets'])} 条。",
              f"已记录饮食 {len(records['meals'])} 条，覆盖 {len({row['date'] for row in records['meals']})} 天。", ""]
    for field, label in (("weight_kg", "体重 kg"), ("waist_cm", "腰围 cm"),
                         ("sleep_hours", "睡眠 h"), ("steps", "步数")):
        observed = [row[field] for row in days.values() if row.get(field) is not None]
        if observed:
            lines.append(f"- {label}均值 {sum(observed) / len(observed):.1f}，记录 {len(observed)}/7 天。")
        else:
            lines.append(f"- {label}未记录。")
    return "\n".join(lines) + "\n"


def strength_points(records, args):
    peaks = {}
    for row in records["sets"]:
        if (row["exercise"] == args.exercise and row["equipment"] == args.equipment
                and row.get("load_basis") == args.load_basis and row["reps"] == args.reps
                and row.get("rir") == args.rir and row.get("quality") == "standard"
                and row.get("discomfort") is False and row["type"] == "work"
                and row.get("load_kg") is not None):
            day = read_date(row["date"])
            peaks[day] = max(peaks.get(day, 0), row["load_kg"])
    return sorted(peaks.items())


def strength_chart(points, args):
    if not points:
        raise ValueError("没有满足所选动作、器械、负荷口径、次数、RIR及动作质量的正式组")
    first, last = points[0][0], points[-1][0]
    low = min(load for _, load in points)
    high = max(load for _, load in points)
    padding = max((high - low) * 0.15, 0.5)
    bottom, top = max(0, low - padding), high + padding
    span = (last - first).days
    coordinates = [
        (70 + (day - first).days / span * 630 if span else 385,
         260 - (load - bottom) / (top - bottom) * 195)
        for day, load in points
    ]
    title = escape(f"{args.exercise} · {args.equipment}")
    detail = escape(f"{args.load_basis} · {args.reps} 次 · RIR {args.rir} · 每日最高负荷（kg）")
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="320" viewBox="0 0 760 320" role="img">',
        f"<title>{title} {detail}</title>",
        '<rect width="760" height="320" fill="#101b2d"/>',
        '<g font-family="sans-serif" fill="#e4eef9" font-size="13">',
        f'<text x="24" y="26" font-size="18">{title}</text>',
        f'<text x="24" y="48">{detail}</text>',
    ]
    for index in range(5):
        y = 260 - index * 195 / 4
        value = bottom + index * (top - bottom) / 4
        elements.extend([
            f'<path d="M70 {y:.1f} H700" stroke="#34445d"/>',
            f'<text x="60" y="{y+4:.1f}" text-anchor="end">{value:.2f}</text>',
        ])
    tick_dates = [first + timedelta(days=round(span * index / 5)) for index in range(6)]
    for day in sorted(set(tick_dates)):
        x = 70 + (day - first).days / span * 630 if span else 385
        elements.append(f'<text x="{x:.1f}" y="282" text-anchor="middle">{day:%m-%d}</text>')
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in coordinates)
    elements.append(f'<polyline points="{path}" fill="none" stroke="#75c9ff" stroke-width="2"/>')
    for ((day, load), (x, y)) in zip(points, coordinates):
        elements.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#75c9ff"><title>{day} · {load:g} kg</title></circle>'
        )
    elements.extend([f'<text x="24" y="306">{first} 至 {last} · {len(points)} 个观测日</text>', "</g></svg>"])
    return "\n".join(elements) + "\n"


def emit(content, path):
    if path is None:
        print(content, end="")
    else:
        with path.open("x", encoding="utf-8") as output:
            output.write(content)
        print(f"已生成 {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite 日志路径")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("import", help="导入或更正日志 JSON")
    ingest.add_argument("file", type=Path)
    export = commands.add_parser("export", help="导出可再次导入的日志 JSON")
    history = commands.add_parser("history", help="按日期查询训练和饮食历史")
    history.add_argument("--from", dest="start", type=read_date, required=True)
    history.add_argument("--to", dest="end", type=read_date, required=True)
    weekly = commands.add_parser("weekly", help="按周一至周日生成周报")
    weekly.add_argument("--week-of", required=True, type=read_date, help="该周任意一天")
    strength = commands.add_parser("strength", help="生成可比正式组的负荷曲线 SVG")
    strength.add_argument("--exercise", required=True)
    strength.add_argument("--equipment", required=True)
    strength.add_argument("--load-basis", required=True, choices=LOADS)
    strength.add_argument("--reps", required=True, type=int)
    strength.add_argument("--rir", required=True, type=int)
    for command in (export, history, weekly, strength):
        command.add_argument("--out", type=Path, required=command is strength)
    args = parser.parse_args()

    try:
        if args.command == "import":
            batch = load_batch(args.file)
            import_batch(args.db, batch)
            print(f"已写入 {len(batch)} 条记录。")
        elif args.command == "weekly":
            start = args.week_of - timedelta(days=args.week_of.weekday())
            end = start + timedelta(days=6)
            emit(weekly_report(read_records(args.db, start, end), start, end), args.out)
        elif args.command == "strength":
            if args.reps < 1 or args.rir < 0:
                raise ValueError("次数须至少为 1，RIR 须非负")
            emit(strength_chart(strength_points(read_records(args.db), args), args), args.out)
        else:
            start = getattr(args, "start", date.min)
            end = getattr(args, "end", date.max)
            if start > end:
                raise ValueError("起始日期不能晚于结束日期")
            content = json.dumps(read_records(args.db, start, end), ensure_ascii=False, indent=2)
            emit(content + "\n", args.out)
    except (ValueError, OverflowError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"错误：{error}\n")


if __name__ == "__main__":
    main()
