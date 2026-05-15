from dataclasses import dataclass

from .context import (
    DEFAULT_RECENT_MESSAGE_LIMIT,
    ContextSummaryState,
    estimate_tokens,
    read_context_summary_state,
    select_messages_to_compress,
    should_compress_context,
    write_context_summary,
)
from .intent import classify_intent
from .memory import update_learning_state
from .profile_update import update_learning_state_with_llm
from .prompts import build_learning_context
from .session import append_session_log, message_to_text
from .strategy import choose_teaching_strategy


@dataclass(frozen=True)
class StreamingTurnResult:
    reply: str
    updated_state: object


@dataclass(frozen=True)
class PreparedLearningTurn:
    intent: str
    payload: dict


def prepare_learning_turn(
    learner_state,
    user_input,
    recent_messages=None,
    session_summary="",
):
    """准备一轮学习对话的模型输入。"""
    intent = classify_intent(user_input)
    strategy = choose_teaching_strategy(intent, learner_state)
    agent_input = build_learning_context(
        user_input,
        learner_state,
        strategy,
        recent_messages=recent_messages,
        session_summary=session_summary,
    )
    return PreparedLearningTurn(
        intent=intent,
        payload={"messages": [{"role": "user", "content": agent_input}]},
    )


def stream_learning_reply(agent, prepared_turn):
    """逐段产出模型回复文本。"""
    chunks = []
    for chunk in _iterate_agent_stream(agent, prepared_turn.payload):
        text = extract_stream_chunk_text(chunk)
        if text:
            chunks.append(text)
            yield text


def finish_learning_turn(
    learner_state,
    user_input,
    agent_reply,
    intent,
    session_log,
    profile_agent=None,
):
    """根据完整回复更新画像，并写入助手消息。"""
    if profile_agent is None:
        updated_state = update_learning_state(
            learner_state,
            user_input,
            agent_reply,
            intent=intent,
        )
    else:
        updated_state = update_learning_state_with_llm(
            profile_agent,
            learner_state,
            user_input,
            agent_reply,
            intent=intent,
        )
    append_session_log(session_log, "学习助手", agent_reply)

    return StreamingTurnResult(reply=agent_reply, updated_state=updated_state)


def stream_learning_turn(agent, learner_state, user_input, session_log):
    """执行一轮学习对话，优先兼容流式模型输出。"""
    append_session_log(session_log, "你", user_input)
    prepared_turn = prepare_learning_turn(learner_state, user_input)
    agent_reply = "".join(stream_learning_reply(agent, prepared_turn))
    updated_state = finish_learning_turn(
        learner_state,
        user_input,
        agent_reply,
        prepared_turn.intent,
        session_log,
        profile_agent=agent,
    )
    return StreamingTurnResult(reply=agent_reply, updated_state=updated_state)


def extract_stream_chunk_text(chunk):
    """从 LangGraph/LangChain 的流式 chunk 中提取文本。"""
    if isinstance(chunk, tuple) and chunk:
        return message_to_text(chunk[0])

    if isinstance(chunk, dict):
        if "content" in chunk:
            return message_to_text(chunk)
        if "messages" in chunk and chunk["messages"]:
            return message_to_text(chunk["messages"][-1])
        for value in chunk.values():
            if isinstance(value, dict) and value.get("messages"):
                return message_to_text(value["messages"][-1])
        return ""

    return message_to_text(chunk)


def summarize_session_context(agent, messages, existing_summary=""):
    """用当前模型把旧摘要和新增历史压缩成单会话滚动摘要。"""
    transcript = _format_messages_for_summary(messages)
    prompt = f"""请把下面的单个学习会话压缩成 500-1000 个汉字的中文摘要。

摘要只服务于后续上下文恢复，不要写成给用户看的回复。请保留：
- 用户当前学习主题、目标和水平判断
- 已经讲过的重要概念、例子、结论
- 用户暴露出的薄弱点、偏好和未解决问题
- 下一轮对话必须接住的上下文

如果已有摘要和新增记录有重复，请合并更新，不要机械叠加。

【已有滚动摘要】
{existing_summary.strip() or "暂无"}

【本次新增会话记录】
{transcript or "暂无"}

请只输出新版摘要正文。"""
    payload = {"messages": [{"role": "user", "content": prompt}]}
    return "".join(
        extract_stream_chunk_text(chunk)
        for chunk in _iterate_agent_stream(agent, payload)
    ).strip()


def compress_session_context_if_needed(
    agent,
    session_path,
    messages,
    prompt_text,
    model_context_tokens,
    recent_message_limit=DEFAULT_RECENT_MESSAGE_LIMIT,
    threshold=0.75,
):
    """当 prompt 接近上下文窗口时，更新当前会话的滚动摘要。"""
    summary_state = read_context_summary_state(session_path)
    prompt_tokens = estimate_tokens(prompt_text)
    if not should_compress_context(prompt_tokens, model_context_tokens, threshold=threshold):
        return summary_state

    all_messages = list(messages)
    messages_to_compress = select_messages_to_compress(
        all_messages,
        compressed_message_count=summary_state.compressed_message_count,
        recent_message_limit=recent_message_limit,
    )
    if not messages_to_compress:
        return summary_state

    new_summary = summarize_session_context(
        agent,
        messages_to_compress,
        existing_summary=summary_state.text,
    )
    compressed_message_count = len(all_messages) - max(0, int(recent_message_limit or 0))
    write_context_summary(
        session_path,
        new_summary,
        compressed_message_count=compressed_message_count,
    )
    return ContextSummaryState(
        text=new_summary,
        compressed_message_count=compressed_message_count,
    )


def _iterate_agent_stream(agent, payload):
    if hasattr(agent, "stream"):
        try:
            yield from agent.stream(payload, stream_mode="messages")
        except TypeError:
            yield from agent.stream(payload)
        return
    yield agent.invoke(payload)


def _format_messages_for_summary(messages):
    role_labels = {
        "user": "用户",
        "assistant": "学习助手",
    }
    formatted = []
    for message in messages:
        role = role_labels.get(message.get("role"), message.get("role", "未知"))
        content = " ".join(message.get("content", "").split())
        if content:
            formatted.append(f"{role}：{content}")
    return "\n".join(formatted)
