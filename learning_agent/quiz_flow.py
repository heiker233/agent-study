from datetime import datetime

from .agent import build_quiz_agent, invoke_for_json, stream_agent_reply
from .deficiency_tracker import get_weak_tags, update_notebook_deficiencies
from .error_notebook import (
    add_attempt,
    get_current_difficulty,
    get_done_ids,
    load_notebook,
    mark_question_done,
    save_notebook,
)
from .quiz_models import AttemptRecord, QuestionType, QuizState
from .quiz_prompts import (
    build_evaluate_prompt,
    build_generate_prompt,
    build_quiz_system_prompt,
)


def generate_question(agent, quiz_state, notebook):
    """调用 LLM 生成一道新题目。返回题目 dict 或 None。"""
    done_ids = get_done_ids(notebook)
    deficiencies = notebook.get("deficiencies", [])
    weak_tags = get_weak_tags(deficiencies)

    difficulty = quiz_state.difficulty_override or get_current_difficulty(notebook)

    prompt = build_generate_prompt(
        question_type=quiz_state.question_type,
        topic=quiz_state.topic,
        subtopic=quiz_state.subtopic,
        difficulty=difficulty,
        done_ids=done_ids,
        weak_tags=weak_tags,
    )

    question = invoke_for_json(agent, prompt)
    if question is None:
        return None

    if "difficulty" not in question:
        question["difficulty"] = difficulty

    return question


def evaluate_algorithm_answer(agent, question, user_answer):
    """评估用户对算法题的回答。返回评估结果 dict 或 None。"""
    prompt = build_evaluate_prompt(
        question_text=question.get("question_text", ""),
        standard_approach=question.get("standard_approach", ""),
        user_answer=user_answer,
    )
    return invoke_for_json(agent, prompt)


def evaluate_true_false_answer(question, user_answer):
    """评估判断题答案。"""
    correct = question.get("correct_answer")
    user_bool = _parse_bool_answer(user_answer)

    if user_bool is None:
        return None

    is_correct = user_bool == correct
    return {
        "is_correct": is_correct,
        "correct_answer": "对" if correct else "错",
        "explanation": question.get("explanation", ""),
    }


def evaluate_multiple_choice_answer(question, user_answer):
    """评估选择题答案。"""
    correct_option = question.get("correct_option", "").upper()
    user_option = user_answer.strip().upper()

    if len(user_option) == 1 and user_option in "ABCD":
        pass
    else:
        for letter in "ABCD":
            if letter in user_option:
                user_option = letter
                break
        else:
            return None

    is_correct = user_option == correct_option
    return {
        "is_correct": is_correct,
        "correct_answer": correct_option,
        "explanation": question.get("explanation", ""),
    }


def record_attempt(notebook, quiz_state, question, user_answer, evaluation):
    """记录做题结果到错题本。"""
    record = AttemptRecord(
        id=question.get("id", f"unknown_{datetime.now().strftime('%Y%m%d_%H%M%S')}"),
        type=quiz_state.question_type,
        topic=quiz_state.topic,
        subtopic=question.get("subtopic", quiz_state.subtopic),
        tags=question.get("tags", []),
        difficulty=question.get("difficulty", quiz_state.difficulty),
        timestamp=datetime.now().isoformat(),
        question_text=_get_question_display_text(question, quiz_state.question_type),
        user_answer=user_answer,
        is_correct=evaluation.get("is_correct", False),
        analysis=evaluation.get("analysis", ""),
        standard_code=question.get("standard_code", ""),
        code_explanation=question.get("code_explanation", ""),
        correct_answer=evaluation.get("correct_answer", ""),
        explanation=evaluation.get("explanation", ""),
    )

    add_attempt(notebook, record)
    mark_question_done(notebook, record.id)
    update_notebook_deficiencies(notebook)
    return notebook


def format_question_display(question, question_type):
    """格式化题目显示文本。"""
    if question_type == "algorithm":
        text = question.get("question_text", "")
        return f"**【算法题 - {question.get('subtopic', '')} - {_difficulty_label(question.get('difficulty', ''))}】**\n\n{text}\n\n请描述你的解题思路（不需要写代码）。"

    elif question_type == "true_false":
        statement = question.get("statement", "")
        return f"**【判断题 - {question.get('subtopic', '')}】**\n\n{statement}\n\n请回答：对 还是 错？"

    elif question_type == "multiple_choice":
        text = question.get("question_text", "")
        options = question.get("options", {})
        options_text = "\n".join(f"  {k}. {v}" for k, v in sorted(options.items()))
        return f"**【选择题 - {question.get('subtopic', '')}】**\n\n{text}\n\n{options_text}\n\n请选择正确答案（A/B/C/D）。"

    return str(question)


def format_feedback(question, evaluation, question_type):
    """格式化评估反馈文本。"""
    is_correct = evaluation.get("is_correct", False)
    status = "✓ 正确！" if is_correct else "✗ 不正确"

    parts = [f"**{status}**\n"]

    if question_type == "algorithm":
        analysis = evaluation.get("analysis", "")
        if analysis:
            parts.append(f"**【分析】**\n{analysis}\n")

        code = question.get("standard_code", "")
        if code:
            parts.append(f"**【标准代码】**\n```python\n{code}\n```\n")

        explanation = question.get("code_explanation", "")
        if explanation:
            parts.append(f"**【代码逻辑】**\n{explanation}\n")

    else:
        correct_answer = evaluation.get("correct_answer", "")
        if correct_answer and not is_correct:
            parts.append(f"正确答案：**{correct_answer}**\n")

        explanation = evaluation.get("explanation", "")
        if explanation:
            parts.append(f"**【解析】**\n{explanation}\n")

    parts.append('\n准备好下一题了吗？输入"继续"做下一题，或者"换方向"切换练习内容。')
    return "\n".join(parts)


def build_chat_prompt(quiz_state, question, user_input, recent_messages=None):
    """构建做题对话中的 prompt（用于用户提问等非标准回答场景）。"""
    question_text = _get_question_display_text(question, quiz_state.question_type)
    system_prompt = build_quiz_system_prompt(quiz_state, question_text)

    context_parts = []
    if recent_messages:
        for msg in recent_messages[-6:]:
            role = "用户" if msg.get("role") == "user" else "教练"
            context_parts.append(f"{role}：{msg.get('content', '')}")

    context = "\n".join(context_parts)
    full_prompt = f"{system_prompt}\n\n【近期对话】\n{context}\n\n【用户最新输入】\n{user_input}"
    return full_prompt


def _parse_bool_answer(text):
    """解析用户的判断题回答。"""
    text = text.strip().lower()
    true_words = {"对", "正确", "是", "true", "t", "yes", "y", "1", "√"}
    false_words = {"错", "不对", "不正确", "否", "false", "f", "no", "n", "0", "×", "x"}
    if text in true_words:
        return True
    if text in false_words:
        return False
    return None


def _get_question_display_text(question, question_type):
    """获取题目的纯文本内容。"""
    if question_type == "algorithm":
        return question.get("question_text", "")
    elif question_type == "true_false":
        return question.get("statement", "")
    elif question_type == "multiple_choice":
        text = question.get("question_text", "")
        options = question.get("options", {})
        opts = " | ".join(f"{k}.{v}" for k, v in sorted(options.items()))
        return f"{text} [{opts}]"
    return str(question)


def _difficulty_label(difficulty):
    labels = {"easy": "简单", "medium": "中等", "hard": "困难"}
    return labels.get(difficulty, difficulty)
