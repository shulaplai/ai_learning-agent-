"""進度報告匯出：將水平、計劃、測驗、弱點、評審整合成 Markdown（對應 Day 7 簡歷表達練習）。"""
from __future__ import annotations

from datetime import datetime

from . import db, levels

LABEL_MAP = dict(db.TOPICS)


def build_progress_markdown() -> str:
    lines = [
        "# AI 學習進度報告",
        "",
        f"生成時間：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "## 一、水平概覽",
        "",
        "| 主題 | 水平 | 狀態 |",
        "|---|:---:|---|",
    ]
    for key, rec in sorted(db.get_skill_levels().items(), key=lambda x: -x[1]["level"]):
        lines.append(f"| {LABEL_MAP.get(key, key)} | {rec['level']}/5 | {levels.level_label(rec['level'])} |")

    lines += ["", "## 二、學習計劃", ""]
    for p in db.get_plan():
        status_map = {"not_started": "未開始", "in_progress": "進行中", "completed": "✅ 完成"}
        lines.append(f"- [{status_map.get(p['status'], p['status'])}] {p['title']}")

    stats = db.quiz_stats_by_topic()
    if stats:
        lines += ["", "## 三、測驗統計", "", "| 主題 | 次數 | 平均分 | 最近平均 |", "|---|:---:|:---:|:---:|"]
        for key, s in sorted(stats.items(), key=lambda x: -x[1]["count"]):
            lines.append(f"| {LABEL_MAP.get(key, key)} | {s['count']} | {s['avg_grade']} | {s['recent_avg'] or '-'} |")

    weak = levels.weak_points()
    if weak:
        lines += ["", "## 四、需要溫習嘅弱點", ""]
        for w in weak:
            lines.append(f"- **{w['topic']}**：{w['reason']}")

    reviews = db.get_reviews(limit=5)
    if reviews:
        lines += ["", "## 五、最近項目評審", ""]
        for r in reviews:
            lines.append(f"- **{r['project_name']}**（{r['reviewed_at'][:10]}）：{r['report_text'].splitlines()[2] if len(r['report_text'].splitlines()) > 2 else ''}")

    lines += ["", "## 六、下一步建議", ""]
    in_progress = [p for p in db.get_plan() if p["status"] == "in_progress"]
    next_plan = next((p for p in db.get_plan() if p["status"] == "not_started"), None)
    if next_plan:
        lines.append(f"- 繼續學習計劃：{next_plan['title']}")
    elif in_progress:
        lines.append(f"- 完成進行中嘅階段：{in_progress[0]['title']}")
    else:
        lines.append("- 學習計劃已全部完成，可以考慮挑戰實戰項目或面試準備！")
    return "\n".join(lines)


def export_progress_report() -> dict[str, str]:
    """生成並儲存報告，回傳路徑同內容。"""
    content = build_progress_markdown()
    config_reports = __import__("app.config", fromlist=["config"]).config.reports_dir
    config_reports.mkdir(parents=True, exist_ok=True)
    filename = f"progress-{datetime.now().strftime('%Y%m%d-%H%M')}.md"
    path = config_reports / filename
    path.write_text(content, encoding="utf-8")
    return {"path": str(path), "content": content}
