from dataclasses import dataclass, field
from enum import Enum


class QuestionType(Enum):
    ALGORITHM = "algorithm"
    TRUE_FALSE = "true_false"
    MULTIPLE_CHOICE = "multiple_choice"


QUESTION_TYPE_LABELS = {
    QuestionType.ALGORITHM: "算法题",
    QuestionType.TRUE_FALSE: "判断题",
    QuestionType.MULTIPLE_CHOICE: "选择题",
}

DIFFICULTY_LEVELS = ("easy", "medium", "hard")

RECOMMENDED_TOPICS = [
    "数据结构",
    "算法",
    "Python基础",
    "计算机网络",
    "数据库",
    "操作系统",
    "设计模式",
    "Web开发",
]


@dataclass
class AttemptRecord:
    """单次做题记录。"""

    id: str
    type: str
    topic: str
    subtopic: str
    tags: list[str]
    difficulty: str
    timestamp: str
    question_text: str
    user_answer: str
    is_correct: bool
    analysis: str = ""
    standard_code: str = ""
    code_explanation: str = ""
    correct_answer: str = ""
    explanation: str = ""


@dataclass
class DeficiencyRecord:
    """薄弱点统计。"""

    tag: str
    total: int = 0
    incorrect: int = 0
    last_seen: str = ""
    note: str = ""


@dataclass
class QuizStats:
    """做题统计。"""

    total_attempts: int = 0
    correct_count: int = 0
    by_type: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass
class QuizState:
    """当前做题会话状态（存在 session_state 中，不持久化）。"""

    topic: str = ""
    subtopic: str = ""
    question_type: str = ""
    current_question: dict = field(default_factory=dict)
    difficulty: str = "medium"
    difficulty_override: str = ""
    questions_this_session: int = 0
    awaiting_answer: bool = False
