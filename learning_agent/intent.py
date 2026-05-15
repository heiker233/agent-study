from .models import LearnerState


def classify_intent(user_input):
    """用轻量规则识别用户本轮学习意图。"""
    text = user_input.lower()

    study_plan_keywords = ("学习计划", "学习路线", "规划", "路线图", "怎么学", "计划")
    exercise_keywords = ("题", "练习", "作业", "答案", "解题", "证明", "选择题", "填空")
    review_keywords = ("复习", "总结", "回顾", "巩固", "错题")
    code_keywords = ("代码", "报错", "bug", "异常", "traceback", "debug", "运行不了")

    if any(keyword in text for keyword in study_plan_keywords):
        return "study_plan"
    if any(keyword in text for keyword in exercise_keywords):
        return "exercise"
    if any(keyword in text for keyword in review_keywords):
        return "review"
    if any(keyword in text for keyword in code_keywords):
        return "code_help"
    return "concept_question"


def infer_topic(user_input, learner_state):
    """从用户输入中粗略推断当前主题，保留已有主题作为优先上下文。"""
    if learner_state.current_topic:
        return learner_state.current_topic

    topic_keywords = {
        "Python 函数": ("函数", "return", "参数", "def"),
        "Python 基础": ("python", "变量", "列表", "字典", "循环"),
        "编程调试": ("报错", "bug", "异常", "traceback"),
        "学习方法": ("怎么学", "学习计划", "路线"),
    }

    lowered = user_input.lower()
    for topic, keywords in topic_keywords.items():
        if any(keyword in lowered for keyword in keywords):
            return topic
    return learner_state.current_topic

