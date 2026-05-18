"""开发调试用 CLI 入口；日常使用请运行 Streamlit 前端 app.py。"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from learning_agent.agent import build_quiz_agent, invoke_for_json, stream_agent_reply
from learning_agent.config import load_app_config
from learning_agent.deficiency_tracker import get_weak_tags, suggest_difficulty, update_notebook_deficiencies
from learning_agent.error_notebook import (
    get_current_difficulty,
    get_done_ids,
    load_notebook,
    save_notebook,
)
from learning_agent.quiz_flow import (
    build_chat_prompt,
    evaluate_algorithm_answer,
    evaluate_multiple_choice_answer,
    evaluate_true_false_answer,
    format_feedback,
    format_question_display,
    generate_question,
    record_attempt,
)
from learning_agent.quiz_models import QUESTION_TYPE_LABELS, RECOMMENDED_TOPICS, QuestionType, QuizState


NOTEBOOK_PATH = Path("session_memory") / "error_notebook.json"


def main():
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        print("未检测到 OPENAI_API_KEY。")
        print("请根据 .env.example 创建 .env 文件，并填入你的 API key。")
        sys.exit(1)

    config = load_app_config()
    agent = build_quiz_agent(config)
    notebook = load_notebook(NOTEBOOK_PATH)
    quiz_state = QuizState()

    print("编程学习教练 CLI 调试入口已启动。输入 exit/quit/q 退出。")
    print("正式使用请运行：python -m streamlit run app.py\n")

    # 选择方向
    print("你想练习哪个方向？")
    print(f"推荐方向：{'、'.join(RECOMMENDED_TOPICS)}")
    print("也可以输入任何你想练习的方向。\n")

    topic = input("方向：").strip()
    if not topic:
        topic = "数据结构"
    quiz_state.topic = topic

    # 选择题型
    print("\n选择题型：")
    for i, (qt, label) in enumerate(QUESTION_TYPE_LABELS.items(), 1):
        print(f"  {i}. {label}")
    type_input = input("题型 (1/2/3)：").strip()
    type_map = {"1": "algorithm", "2": "true_false", "3": "multiple_choice"}
    quiz_state.question_type = type_map.get(type_input, "algorithm")
    quiz_state.difficulty = get_current_difficulty(notebook)

    print(f"\n开始练习 {topic} - {_type_label(quiz_state.question_type)}！\n")

    messages = []

    while True:
        # 生成题目
        print("正在出题...")
        question = generate_question(agent, quiz_state, notebook)
        if question is None:
            print("出题失败，重试中...")
            continue

        quiz_state.current_question = question
        quiz_state.awaiting_answer = True

        display = format_question_display(question, quiz_state.question_type)
        print(f"\n{display}\n")

        # 等待用户回答（支持中途提问）
        while quiz_state.awaiting_answer:
            user_input = input("你：").strip()

            if user_input.lower() in {"exit", "quit", "q"}:
                save_notebook(notebook, NOTEBOOK_PATH)
                print("再见！")
                return

            if user_input in {"跳过", "不会", "看答案"}:
                evaluation = {"is_correct": False, "analysis": "用户跳过", "weak_tags": []}
                if quiz_state.question_type == "true_false":
                    correct = question.get("correct_answer")
                    evaluation["correct_answer"] = "对" if correct else "错"
                    evaluation["explanation"] = question.get("explanation", "")
                elif quiz_state.question_type == "multiple_choice":
                    evaluation["correct_answer"] = question.get("correct_option", "")
                    evaluation["explanation"] = question.get("explanation", "")

                notebook = record_attempt(notebook, quiz_state, question, "(跳过)", evaluation)
                save_notebook(notebook, NOTEBOOK_PATH)
                feedback = format_feedback(question, evaluation, quiz_state.question_type)
                print(f"\n{feedback}\n")
                quiz_state.awaiting_answer = False
                quiz_state.questions_this_session += 1
                break

            if user_input in {"换方向", "换题型"}:
                save_notebook(notebook, NOTEBOOK_PATH)
                print("请重新启动选择新方向。")
                return

            if user_input in {"继续", "下一题"}:
                quiz_state.awaiting_answer = False
                break

            # 尝试评估答案
            if quiz_state.question_type == "algorithm":
                print("正在评估...")
                evaluation = evaluate_algorithm_answer(agent, question, user_input)
                if evaluation is None:
                    evaluation = {"is_correct": False, "analysis": "评估失败", "weak_tags": []}
            elif quiz_state.question_type == "true_false":
                evaluation = evaluate_true_false_answer(question, user_input)
                if evaluation is None:
                    # 可能是提问而非回答
                    prompt = build_chat_prompt(quiz_state, question, user_input, messages)
                    reply = "".join(stream_agent_reply(agent, prompt))
                    print(f"\n教练：{reply}\n")
                    messages.append({"role": "user", "content": user_input})
                    messages.append({"role": "assistant", "content": reply})
                    continue
            elif quiz_state.question_type == "multiple_choice":
                evaluation = evaluate_multiple_choice_answer(question, user_input)
                if evaluation is None:
                    prompt = build_chat_prompt(quiz_state, question, user_input, messages)
                    reply = "".join(stream_agent_reply(agent, prompt))
                    print(f"\n教练：{reply}\n")
                    messages.append({"role": "user", "content": user_input})
                    messages.append({"role": "assistant", "content": reply})
                    continue
            else:
                evaluation = {"is_correct": False, "analysis": "未知题型"}

            notebook = record_attempt(notebook, quiz_state, question, user_input, evaluation)
            save_notebook(notebook, NOTEBOOK_PATH)
            feedback = format_feedback(question, evaluation, quiz_state.question_type)
            print(f"\n{feedback}\n")
            quiz_state.awaiting_answer = False
            quiz_state.questions_this_session += 1

        # 更新难度
        new_diff = suggest_difficulty(notebook)
        if not quiz_state.difficulty_override:
            quiz_state.difficulty = new_diff

        # 等待继续
        cont = input("按回车继续下一题，输入 q 退出：").strip()
        if cont.lower() in {"exit", "quit", "q"}:
            save_notebook(notebook, NOTEBOOK_PATH)
            print("再见！")
            return


def _type_label(question_type):
    labels = {"algorithm": "算法题", "true_false": "判断题", "multiple_choice": "选择题"}
    return labels.get(question_type, question_type)


if __name__ == "__main__":
    main()
