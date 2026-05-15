from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI

from .config import load_app_config
from .prompts import SYSTEM_PROMPT


def build_agent(config=None):
    config = config or load_app_config()

    # ChatOpenAI 是 LangChain 的 OpenAI 兼容模型封装。
    # 这里显式创建 ChatOpenAI，而不是直接传字符串模型名，
    # 这样才能把第三方中转站的 base_url 传进去。
    model = ChatOpenAI(
        model=config.model_name,
        api_key=config.api_key,
        base_url=config.base_url or None,
        temperature=config.temperature,
        timeout=config.timeout_seconds,
    )

    # create_deep_agent 会创建一个基于 LangGraph 的 Deep Agent。
    # tools: agent 可调用的工具列表；后续可以加入 Tavily 搜索等工具。
    return create_deep_agent(
        model=model,
        tools=[],
        system_prompt=SYSTEM_PROMPT,
    )
