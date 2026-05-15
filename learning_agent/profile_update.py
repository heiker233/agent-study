import json
from dataclasses import replace
from datetime import datetime

from .memory import trim_learner_state, update_learning_state
from .models import LearnerState


PROFILE_UPDATE_SYSTEM_PROMPT = """你负责把本轮对话中可确认的用户画像信息整理成结构化 JSON。

要求：
- 只输出 JSON，不要解释。
- 不要编造无法从对话中确认的信息。
- 优先更新本轮新增、且能长期复用的画像信息。
- 学习目标、已掌握、薄弱点、学习偏好都用“新增条目列表”表示。
- 如果某项没有新信息，返回空列表。

固定字段：
- current_topic: string
- level: one of unknown, beginner, intermediate, advanced
- learning_goals_add: string[]
- known_points_add: string[]
- weak_points_add: string[]
- preferences_add: string[]
- last_activity: string
- next_step: string
- profile_summary: string
"""


def update_learning_state_with_llm(agent, learner_state, user_input, agent_reply, intent=None):
    """优先使用 LLM 结构化更新用户画像，失败时回退规则版。"""
    try:
        payload = _build_profile_update_payload(learner_state, user_input, agent_reply, intent)
        response = _invoke_profile_llm(agent, payload)
        patch = _parse_profile_patch(response)
        if patch is None:
            return update_learning_state(learner_state, user_input, agent_reply, intent=intent)
        return _apply_profile_patch(learner_state, patch, user_input, agent_reply, intent)
    except Exception:
        return update_learning_state(learner_state, user_input, agent_reply, intent=intent)


def _build_profile_update_payload(learner_state, user_input, agent_reply, intent):
    return {
        "messages": [
            {"role": "system", "content": PROFILE_UPDATE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": _render_profile_context(learner_state, user_input, agent_reply, intent),
            },
        ]
    }


def _render_profile_context(learner_state, user_input, agent_reply, intent):
    return f"""请根据下面对话，更新用户画像。

【当前画像】
{json.dumps(_learner_state_to_compact_dict(learner_state), ensure_ascii=False)}

【本轮用户输入】
{user_input}

【本轮助手回复】
{agent_reply}

【本轮意图】
{intent or "unknown"}
"""


def _invoke_profile_llm(agent, payload):
    if hasattr(agent, "invoke"):
        return agent.invoke(payload)
    raise TypeError("agent does not support invoke")


def _parse_profile_patch(response):
    content = getattr(response, "content", response)
    if isinstance(content, dict):
        content = content.get("content", "")
    if not isinstance(content, str):
        return None

    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict):
        return None
    return data


def _apply_profile_patch(learner_state, patch, user_input, agent_reply, intent):
    updated_state = replace(
        learner_state,
        current_topic=_read_string_patch(patch, "current_topic", learner_state.current_topic),
        level=_read_level_patch(patch, learner_state.level),
        last_activity=_read_string_patch(patch, "last_activity", learner_state.last_activity),
        next_step=_read_string_patch(patch, "next_step", learner_state.next_step),
        profile_summary=_read_string_patch(patch, "profile_summary", learner_state.profile_summary),
    )
    updated_state = _merge_list_patch(updated_state, patch, "learning_goals_add", "learning_goals")
    updated_state = _merge_list_patch(updated_state, patch, "known_points_add", "known_points")
    updated_state = _merge_list_patch(updated_state, patch, "weak_points_add", "weak_points")
    updated_state = _merge_list_patch(updated_state, patch, "preferences_add", "preferences")
    return trim_learner_state(
        replace(
            updated_state,
            total_turns=learner_state.total_turns + 1,
            recent_intents=_merge_recent_intents(learner_state.recent_intents, intent),
            updated_at=datetime.now().isoformat(timespec="seconds"),
        )
    )


def _merge_list_patch(state, patch, patch_key, field_name):
    items = list(getattr(state, field_name))
    for value in patch.get(patch_key, []) or []:
        value = str(value).strip()
        if value and value not in items:
            items.append(value)
    return replace(state, **{field_name: items})


def _merge_recent_intents(recent_intents, intent):
    if not intent:
        return recent_intents
    return [*recent_intents, intent]


def _read_string_patch(patch, key, fallback):
    value = patch.get(key, fallback)
    if not isinstance(value, str):
        return fallback
    value = value.strip()
    return value if value else fallback


def _read_level_patch(patch, fallback):
    value = _read_string_patch(patch, "level", fallback)
    if value in {"unknown", "beginner", "intermediate", "advanced"}:
        return value
    return fallback


def _learner_state_to_compact_dict(learner_state):
    return {
        "current_topic": learner_state.current_topic,
        "level": learner_state.level,
        "learning_goals": learner_state.learning_goals,
        "known_points": learner_state.known_points,
        "weak_points": learner_state.weak_points,
        "preferences": learner_state.preferences,
        "profile_summary": learner_state.profile_summary,
        "last_activity": learner_state.last_activity,
        "next_step": learner_state.next_step,
        "recent_intents": learner_state.recent_intents,
    }
