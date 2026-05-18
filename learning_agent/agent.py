import json
import re

from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI

from .config import load_app_config
from .streaming import extract_stream_chunk_text


def build_quiz_agent(config=None, system_prompt=""):
    """构建做题模式专用 agent。"""
    config = config or load_app_config()
    model = ChatOpenAI(
        model=config.model_name,
        api_key=config.api_key,
        base_url=config.base_url or None,
        temperature=0.7,
        timeout=config.timeout_seconds,
    )
    return create_deep_agent(
        model=model,
        tools=[],
        system_prompt=system_prompt or "你是一个编程学习教练。",
    )


def invoke_for_json(agent, prompt, max_retries=2):
    """调用 agent 并解析 JSON 输出，带重试。"""
    payload = {"messages": [{"role": "user", "content": prompt}]}

    for attempt in range(max_retries + 1):
        text = _invoke_and_collect(agent, payload)
        parsed = _extract_json(text)
        if parsed is not None:
            return parsed

    return None


def invoke_for_text(agent, prompt):
    """调用 agent 并返回纯文本输出。"""
    payload = {"messages": [{"role": "user", "content": prompt}]}
    return _invoke_and_collect(agent, payload)


def stream_agent_reply(agent, prompt):
    """流式调用 agent，逐段 yield 文本。"""
    payload = {"messages": [{"role": "user", "content": prompt}]}
    if hasattr(agent, "stream"):
        try:
            stream = agent.stream(payload, stream_mode="messages")
        except TypeError:
            stream = agent.stream(payload)
        for chunk in stream:
            text = extract_stream_chunk_text(chunk)
            if text:
                yield text
    else:
        result = agent.invoke(payload)
        text = extract_stream_chunk_text(result)
        if text:
            yield text


def _invoke_and_collect(agent, payload):
    """调用 agent 并收集完整文本输出。"""
    if hasattr(agent, "stream"):
        try:
            chunks = agent.stream(payload, stream_mode="messages")
        except TypeError:
            chunks = agent.stream(payload)
        return "".join(
            extract_stream_chunk_text(chunk) for chunk in chunks
        ).strip()
    result = agent.invoke(payload)
    return extract_stream_chunk_text(result).strip()


def _extract_json(text):
    """从 LLM 输出中提取 JSON，支持 markdown 代码块包裹。"""
    code_block = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if code_block:
        text = code_block.group(1)

    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试找到第一个 { 和最后一个 } 之间的内容
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    return None
