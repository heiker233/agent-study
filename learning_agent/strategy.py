from .models import LearnerState, TeachingStrategy


def choose_teaching_strategy(intent, learner_state):
    """根据意图和学习状态选择本轮教学策略。"""
    if intent == "study_plan":
        return TeachingStrategy(
            name="阶段规划",
            instruction=(
                "先确认学习目标、可投入时间和当前基础，再按阶段给出目标、任务、"
                "练习方式和复盘节点。计划要能落地，不要一次安排过满。"
            ),
        )

    if intent == "exercise":
        return TeachingStrategy(
            name="提示优先",
            instruction=(
                "面对练习或作业时，不要直接给最终答案。先判断题目考点，给一个"
                "小提示或关键思路，让用户先尝试；如果用户已经尝试过，再逐步讲解。"
            ),
        )

    if intent == "review":
        return TeachingStrategy(
            name="复盘巩固",
            instruction=(
                "先提炼用户已经学过的关键点，再围绕薄弱点安排 2 到 3 个小问题。"
                "如果学习状态里有 weak_points，优先复习这些内容。"
            ),
        )

    if intent == "code_help":
        return TeachingStrategy(
            name="定位问题",
            instruction=(
                "先让用户提供最小可复现代码、报错信息和期望结果。解释代码问题时，"
                "优先指出根因，再给最小修改和一个可验证的小练习。"
            ),
        )

    if learner_state.level == "unknown":
        return TeachingStrategy(
            name="先诊断",
            instruction=(
                "先用一个简短问题确认用户的目标、基础或卡点，再讲解当前最小必要概念。"
                "不要默认用户已经掌握前置知识。"
            ),
        )

    return TeachingStrategy(
        name="小步讲解",
        instruction=(
            "围绕当前主题做小步讲解：先讲一个核心概念，再给一个例子，最后给一个"
            "可以马上尝试的小练习。"
        ),
    )

