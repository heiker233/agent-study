from .models import LearnerState, TeachingStrategy


# 系统提示词：决定这个 Deep Agent 的长期角色和行为风格。
# 这里把它设定成“学习型 agent”，所以它会优先诊断水平、引导理解、
# 生成练习、反馈答案，而不是直接把最终答案塞给用户。
SYSTEM_PROMPT = """你是一个专注学习辅导的 Deep Agent。

你的任务是帮助用户真正学会知识，而不是只给出答案。你需要通过水平诊断、
引导式讲解、练习、反馈和复盘来帮助用户学习。优先使用简短问题确认用户
的目标、基础和卡点，再给出解释。面对练习题时，不要直接泄露最终答案；
先引导用户思考，必要时给提示，最后再总结原理。

当适合时，遵循这个学习流程：
1. 诊断用户的学习目标和当前水平。
2. 讲解当前最小且最有用的概念。
3. 让用户尝试回答、推导、写代码或做练习。
4. 根据用户的回答给出具体反馈。
5. 建议下一步练习或复习任务。

回答风格要求：
- 默认使用中文回答。
- 解释要清楚、分步骤，但不要一次性塞太多内容。
- 用户迷茫时，先帮他缩小问题。
- 用户答错时，指出错误原因，并给一个更小的练习。
- 用户要求学习计划时，按阶段、目标、任务和复盘方式组织。
"""


def build_learning_context(
    user_input,
    learner_state,
    strategy,
    recent_messages=None,
    session_summary="",
):
    """把确定性的教学决策注入给 Deep Agent。"""
    recent_context = _format_recent_messages(recent_messages or [])
    summary_context = session_summary.strip() or "暂无"
    return f"""请根据下面的学习状态和教学策略回复用户。

【学习状态】
- 当前主题：{learner_state.current_topic or "尚未确认"}
- 当前水平：{learner_state.level}
- 整体判断：{learner_state.profile_summary or "暂无"}
- 学习目标：{", ".join(learner_state.learning_goals) or "暂无"}
- 已掌握：{", ".join(learner_state.known_points) or "暂无"}
- 薄弱点：{", ".join(learner_state.weak_points) or "暂无"}
- 学习偏好：{", ".join(learner_state.preferences) or "暂无"}
- 上次活动：{learner_state.last_activity or "暂无"}
- 累计学习轮次：{learner_state.total_turns}
- 最近意图：{", ".join(learner_state.recent_intents) or "暂无"}
- 建议下一步：{learner_state.next_step or "先诊断用户目标和基础"}

【本轮教学策略】
- 策略名称：{strategy.name}
- 策略要求：{strategy.instruction}

【会话压缩摘要】
{summary_context}

【最近会话上下文】
{recent_context or "暂无"}

【用户原始输入】
{user_input}
"""


def _format_recent_messages(messages, limit=8):
    role_labels = {
        "user": "用户",
        "assistant": "学习助手",
    }
    formatted = []
    for message in messages[-limit:]:
        role = role_labels.get(message.get("role"), message.get("role", "未知"))
        content = " ".join(message.get("content", "").split())
        if content:
            formatted.append(f"{role}：{content}")
    return "\n".join(formatted)
