from dataclasses import dataclass, field

MAX_LEARNING_GOALS = 10
MAX_KNOWN_POINTS = 30
MAX_WEAK_POINTS = 30
MAX_PREFERENCES = 10
MAX_RECENT_INTENTS = 5
MAX_PROFILE_SUMMARY_CHARS = 800


@dataclass
class LearnerState:
    """记录用户当前学习状态，方便 agent 按连续学习过程回应。"""

    current_topic: str = ""
    level: str = "unknown"
    known_points: list[str] = field(default_factory=list)
    weak_points: list[str] = field(default_factory=list)
    learning_goals: list[str] = field(default_factory=list)
    preferences: list[str] = field(default_factory=list)
    profile_summary: str = ""
    last_activity: str = ""
    next_step: str = ""
    total_turns: int = 0
    recent_intents: list[str] = field(default_factory=list)
    updated_at: str = ""


@dataclass(frozen=True)
class TeachingStrategy:
    """描述本轮对话应该采用的教学策略。"""

    name: str
    instruction: str

