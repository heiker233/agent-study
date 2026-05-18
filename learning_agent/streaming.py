from .session import message_to_text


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
