from dataclasses import dataclass
from pathlib import Path


DEFAULT_MODEL_CONTEXT_TOKENS = 32000
DEFAULT_RECENT_MESSAGE_LIMIT = 12


@dataclass(frozen=True)
class SessionContext:
    summary: str
    recent_messages: list[dict]


@dataclass(frozen=True)
class ContextSummaryState:
    text: str = ""
    compressed_message_count: int = 0


def estimate_tokens(text):
    """用保守字符比估算 token 数，中文场景按 4 字符约 1 token。"""
    if not text:
        return 0
    return max(1, len(text) // 4)


def get_model_context_tokens(env=None):
    """从环境变量读取模型上下文上限，失败时回退默认值。"""
    env = env or {}
    raw = env.get("MODEL_CONTEXT_TOKENS")
    try:
        value = int(raw)
        return value if value > 0 else DEFAULT_MODEL_CONTEXT_TOKENS
    except (TypeError, ValueError):
        return DEFAULT_MODEL_CONTEXT_TOKENS


def context_usage_ratio(prompt_text, model_context_tokens):
    """计算当前 prompt 使用比例。"""
    if model_context_tokens <= 0:
        return 0
    return estimate_tokens(prompt_text) / model_context_tokens


def should_compress_context(prompt_tokens, model_context_tokens, threshold=0.75):
    """判断是否应该压缩上下文。"""
    if model_context_tokens <= 0:
        return False
    return (prompt_tokens / model_context_tokens) >= threshold


def context_summary_path(session_path):
    """返回当前会话对应的摘要侧车文件路径。"""
    path = Path(session_path)
    return path.with_name(path.stem + ".summary.md")


def write_context_summary(session_path, summary_text, compressed_message_count=0):
    path = context_summary_path(session_path)
    safe_count = max(0, int(compressed_message_count or 0))
    content = (
        "---\n"
        f"compressed_message_count: {safe_count}\n"
        "---\n\n"
        f"{summary_text.strip()}\n"
    )
    path.write_text(content, encoding="utf-8")
    return path


def read_context_summary(session_path):
    return read_context_summary_state(session_path).text


def read_context_summary_state(session_path):
    path = context_summary_path(session_path)
    if not path.exists():
        return ContextSummaryState()

    text = path.read_text(encoding="utf-8").strip()
    if not text.startswith("---"):
        return ContextSummaryState(text=text, compressed_message_count=0)

    lines = text.splitlines()
    try:
        end_index = lines[1:].index("---") + 1
    except ValueError:
        return ContextSummaryState(text=text, compressed_message_count=0)

    compressed_message_count = 0
    for line in lines[1:end_index]:
        if line.startswith("compressed_message_count:"):
            raw_value = line.split(":", 1)[1].strip()
            try:
                compressed_message_count = max(0, int(raw_value))
            except ValueError:
                compressed_message_count = 0
            break

    return ContextSummaryState(
        text="\n".join(lines[end_index + 1 :]).strip(),
        compressed_message_count=compressed_message_count,
    )


def build_context_messages(
    messages,
    summary="",
    recent_message_limit=DEFAULT_RECENT_MESSAGE_LIMIT,
    compressed_message_count=0,
):
    """把会话历史压缩为摘要 + 最近消息。"""
    all_messages = list(messages)
    start = min(max(0, int(compressed_message_count or 0)), len(all_messages))
    recent_messages = all_messages[start:]
    if recent_message_limit is not None:
        recent_messages = recent_messages[-recent_message_limit:]
    return SessionContext(summary=summary.strip(), recent_messages=recent_messages)


def select_messages_to_compress(
    messages,
    compressed_message_count=0,
    recent_message_limit=DEFAULT_RECENT_MESSAGE_LIMIT,
):
    """选出尚未进入摘要、且不属于最近上下文尾部的消息。"""
    all_messages = list(messages)
    safe_recent_limit = max(0, int(recent_message_limit or 0))
    start = min(max(0, int(compressed_message_count or 0)), len(all_messages))
    end = max(start, len(all_messages) - safe_recent_limit)
    return all_messages[start:end]
