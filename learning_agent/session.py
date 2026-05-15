from datetime import datetime
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SessionSummary:
    """前端会话列表需要展示的 Markdown 会话摘要。"""

    path: Path
    title: str
    updated_at: datetime
    message_count: int


def create_session_log():
    # 每次启动程序时创建一个新的会话记录文件。
    # 文件会保存在 session_memory/ 目录中。
    session_dir = Path("session_memory")
    session_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = session_dir / f"session-{timestamp}.md"

    log_path.write_text(
        f"# 会话记录 {timestamp}\n\n",
        encoding="utf-8",
    )
    return log_path


def append_session_log(log_path, role, content):
    # 把每轮对话追加到当前会话文件。
    # role 用来区分“你”和“学习助手”。
    with log_path.open("a", encoding="utf-8") as file:
        file.write(f"## {role}\n\n{content}\n\n")


def list_session_logs(session_dir=Path("session_memory")):
    """列出 Markdown 会话记录，新会话排在前面。"""
    directory = Path(session_dir)
    if not directory.exists():
        return []

    sessions = []
    for path in directory.glob("session-*.md"):
        messages = read_session_messages(path)
        title = session_title_from_messages(messages) or _read_markdown_title(path)
        updated_at = datetime.fromtimestamp(path.stat().st_mtime)
        sessions.append(
            SessionSummary(
                path=path,
                title=title or path.stem,
                updated_at=updated_at,
                message_count=len(messages),
            )
        )
    return sorted(sessions, key=lambda session: _session_sort_key(session.path), reverse=True)


def read_session_messages(session_path):
    """从现有 Markdown 会话文件解析出前端可渲染的消息列表。"""
    path = Path(session_path)
    if not path.exists():
        return []

    text = path.read_text(encoding="utf-8")
    messages = []
    current_role = None
    current_lines = []

    for line in text.splitlines():
        if _is_message_role_heading(line):
            _append_parsed_message(messages, current_role, current_lines)
            current_role = line.removeprefix("## ").strip()
            current_lines = []
        elif current_role:
            current_lines.append(line)

    _append_parsed_message(messages, current_role, current_lines)
    return messages


def session_title_from_messages(messages, max_length=18):
    """用第一条用户消息生成会话标题，避免额外维护标题文件。"""
    for message in messages:
        if message.get("role") == "user":
            content = " ".join(message.get("content", "").split())
            if len(content) > max_length:
                return f"{content[:max_length]}..."
            return content
    return ""


def _append_parsed_message(messages, markdown_role, lines):
    role = _normalize_markdown_role(markdown_role)
    content = "\n".join(lines).strip()
    if role and content:
        messages.append({"role": role, "content": content})


def _is_message_role_heading(line):
    return line.strip() in {
        "## 你",
        "## 用户",
        "## user",
        "## 学习助手",
        "## 助手",
        "## assistant",
    }


def _normalize_markdown_role(markdown_role):
    if markdown_role in {"你", "用户", "user"}:
        return "user"
    if markdown_role in {"学习助手", "助手", "assistant"}:
        return "assistant"
    return None


def _read_markdown_title(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line.removeprefix("# ").strip()
    return ""


def _session_sort_key(path):
    stem = Path(path).stem
    if stem.startswith("session-"):
        return stem.removeprefix("session-")
    return ""


def message_to_text(message):
    # Deep Agent 返回的 message 通常是 LangChain 消息对象，正文放在 .content。
    # 这里也兼容 message 本身就是字符串或其他对象的情况。
    content = getattr(message, "content", message)
    if isinstance(content, dict) and "content" in content:
        content = content["content"]

    # 有些模型会把内容返回成分段列表，例如：
    # [{"type": "text", "text": "..."}]
    # 这里把这些片段合并成普通文本，方便打印和写入会话记录。
    if isinstance(content, list):
        return "\n".join(
            part.get("text", str(part)) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)
