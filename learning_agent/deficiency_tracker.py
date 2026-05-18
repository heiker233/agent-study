from .quiz_models import DIFFICULTY_LEVELS

UPGRADE_THRESHOLD = 0.70
DOWNGRADE_THRESHOLD = 0.40
MIN_ATTEMPTS_FOR_ADJUSTMENT = 5


def compute_deficiencies(attempts):
    """按大方向（topic + subtopic）聚合统计薄弱点。

    只做大方向级别的区分，不按细粒度标签拆分。
    返回按错误率降序排列的薄弱点列表。
    """
    topic_stats = {}
    for attempt in attempts:
        # 用 "topic - subtopic" 作为统计维度
        topic = attempt.get("topic", "未知")
        subtopic = attempt.get("subtopic", "")
        key = f"{topic} - {subtopic}" if subtopic else topic

        if key not in topic_stats:
            topic_stats[key] = {"total": 0, "incorrect": 0, "last_seen": ""}
        topic_stats[key]["total"] += 1
        if not attempt.get("is_correct"):
            topic_stats[key]["incorrect"] += 1
        ts = attempt.get("timestamp", "")
        if ts > topic_stats[key]["last_seen"]:
            topic_stats[key]["last_seen"] = ts

    deficiencies = []
    for key, stats in topic_stats.items():
        if stats["incorrect"] == 0:
            continue
        note = f"{stats['total']}次做题中{stats['incorrect']}次在{key}方面不足"
        deficiencies.append({
            "tag": key,
            "total": stats["total"],
            "incorrect": stats["incorrect"],
            "last_seen": stats["last_seen"],
            "note": note,
        })

    deficiencies.sort(
        key=lambda d: d["incorrect"] / max(d["total"], 1),
        reverse=True,
    )
    return deficiencies


def get_weak_tags(deficiencies, top_n=5):
    """获取最薄弱的 N 个标签名，用于出题时优先覆盖。"""
    return [d["tag"] for d in deficiencies[:top_n]]


def suggest_difficulty(notebook):
    """根据最近做题正确率建议难度。

    正确率 > 70% 且做题数 >= 5 → 升难度
    正确率 < 40% 且做题数 >= 5 → 降难度
    否则保持当前难度
    """
    stats = notebook.get("stats", {})
    total = stats.get("total_attempts", 0)
    correct = stats.get("correct_count", 0)

    if total < MIN_ATTEMPTS_FOR_ADJUSTMENT:
        return notebook.get("current_difficulty", "medium")

    recent_attempts = notebook.get("attempts", [])[-MIN_ATTEMPTS_FOR_ADJUSTMENT:]
    recent_correct = sum(1 for a in recent_attempts if a.get("is_correct"))
    recent_rate = recent_correct / len(recent_attempts) if recent_attempts else 0.5

    current = notebook.get("current_difficulty", "medium")
    current_idx = DIFFICULTY_LEVELS.index(current) if current in DIFFICULTY_LEVELS else 1

    if recent_rate >= UPGRADE_THRESHOLD and current_idx < len(DIFFICULTY_LEVELS) - 1:
        return DIFFICULTY_LEVELS[current_idx + 1]
    elif recent_rate <= DOWNGRADE_THRESHOLD and current_idx > 0:
        return DIFFICULTY_LEVELS[current_idx - 1]
    return current


def update_notebook_deficiencies(notebook):
    """重新计算并更新错题本中的薄弱点数据。"""
    notebook["deficiencies"] = compute_deficiencies(notebook.get("attempts", []))
    suggested = suggest_difficulty(notebook)
    notebook["current_difficulty"] = suggested
    return notebook
