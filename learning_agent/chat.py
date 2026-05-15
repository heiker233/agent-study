from .session import append_session_log
from .streaming import finish_learning_turn, prepare_learning_turn, stream_learning_reply


def run_learning_turn(agent, learner_state, user_input, session_log):
    """执行一轮学习对话，并同步写入 Markdown 会话记录。"""
    append_session_log(session_log, "你", user_input)
    prepared_turn = prepare_learning_turn(learner_state, user_input)
    agent_reply = "".join(stream_learning_reply(agent, prepared_turn))
    result = finish_learning_turn(
        learner_state,
        user_input,
        agent_reply,
        prepared_turn.intent,
        session_log,
        profile_agent=agent,
    )
    return result.reply, result.updated_state
