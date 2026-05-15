"""开发调试用 CLI 入口；日常使用请运行 Streamlit 前端 app.py。"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from learning_agent import (
    append_session_log,
    build_agent,
    create_session_log,
    load_learner_state,
    run_learning_turn,
    save_learner_state,
)


def main():
    # 读取当前目录下的 .env 文件，把配置加载到环境变量里。
    load_dotenv()

    # 没有 key 时不继续启动 agent，避免后面 OpenAI 客户端抛出复杂错误。
    if not os.getenv("OPENAI_API_KEY"):
        print("未检测到 OPENAI_API_KEY。")
        print("请根据 .env.example 创建 .env 文件，并填入你的 API key。")
        sys.exit(1)

    # 构建 Deep Agent 实例。真正的模型和中转站配置都在 build_agent() 里完成。
    agent = build_agent()
    session_log = create_session_log()
    profile_path = Path("session_memory") / "learner_profile.json"
    learner_state = load_learner_state(profile_path)

    print("学习型 Deep Agent 调试入口已启动。输入 exit、quit 或 q 退出。")
    print("正式使用请运行：python -m streamlit run app.py")
    print(f"本次会话记录会保存到：{session_log}\n")
    print(f"长期学习画像会保存到：{profile_path}\n")

    # 最小命令行聊天循环：用于绕过前端调试后端行为。
    while True:
        user_input = input("你：").strip()

        # 输入 exit / quit / q 时退出程序。
        if user_input.lower() in {"exit", "quit", "q"}:
            append_session_log(session_log, "系统", "用户结束了本次会话。")
            break

        # 空输入直接跳过，不调用模型。
        if not user_input:
            continue

        agent_reply, learner_state = run_learning_turn(
            agent=agent,
            learner_state=learner_state,
            user_input=user_input,
            session_log=session_log,
        )
        save_learner_state(learner_state, profile_path)
        print(f"\n学习助手：{agent_reply}\n")


if __name__ == "__main__":
    main()
