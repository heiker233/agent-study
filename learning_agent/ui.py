from dataclasses import replace

from .models import LearnerState


LEVEL_OPTIONS = {
    "unknown": "待判断",
    "beginner": "入门",
    "intermediate": "进阶",
    "advanced": "熟练",
}


def split_profile_lines(text):
    """把表单中的多行内容拆成干净的条目列表。"""
    items = []
    for line in text.replace(",", "\n").splitlines():
        value = line.strip()
        if value and value not in items:
            items.append(value)
    return items


def profile_state_to_form_data(learner_state):
    """把 LearnerState 转成 Streamlit 表单可编辑的数据。"""
    return {
        "current_topic": learner_state.current_topic,
        "level": learner_state.level,
        "learning_goals": "\n".join(learner_state.learning_goals),
        "known_points": "\n".join(learner_state.known_points),
        "weak_points": "\n".join(learner_state.weak_points),
        "preferences": "\n".join(learner_state.preferences),
        "profile_summary": learner_state.profile_summary,
        "next_step": learner_state.next_step,
    }


def apply_profile_form_data(learner_state, form_data):
    """把表单数据回填到 LearnerState。"""
    updated_state = replace(
        learner_state,
        current_topic=form_data.get("current_topic", learner_state.current_topic).strip(),
        level=form_data.get("level", learner_state.level).strip() or "unknown",
        learning_goals=split_profile_lines(form_data.get("learning_goals", "")),
        known_points=split_profile_lines(form_data.get("known_points", "")),
        weak_points=split_profile_lines(form_data.get("weak_points", "")),
        preferences=split_profile_lines(form_data.get("preferences", "")),
        next_step=form_data.get("next_step", learner_state.next_step).strip(),
    )
    return replace(
        updated_state,
        profile_summary=_build_profile_summary(updated_state),
    )


def level_to_label(level):
    """把后端水平枚举转成适合中文用户阅读的标签。"""
    return LEVEL_OPTIONS.get(level, LEVEL_OPTIONS["unknown"])


def label_to_level(label):
    """把前端中文水平标签转回后端枚举值。"""
    for value, text in LEVEL_OPTIONS.items():
        if text == label:
            return value
    return "unknown"


def humanize_chat_error(error, model_name="", base_url=""):
    """把模型调用异常转换成用户能理解的中文提示。"""
    detail = str(error)
    prefix = "调用模型时出错。"

    if "model_not_found" in detail or "No available channel" in detail:
        return (
            f"{prefix}当前模型不可用：{model_name or '未配置'}。\n\n"
            "请把 `.env` 里的 `DEEPAGENTS_MODEL` 改成你的中转站支持的模型名，"
            "然后重启前端。"
        )

    if "model_dump" in detail and "'str'" in detail:
        return (
            f"{prefix}模型服务返回格式不兼容。\n\n"
            f"当前 `OPENAI_BASE_URL`：{base_url or '未配置'}\n\n"
            "这通常表示中转站没有返回标准 OpenAI Chat Completions JSON。"
            "请确认 `OPENAI_BASE_URL` 和 `DEEPAGENTS_MODEL` 是否匹配该服务。"
        )

    return f"{prefix}{detail}"


def format_session_summary(session_summary):
    """把 Markdown 会话摘要渲染成侧边栏标签。"""
    timestamp = session_summary.updated_at.strftime("%Y-%m-%d %H:%M")
    return f"{session_summary.title} · {timestamp} · {session_summary.message_count} 条"


def _build_profile_summary(learner_state):
    parts = [f"用户当前水平判断为 {level_to_label(learner_state.level)}。"]
    if learner_state.current_topic:
        parts.append(f"当前主要学习主题是「{learner_state.current_topic}」。")
    if learner_state.learning_goals:
        parts.append(f"学习目标包括：{'、'.join(learner_state.learning_goals[-3:])}。")
    if learner_state.known_points:
        parts.append(f"已掌握内容包括：{'、'.join(learner_state.known_points[-5:])}。")
    if learner_state.weak_points:
        parts.append(f"需要重点巩固：{'、'.join(learner_state.weak_points[-5:])}。")
    if learner_state.preferences:
        parts.append(f"学习偏好：{'、'.join(learner_state.preferences[-3:])}。")
    return "".join(parts)
