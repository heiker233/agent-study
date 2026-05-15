import json
from dataclasses import asdict, fields, replace
from datetime import datetime
from pathlib import Path

from .intent import infer_topic
from .models import (
    LearnerState,
    MAX_KNOWN_POINTS,
    MAX_LEARNING_GOALS,
    MAX_PREFERENCES,
    MAX_PROFILE_SUMMARY_CHARS,
    MAX_RECENT_INTENTS,
    MAX_WEAK_POINTS,
)


def append_unique(items, value):
    """向列表追加唯一值，避免学习状态里出现重复标签。"""
    if not value or value in items:
        return items
    return [*items, value]


def learner_state_to_dict(learner_state):
    """把学习状态转换成可持久化的普通字典。"""
    return asdict(learner_state)


def learner_state_from_dict(data):
    """从 JSON 数据恢复学习状态，并兼容未来字段增删。"""
    if not isinstance(data, dict):
        return LearnerState()

    allowed_fields = {field.name for field in fields(LearnerState)}
    safe_data = {key: value for key, value in data.items() if key in allowed_fields}
    return LearnerState(**safe_data)


def trim_learner_state(learner_state):
    """裁剪长期画像，避免每轮注入模型的上下文无限增长。"""
    return replace(
        learner_state,
        learning_goals=_keep_latest(learner_state.learning_goals, MAX_LEARNING_GOALS),
        known_points=_keep_latest(learner_state.known_points, MAX_KNOWN_POINTS),
        weak_points=_keep_latest(learner_state.weak_points, MAX_WEAK_POINTS),
        preferences=_keep_latest(learner_state.preferences, MAX_PREFERENCES),
        recent_intents=_keep_latest(learner_state.recent_intents, MAX_RECENT_INTENTS),
        profile_summary=learner_state.profile_summary[-MAX_PROFILE_SUMMARY_CHARS:],
    )


def _keep_latest(items, limit):
    return list(items)[-limit:]


def load_learner_state(profile_path=Path("session_memory") / "learner_profile.json"):
    """读取长期学习画像；文件不存在或损坏时返回默认状态。"""
    path = Path(profile_path)
    if not path.exists():
        return LearnerState()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return LearnerState()

    return trim_learner_state(learner_state_from_dict(data))


def save_learner_state(learner_state, profile_path=Path("session_memory") / "learner_profile.json"):
    """保存长期学习画像，供下次启动继续使用。"""
    path = Path(profile_path)
    path.parent.mkdir(exist_ok=True)
    trimmed_state = trim_learner_state(learner_state)
    json_text = json.dumps(learner_state_to_dict(trimmed_state), ensure_ascii=False, indent=2)
    path.write_text(f"{json_text}\n", encoding="utf-8")


def update_learning_state(learner_state, user_input, agent_reply, intent=None):
    """根据本轮对话更新学习状态。"""
    topic = infer_topic(user_input, learner_state)
    reply = agent_reply.lower()
    user_text = user_input.lower()

    misunderstanding_markers = (
        "有误",
        "不对",
        "错误",
        "混淆",
        "答错",
        "需要区分",
        "还不懂",
        "不理解",
    )
    success_markers = ("答对", "理解得不错", "很好", "掌握")

    weak_points = learner_state.weak_points
    known_points = learner_state.known_points
    learning_goals = learner_state.learning_goals
    preferences = learner_state.preferences
    last_activity = "对话"

    if any(marker in reply for marker in misunderstanding_markers) or "不懂" in user_text:
        weak_points = append_unique(weak_points, topic)
        last_activity = "纠错反馈"
    elif any(marker in reply for marker in success_markers):
        known_points = append_unique(known_points, topic)
        last_activity = "正向反馈"

    learning_goals = _update_learning_goals(learning_goals, user_input)
    preferences = _update_learning_preferences(preferences, user_input)
    recent_intents = _append_recent_intent(learner_state.recent_intents, intent)
    profile_summary = _build_profile_summary(
        topic=topic,
        level=learner_state.level,
        learning_goals=learning_goals,
        known_points=known_points,
        weak_points=weak_points,
        preferences=preferences,
    )

    return trim_learner_state(
        replace(
            learner_state,
            current_topic=topic,
            known_points=known_points,
            weak_points=weak_points,
            learning_goals=learning_goals,
            preferences=preferences,
            profile_summary=profile_summary,
            last_activity=last_activity,
            total_turns=learner_state.total_turns + 1,
            recent_intents=recent_intents,
            updated_at=datetime.now().isoformat(timespec="seconds"),
            next_step=_suggest_next_step(topic, weak_points),
        )
    )


def _update_learning_goals(existing_goals, user_input):
    markers = ("目标是", "想要", "我想", "希望", "用来")
    if not any(marker in user_input for marker in markers):
        return existing_goals

    goal_keywords = (
        "写自动化脚本",
        "找工作",
        "做项目",
        "学 Python",
        "学编程",
        "通过考试",
        "理解原理",
    )
    goals = existing_goals
    for keyword in goal_keywords:
        if keyword in user_input:
            goals = append_unique(goals, keyword)
    return goals


def _update_learning_preferences(existing_preferences, user_input):
    preference_rules = {
        "喜欢小步练习": ("小步", "一步一步", "慢一点", "多练习"),
        "喜欢直接看例子": ("例子", "案例", "示例"),
        "偏好先讲原理": ("原理", "为什么", "底层"),
    }

    preferences = existing_preferences
    for preference, keywords in preference_rules.items():
        if any(keyword in user_input for keyword in keywords):
            preferences = append_unique(preferences, preference)
    return preferences


def _append_recent_intent(recent_intents, intent):
    if not intent:
        return recent_intents[-MAX_RECENT_INTENTS:]
    return [*recent_intents, intent][-MAX_RECENT_INTENTS:]


def _build_profile_summary(
    topic,
    level,
    learning_goals,
    known_points,
    weak_points,
    preferences,
):
    parts = [
        f"用户当前水平判断为 {level}。",
    ]
    if topic:
        parts.append(f"当前主要学习主题是「{topic}」。")
    if learning_goals:
        parts.append(f"学习目标包括：{'、'.join(learning_goals[-3:])}。")
    if known_points:
        parts.append(f"已掌握内容包括：{'、'.join(known_points[-5:])}。")
    if weak_points:
        parts.append(f"需要重点巩固：{'、'.join(weak_points[-5:])}。")
    if preferences:
        parts.append(f"学习偏好：{'、'.join(preferences[-3:])}。")
    return "".join(parts)[-MAX_PROFILE_SUMMARY_CHARS:]


def _suggest_next_step(topic, weak_points):
    if topic and topic in weak_points:
        return f"围绕「{topic}」做一个更小的练习，并要求用户先尝试。"
    if topic:
        return f"继续围绕「{topic}」给出一个小练习或检查问题。"
    return "先确认用户想学习的主题和当前基础。"

