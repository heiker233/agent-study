from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from learning_agent.agent import build_quiz_agent, invoke_for_text, stream_agent_reply
from learning_agent.config import load_app_config, save_app_config, update_app_config
from learning_agent.context import (
    context_usage_ratio,
    estimate_tokens,
    read_context_summary_state,
    write_context_summary,
)
from learning_agent.deficiency_tracker import get_weak_tags, suggest_difficulty
from learning_agent.error_notebook import (
    get_current_difficulty,
    get_incorrect_attempts,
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
from learning_agent.quiz_models import (
    DIFFICULTY_LEVELS,
    QUESTION_TYPE_LABELS,
    RECOMMENDED_TOPICS,
    QuestionType,
    QuizState,
)
from learning_agent.quiz_prompts import build_quiz_system_prompt
from learning_agent.session import (
    append_session_log,
    create_session_log,
    list_session_logs,
    read_session_messages,
)


SESSION_DIR = Path("session_memory")
NOTEBOOK_PATH = SESSION_DIR / "error_notebook.json"


def build_start_practice_message(topic, question_type_label):
    return f"{topic} - {question_type_label}"


def should_show_chat_input(quiz_state, messages, active_session_path):
    return bool(active_session_path or quiz_state.topic or messages)


def sidebar_action_labels():
    return ("新建会话", "删除当前")


def render_app_styles():
    """注入少量页面样式，让聊天区更接近常见 AI 对话布局。"""
    st.markdown(
        """
        <style>
        .st-key-chat_shell {
            min-height: calc(100vh - 8rem);
            display: flex;
            flex-direction: column;
        }

        .st-key-chat_transcript {
            height: calc(100vh - 14rem);
            max-height: calc(100vh - 14rem);
            min-height: 0;
        }

        .st-key-chat_transcript [data-testid="stChatMessage"] {
            margin-bottom: 0.25rem;
            padding-top: 0.25rem;
            padding-bottom: 0.25rem;
        }

        .st-key-chat_transcript [data-testid="stChatMessageContent"] > div,
        .st-key-chat_transcript [data-testid="stMarkdownContainer"] > :last-child {
            margin-bottom: 0;
        }

        .st-key-chat_input_bar {
            position: sticky;
            bottom: 0;
            z-index: 2;
            padding-top: 0.35rem;
            background: var(--background-color);
        }

        .st-key-chat_input_bar [data-testid="stChatInput"] {
            margin-bottom: 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def scroll_chat_to_latest():
    """把聊天滚动容器定位到最新消息，用户向上滚动查看历史。"""
    components.html(
        """
        <script>
        const scrollToLatestChatMessage = () => {
            const doc = window.parent.document;
            const root = doc.querySelector('.st-key-chat_transcript');
            if (!root) {
                return;
            }

            const candidates = Array.from(root.querySelectorAll('div, section'))
                .filter((el) => {
                    const hasChatMessage = Boolean(el.querySelector('[data-testid="stChatMessage"]'));
                    return hasChatMessage && el.scrollHeight > el.clientHeight + 8;
                })
                .sort((a, b) => a.clientHeight - b.clientHeight);

            const target = candidates[0] || root;
            target.scrollTop = target.scrollHeight;
        };

        requestAnimationFrame(scrollToLatestChatMessage);
        setTimeout(scrollToLatestChatMessage, 80);
        setTimeout(scrollToLatestChatMessage, 240);
        </script>
        """,
        height=0,
        width=0,
    )


def ensure_session_state():
    if "app_config" not in st.session_state:
        st.session_state.app_config = load_app_config()
    if "agent" not in st.session_state:
        cfg = st.session_state.app_config
        st.session_state.agent = build_quiz_agent(cfg) if cfg.api_key else None
    if "quiz_state" not in st.session_state:
        st.session_state.quiz_state = QuizState()
    if "notebook" not in st.session_state:
        st.session_state.notebook = load_notebook(NOTEBOOK_PATH)
    if "generating" not in st.session_state:
        st.session_state.generating = False
    if "active_session_path" not in st.session_state:
        sessions = list_session_logs(SESSION_DIR)
        if sessions:
            st.session_state.active_session_path = sessions[0].path
        else:
            st.session_state.active_session_path = None
    if "messages" not in st.session_state:
        if st.session_state.active_session_path:
            st.session_state.messages = read_session_messages(
                st.session_state.active_session_path
            )
        else:
            st.session_state.messages = []


def render_left_sidebar():
    st.subheader("练习设置")

    # 方向选择
    st.markdown("**学习方向**")
    topic_options = RECOMMENDED_TOPICS + ["自定义..."]
    selected_topic = st.selectbox(
        "选择方向",
        topic_options,
        index=topic_options.index(st.session_state.quiz_state.topic)
        if st.session_state.quiz_state.topic in topic_options
        else 0,
        label_visibility="collapsed",
    )

    custom_topic = ""
    if selected_topic == "自定义...":
        custom_topic = st.text_input("输入自定义方向", value="")

    # 题型选择
    st.markdown("**题型**")
    type_options = list(QUESTION_TYPE_LABELS.values())
    type_keys = list(QUESTION_TYPE_LABELS.keys())
    current_type_idx = 0
    if st.session_state.quiz_state.question_type:
        try:
            qt = QuestionType(st.session_state.quiz_state.question_type)
            current_type_idx = type_keys.index(qt)
        except (ValueError, IndexError):
            pass
    selected_type_label = st.selectbox(
        "选择题型", type_options, index=current_type_idx, label_visibility="collapsed"
    )
    selected_type = type_keys[type_options.index(selected_type_label)]

    # 难度
    st.markdown("**难度**")
    auto_diff = get_current_difficulty(st.session_state.notebook)
    diff_labels = {"easy": "简单", "medium": "中等", "hard": "困难"}
    st.caption(f"自动推荐：{diff_labels.get(auto_diff, auto_diff)}")
    override = st.selectbox(
        "手动覆盖",
        ["自动"] + list(diff_labels.values()),
        index=0,
        label_visibility="collapsed",
    )

    # 开始做题按钮
    if st.button("开始做题", use_container_width=True, type="primary"):
        topic = custom_topic.strip() if selected_topic == "自定义..." else selected_topic
        if not topic:
            st.warning("请选择或输入学习方向")
            return

        diff_override = ""
        if override != "自动":
            rev_labels = {v: k for k, v in diff_labels.items()}
            diff_override = rev_labels.get(override, "")

        st.session_state.quiz_state = QuizState(
            topic=topic,
            question_type=selected_type.value,
            difficulty=diff_override or auto_diff,
            difficulty_override=diff_override,
        )
        # 创建新会话文件，并把本次练习意图作为用户的第一条消息。
        st.session_state.active_session_path = create_session_log()
        msg = build_start_practice_message(topic, QUESTION_TYPE_LABELS[selected_type])
        st.session_state.messages = [{"role": "user", "content": msg}]
        _save_msg("你", msg)
        st.session_state.generating = True
        st.rerun()

    # 会话历史
    st.divider()
    st.subheader("历史会话")

    new_label, delete_label = sidebar_action_labels()
    col_new, col_del = st.columns(2)
    with col_new:
        if st.button(new_label, use_container_width=True):
            st.session_state.active_session_path = create_session_log()
            st.session_state.messages = []
            st.session_state.quiz_state = QuizState()
            st.session_state.generating = False
            st.rerun()
    with col_del:
        if st.button(delete_label, use_container_width=True, type="secondary"):
            _delete_current_session()

    sessions = list_session_logs(SESSION_DIR)
    if sessions:
        for session in sessions[:10]:
            is_active = Path(st.session_state.active_session_path) == session.path
            prefix = "▶ " if is_active else ""
            label = f"{prefix}{session.title} ({session.message_count}条)"
            if st.button(label, key=str(session.path), use_container_width=True):
                st.session_state.active_session_path = session.path
                st.session_state.messages = read_session_messages(session.path)
                st.session_state.quiz_state = QuizState()
                st.session_state.generating = False
                st.rerun()
    else:
        st.caption("暂无历史会话")


def render_chat():
    st.title("编程学习教练")
    qs = st.session_state.quiz_state

    if not should_show_chat_input(
        qs,
        st.session_state.messages,
        st.session_state.get("active_session_path"),
    ):
        st.info('请在左侧选择学习方向和题型，然后点击"开始做题"，或点击"新建会话"直接提问。')
        return

    if not qs.topic and not st.session_state.messages:
        st.info("当前是普通聊天会话，你可以直接输入问题，或在左侧开始做题。")

    if qs.topic:
        st.caption(f"方向：{qs.topic} | 题型：{_type_label(qs.question_type)} | 难度：{_diff_label(qs.difficulty)} | 本次已做：{qs.questions_this_session} 题")

    with st.container(border=False, key="chat_shell"):
        with st.container(height=480, border=False, key="chat_transcript"):
            # 保持消息按时间正序渲染，滚动位置自动停在最新消息。
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

            # 如果需要生成题目
            if st.session_state.generating:
                _generate_and_show_question()
                return

        with st.container(border=False, key="chat_input_bar"):
            user_input = st.chat_input("输入你的回答，或者提问任何疑惑")

        if user_input:
            _handle_user_input(user_input)

    scroll_chat_to_latest()


def _generate_and_show_question():
    """生成新题目并显示。"""
    agent = st.session_state.agent
    if agent is None:
        st.error("请先在右侧设置 API Key。")
        st.session_state.generating = False
        return

    with st.chat_message("assistant"):
        with st.spinner("正在出题..."):
            question = generate_question(
                agent, st.session_state.quiz_state, st.session_state.notebook
            )

    if question is None:
        msg = "出题失败，请重试。可能是模型返回格式不正确。"
        st.session_state.messages.append({"role": "assistant", "content": msg})
        _save_msg("学习助手", msg)
        st.session_state.generating = False
        st.rerun()
        return

    st.session_state.quiz_state.current_question = question
    st.session_state.quiz_state.awaiting_answer = True
    st.session_state.generating = False

    display_text = format_question_display(question, st.session_state.quiz_state.question_type)
    st.session_state.messages.append({"role": "assistant", "content": display_text})
    _save_msg("学习助手", display_text)
    st.rerun()


def _handle_user_input(user_input):
    """处理用户输入：判断是回答、提问还是控制指令。"""
    st.session_state.messages.append({"role": "user", "content": user_input})
    _save_msg("你", user_input)

    qs = st.session_state.quiz_state
    lower_input = user_input.strip().lower()

    # 控制指令
    if _is_next_command(lower_input):
        st.session_state.generating = True
        msg = "好的，下一题来了！"
        st.session_state.messages.append({"role": "assistant", "content": msg})
        st.rerun()
        return

    if _is_reset_command(lower_input):
        st.session_state.quiz_state = QuizState()
        st.session_state.messages = []
        st.session_state.generating = False
        st.rerun()
        return

    if _is_skip_command(lower_input):
        _handle_skip()
        return

    # 如果有当前题目且在等待回答
    if qs.awaiting_answer and qs.current_question:
        _evaluate_answer(user_input)
        return

    # 否则当作自由对话（提问）
    _handle_free_chat(user_input)


def _evaluate_answer(user_answer):
    """评估用户的回答。"""
    qs = st.session_state.quiz_state
    question = qs.current_question
    agent = st.session_state.agent

    with st.chat_message("user"):
        st.markdown(user_answer)

    with st.chat_message("assistant"):
        with st.spinner("正在评估..."):
            if qs.question_type == "algorithm":
                evaluation = evaluate_algorithm_answer(agent, question, user_answer)
                if evaluation is None:
                    evaluation = {"is_correct": False, "analysis": "评估失败，请重试。", "weak_tags": []}
            elif qs.question_type == "true_false":
                evaluation = evaluate_true_false_answer(question, user_answer)
                if evaluation is None:
                    msg = '请回答"对"或"错"。'
                    st.session_state.messages.append({"role": "assistant", "content": msg})
                    st.rerun()
                    return
            elif qs.question_type == "multiple_choice":
                evaluation = evaluate_multiple_choice_answer(question, user_answer)
                if evaluation is None:
                    msg = "请选择 A、B、C 或 D。"
                    st.session_state.messages.append({"role": "assistant", "content": msg})
                    st.rerun()
                    return
            else:
                evaluation = {"is_correct": False, "analysis": "未知题型"}

    # 记录到错题本
    notebook = record_attempt(
        st.session_state.notebook, qs, question, user_answer, evaluation
    )
    st.session_state.notebook = notebook
    save_notebook(notebook, NOTEBOOK_PATH)

    # 生成反馈
    feedback = format_feedback(question, evaluation, qs.question_type)
    st.session_state.messages.append({"role": "assistant", "content": feedback})
    _save_msg("学习助手", feedback)
    _save_msg("学习助手", feedback)

    # 更新状态
    st.session_state.quiz_state.awaiting_answer = False
    st.session_state.quiz_state.current_question = {}
    st.session_state.quiz_state.questions_this_session += 1

    # 更新难度
    new_diff = suggest_difficulty(notebook)
    if not qs.difficulty_override:
        st.session_state.quiz_state.difficulty = new_diff

    st.rerun()


def _handle_skip():
    """用户跳过当前题目，直接显示答案。"""
    qs = st.session_state.quiz_state
    question = qs.current_question

    if not question:
        st.session_state.messages.append({"role": "assistant", "content": "当前没有题目可以跳过。"})
        st.rerun()
        return

    # 构造一个"跳过"的评估结果
    evaluation = {"is_correct": False, "analysis": "用户选择跳过此题。", "weak_tags": []}
    if qs.question_type == "true_false":
        correct = question.get("correct_answer")
        evaluation["correct_answer"] = "对" if correct else "错"
        evaluation["explanation"] = question.get("explanation", "")
    elif qs.question_type == "multiple_choice":
        evaluation["correct_answer"] = question.get("correct_option", "")
        evaluation["explanation"] = question.get("explanation", "")

    notebook = record_attempt(
        st.session_state.notebook, qs, question, "(跳过)", evaluation
    )
    st.session_state.notebook = notebook
    save_notebook(notebook, NOTEBOOK_PATH)

    feedback = format_feedback(question, evaluation, qs.question_type)
    st.session_state.messages.append({"role": "assistant", "content": feedback})
    _save_msg("学习助手", feedback)

    st.session_state.quiz_state.awaiting_answer = False
    st.session_state.quiz_state.current_question = {}
    st.session_state.quiz_state.questions_this_session += 1
    st.rerun()


def _handle_free_chat(user_input):
    """处理做题过程中的自由提问。"""
    agent = st.session_state.agent
    if agent is None:
        st.session_state.messages.append({"role": "assistant", "content": "请先设置 API Key。"})
        st.rerun()
        return

    qs = st.session_state.quiz_state
    question = qs.current_question
    prompt = build_chat_prompt(qs, question, user_input, st.session_state.messages)

    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        reply = st.write_stream(stream_agent_reply(agent, prompt))

    st.session_state.messages.append({"role": "assistant", "content": reply})
    _save_msg("学习助手", reply)
    st.rerun()


def render_right_sidebar():
    # 上下文状态
    _render_context_panel()

    st.divider()

    # 错题统计
    st.subheader("做题统计")
    notebook = st.session_state.notebook
    stats = notebook.get("stats", {})
    total = stats.get("total_attempts", 0)
    correct = stats.get("correct_count", 0)
    rate = correct / total if total > 0 else 0

    col1, col2 = st.columns(2)
    col1.metric("总题数", total)
    col2.metric("正确率", f"{rate:.0%}")

    by_type = stats.get("by_type", {})
    if by_type:
        st.caption("按题型统计：")
        type_labels = {"algorithm": "算法题", "true_false": "判断题", "multiple_choice": "选择题"}
        for t, s in by_type.items():
            t_total = s.get("total", 0)
            t_correct = s.get("correct", 0)
            t_rate = t_correct / t_total if t_total > 0 else 0
            st.caption(f"  {type_labels.get(t, t)}：{t_correct}/{t_total} ({t_rate:.0%})")

    # 薄弱点
    st.divider()
    st.subheader("薄弱点分析")
    deficiencies = notebook.get("deficiencies", [])
    if deficiencies:
        for d in deficiencies[:8]:
            error_rate = d["incorrect"] / max(d["total"], 1)
            st.progress(error_rate, text=f"{d['tag']}：{d['note']}")
    else:
        st.info("还没有做题记录，开始练习后这里会显示薄弱点分析。")

    # 错题本
    st.divider()
    st.subheader("错题本")
    wrong_attempts = get_incorrect_attempts(notebook)
    if wrong_attempts:
        with st.expander(f"查看错题 ({len(wrong_attempts)} 题)", expanded=False):
            for attempt in reversed(wrong_attempts[-10:]):
                st.markdown(f"**{attempt.get('topic', '')} - {attempt.get('subtopic', '')}**")
                st.caption(attempt.get("question_text", "")[:100])
                if attempt.get("correct_answer"):
                    st.caption(f"正确答案：{attempt['correct_answer']}")
                st.markdown("---")
    else:
        st.info("还没有错题记录。")

    # 模型设置
    st.divider()
    with st.expander("模型设置", expanded=False):
        _render_model_settings()


def _render_model_settings():
    config = st.session_state.app_config
    with st.form("model_settings_form"):
        base_url = st.text_input("基础 URL", value=config.base_url)
        api_key = st.text_input("API Key", value=config.api_key, type="password")
        model_name = st.text_input("模型名称", value=config.model_name)
        submitted = st.form_submit_button("应用设置", use_container_width=True)

    if submitted:
        updated_config = update_app_config(
            config, api_key=api_key, base_url=base_url, model_name=model_name
        )
        save_app_config(updated_config)
        st.session_state.app_config = updated_config
        st.session_state.agent = build_quiz_agent(updated_config) if updated_config.api_key else None
        st.success("设置已应用")
        st.rerun()


def _render_context_panel():
    """显示当前会话的上下文使用情况，提供手动压缩按钮。"""
    st.subheader("上下文状态")
    session_path = st.session_state.get("active_session_path")
    messages = st.session_state.messages
    msg_count = len(messages)
    model_context = st.session_state.app_config.model_context_tokens

    # 估算当前消息总 token
    all_text = "".join(m.get("content", "") for m in messages)
    tokens = estimate_tokens(all_text)
    usage = tokens / model_context if model_context > 0 else 0

    st.progress(min(1.0, usage), text=f"上下文：约 {usage:.0%}")
    st.caption(f"消息数：{msg_count} | 估算 token：{tokens} / {model_context}")

    # 显示已有摘要
    if session_path and Path(session_path).exists():
        summary_state = read_context_summary_state(session_path)
        if summary_state.text:
            with st.expander("会话摘要", expanded=False):
                st.markdown(summary_state.text)
            st.caption(f"已压缩 {summary_state.compressed_message_count} 条消息")

    # 手动压缩按钮
    if msg_count > 6 and st.button("压缩上下文", use_container_width=True):
        _compress_context_manually()


def _compress_context_manually():
    """手动触发上下文压缩：将旧消息压缩为摘要。"""
    agent = st.session_state.agent
    session_path = st.session_state.get("active_session_path")
    if not agent or not session_path:
        st.toast("无法压缩：缺少 agent 或会话")
        return

    messages = st.session_state.messages
    # 保留最近 6 条，压缩其余
    to_compress = messages[:-6] if len(messages) > 6 else []
    if not to_compress:
        st.toast("消息太少，无需压缩")
        return

    # 构建压缩 prompt
    transcript = "\n".join(
        f"{'用户' if m['role'] == 'user' else '教练'}：{m['content'][:200]}"
        for m in to_compress
    )
    existing_state = read_context_summary_state(session_path)
    prompt = (
        "请把下面的学习对话压缩成 300-500 字的中文摘要，保留关键信息：\n"
        "- 做了哪些题、哪些对哪些错\n"
        "- 用户暴露的薄弱点\n"
        "- 未解决的疑问\n\n"
        f"【已有摘要】\n{existing_state.text or '暂无'}\n\n"
        f"【新增对话】\n{transcript}\n\n"
        "请只输出摘要正文。"
    )

    with st.spinner("正在压缩上下文..."):
        summary = invoke_for_text(agent, prompt)

    if summary:
        write_context_summary(session_path, summary, compressed_message_count=len(messages) - 6)
        st.toast("上下文已压缩")
        st.rerun()


def _is_next_command(text):
    return text in {"继续", "下一题", "next", "继续做题", "再来一题"}


def _is_reset_command(text):
    return text in {"换方向", "换题型", "重新开始", "reset"}


def _is_skip_command(text):
    return text in {"不会", "跳过", "skip", "放弃", "看答案"}


def _type_label(question_type):
    labels = {"algorithm": "算法题", "true_false": "判断题", "multiple_choice": "选择题"}
    return labels.get(question_type, question_type)


def _diff_label(difficulty):
    labels = {"easy": "简单", "medium": "中等", "hard": "困难"}
    return labels.get(difficulty, difficulty)


def _save_msg(role, content):
    """将消息持久化到当前会话文件。"""
    path = st.session_state.get("active_session_path")
    if path:
        append_session_log(Path(path), role, content)


def _delete_current_session():
    """删除当前会话文件并切换到已有会话，没有则保持空状态。"""
    path = st.session_state.get("active_session_path")
    if not path or not Path(path).exists():
        st.toast("没有可删除的会话")
        return
    Path(path).unlink()
    summary_path = Path(path).with_suffix(".summary.md")
    if summary_path.exists():
        summary_path.unlink()
    # 切换到剩余的最新会话，没有则置空
    remaining = list_session_logs(SESSION_DIR)
    if remaining:
        st.session_state.active_session_path = remaining[0].path
        st.session_state.messages = read_session_messages(remaining[0].path)
    else:
        st.session_state.active_session_path = None
        st.session_state.messages = []
    st.session_state.quiz_state = QuizState()
    st.session_state.generating = False
    st.rerun()


def main():
    load_dotenv()
    st.set_page_config(page_title="编程学习教练", layout="wide")
    ensure_session_state()
    render_app_styles()

    left, center, right = st.columns([1.2, 2.4, 1.2], gap="medium")
    with left:
        render_left_sidebar()
    with center:
        if not st.session_state.app_config.api_key:
            st.warning('未检测到 API Key，请先在右侧"模型设置"中填写。')
        render_chat()
    with right:
        render_right_sidebar()


if __name__ == "__main__":
    main()
