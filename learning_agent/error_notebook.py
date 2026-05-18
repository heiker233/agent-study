import json
from datetime import datetime
from pathlib import Path

from .quiz_models import AttemptRecord, DeficiencyRecord, QuizStats

DEFAULT_NOTEBOOK_PATH = Path("session_memory") / "error_notebook.json"


def load_notebook(path=DEFAULT_NOTEBOOK_PATH):
    """加载错题本数据，文件不存在则返回空结构。"""
    path = Path(path)
    if not path.exists():
        return _empty_notebook()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_notebook()
    if not isinstance(data, dict):
        return _empty_notebook()
    return data


def save_notebook(data, path=DEFAULT_NOTEBOOK_PATH):
    """保存错题本到 JSON 文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def add_attempt(notebook, record: AttemptRecord):
    """添加一条做题记录到错题本。

    算法题：无论对错都记录（用户需要标准代码参考）。
    判断题/选择题：只记录错题。
    """
    if record.type != "algorithm" and record.is_correct:
        _update_stats(notebook, record)
        return notebook

    entry = {
        "id": record.id,
        "type": record.type,
        "topic": record.topic,
        "subtopic": record.subtopic,
        "tags": record.tags,
        "difficulty": record.difficulty,
        "timestamp": record.timestamp,
        "question_text": record.question_text,
        "user_answer": record.user_answer,
        "is_correct": record.is_correct,
        "analysis": record.analysis,
        "standard_code": record.standard_code,
        "code_explanation": record.code_explanation,
        "correct_answer": record.correct_answer,
        "explanation": record.explanation,
    }
    notebook["attempts"].append(entry)

    if record.id not in notebook["done_question_ids"]:
        notebook["done_question_ids"].append(record.id)

    _update_stats(notebook, record)
    return notebook


def get_done_ids(notebook):
    """获取所有已做过的题目 ID 列表。"""
    return notebook.get("done_question_ids", [])


def mark_question_done(notebook, question_id):
    """标记题目已做过（即使没有记录到 attempts 中）。"""
    if question_id not in notebook["done_question_ids"]:
        notebook["done_question_ids"].append(question_id)
    return notebook


def get_attempts_by_topic(notebook, topic):
    """获取某个方向的所有做题记录。"""
    return [a for a in notebook["attempts"] if a.get("topic") == topic]


def get_incorrect_attempts(notebook):
    """获取所有错题。"""
    return [a for a in notebook["attempts"] if not a.get("is_correct")]


def get_current_difficulty(notebook):
    """获取当前自动难度。"""
    return notebook.get("current_difficulty", "medium")


def set_current_difficulty(notebook, difficulty):
    """设置当前难度。"""
    notebook["current_difficulty"] = difficulty
    return notebook


def _update_stats(notebook, record: AttemptRecord):
    """更新统计数据。"""
    stats = notebook.setdefault("stats", {
        "total_attempts": 0,
        "correct_count": 0,
        "by_type": {},
    })
    stats["total_attempts"] += 1
    if record.is_correct:
        stats["correct_count"] += 1

    type_stats = stats["by_type"].setdefault(record.type, {"total": 0, "correct": 0})
    type_stats["total"] += 1
    if record.is_correct:
        type_stats["correct"] += 1


def _empty_notebook():
    return {
        "attempts": [],
        "deficiencies": [],
        "done_question_ids": [],
        "current_difficulty": "medium",
        "stats": {
            "total_attempts": 0,
            "correct_count": 0,
            "by_type": {},
        },
    }
