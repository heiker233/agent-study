from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from learning_agent import (
    append_session_log,
    build_agent,
    build_context_messages,
    create_session_log,
    format_session_summary,
    load_app_config,
    load_learner_state,
    list_session_logs,
    read_context_summary_state,
    read_session_messages,
    save_app_config,
    save_learner_state,
    update_app_config,
)
from learning_agent.context import context_usage_ratio, estimate_tokens, should_compress_context
from learning_agent.ui import (
    apply_profile_form_data,
    humanize_chat_error,
    label_to_level,
    level_to_label,
    profile_state_to_form_data,
)
from learning_agent.streaming import (
    compress_session_context_if_needed,
    finish_learning_turn,
    prepare_learning_turn,
    stream_learning_reply,
)


SESSION_DIR = Path("session_memory")
PROFILE_PATH = SESSION_DIR / "learner_profile.json"
RECENT_MESSAGE_LIMIT = 12
CONTEXT_COMPRESSION_THRESHOLD = 0.75


def ensure_session_state():
    if "active_session_path" not in st.session_state:
        sessions = list_session_logs(SESSION_DIR)
        if sessions:
            st.session_state.active_session_path = sessions[0].path
        else:
            st.session_state.active_session_path = create_session_log()
    if "learner_state" not in st.session_state:
        st.session_state.learner_state = load_learner_state(PROFILE_PATH)
    if "app_config" not in st.session_state:
        st.session_state.app_config = load_app_config()
    if "agent" not in st.session_state:
        st.session_state.agent = (
            build_agent(st.session_state.app_config)
            if st.session_state.app_config.api_key
            else None
        )


def get_active_session_path():
    path = Path(st.session_state.active_session_path)
    if not path.exists():
        path = create_session_log()
        st.session_state.active_session_path = path
    return path


def render_sidebar():
    st.subheader("会话记录")
    if st.button("新建会话", use_container_width=True):
        st.session_state.active_session_path = create_session_log()
        st.rerun()

    sessions = list_session_logs(SESSION_DIR)
    if sessions:
        selected = st.radio(
            "历史会话",
            sessions,
            format_func=format_session_summary,
            index=0 if Path(st.session_state.active_session_path) == sessions[0].path else next(
                (i for i, session in enumerate(sessions) if session.path == Path(st.session_state.active_session_path)),
                0,
            ),
        )
        if selected.path != Path(st.session_state.active_session_path):
            st.session_state.active_session_path = selected.path
            st.rerun()
    else:
        st.info("还没有会话，先发一条消息吧。")


def render_chat():
    session_path = get_active_session_path()
    messages = read_session_messages(session_path)

    st.title("AI 学习助手")
    st.caption(f"当前会话：{session_path.name}")

    for message in messages:
        role = "user" if message["role"] == "user" else "assistant"
        with st.chat_message(role):
            st.markdown(message["content"])

    user_input = st.chat_input("输入你的问题")
    if user_input:
        if st.session_state.agent is None:
            st.error("请先在右侧“模型设置”中填写 API Key 并应用设置。")
            return
        try:
            append_session_log(session_path, "你", user_input)
            with st.chat_message("user"):
                st.markdown(user_input)
            all_messages = read_session_messages(session_path)
            summary_state = read_context_summary_state(session_path)
            context = build_context_messages(
                all_messages[:-1],
                summary=summary_state.text,
                recent_message_limit=RECENT_MESSAGE_LIMIT,
                compressed_message_count=summary_state.compressed_message_count,
            )
            prepared_turn = prepare_learning_turn(
                st.session_state.learner_state,
                user_input,
                recent_messages=context.recent_messages,
                session_summary=context.summary,
            )
            model_context_tokens = st.session_state.app_config.model_context_tokens
            summary_state = compress_session_context_if_needed(
                agent=st.session_state.agent,
                session_path=session_path,
                messages=all_messages,
                prompt_text=prepared_turn.payload["messages"][0]["content"],
                model_context_tokens=model_context_tokens,
                recent_message_limit=RECENT_MESSAGE_LIMIT,
                threshold=CONTEXT_COMPRESSION_THRESHOLD,
            )
            context = build_context_messages(
                all_messages[:-1],
                summary=summary_state.text,
                recent_message_limit=RECENT_MESSAGE_LIMIT,
                compressed_message_count=summary_state.compressed_message_count,
            )
            prepared_turn = prepare_learning_turn(
                st.session_state.learner_state,
                user_input,
                recent_messages=context.recent_messages,
                session_summary=context.summary,
            )
            with st.chat_message("assistant"):
                reply = st.write_stream(
                    stream_learning_reply(st.session_state.agent, prepared_turn)
                )
            turn_result = finish_learning_turn(
                st.session_state.learner_state,
                user_input,
                reply,
                prepared_turn.intent,
                session_path,
                profile_agent=st.session_state.agent,
            )
        except Exception as error:
            st.error(
                humanize_chat_error(
                    error,
                    model_name=st.session_state.app_config.model_name,
                    base_url=st.session_state.app_config.base_url,
                )
            )
            return
        updated_state = turn_result.updated_state
        st.session_state.learner_state = updated_state
        save_learner_state(updated_state, PROFILE_PATH)
        st.rerun()


def render_profile_panel():
    st.subheader("用户画像")
    current_state = st.session_state.learner_state
    with st.form("learner_profile_form"):
        form_data = profile_state_to_form_data(current_state)
        current_topic = st.text_input("当前主题", value=form_data["current_topic"])
        level_labels = ["待判断", "入门", "进阶", "熟练"]
        current_level_label = level_to_label(form_data["level"])
        level_label = st.selectbox(
            "当前水平",
            level_labels,
            index=level_labels.index(current_level_label)
            if current_level_label in level_labels
            else 0,
        )
        learning_goals = st.text_area("学习目标", value=form_data["learning_goals"], height=100)
        known_points = st.text_area("已掌握", value=form_data["known_points"], height=100)
        weak_points = st.text_area("薄弱点", value=form_data["weak_points"], height=100)
        preferences = st.text_area("学习偏好", value=form_data["preferences"], height=100)
        next_step = st.text_area("下一步", value=form_data["next_step"], height=80)
        submitted = st.form_submit_button("保存画像")

    if submitted:
        updated_state = apply_profile_form_data(
            current_state,
            {
                "current_topic": current_topic,
                "level": label_to_level(level_label),
                "learning_goals": learning_goals,
                "known_points": known_points,
                "weak_points": weak_points,
                "preferences": preferences,
                "next_step": next_step,
            },
        )
        st.session_state.learner_state = updated_state
        save_learner_state(updated_state, PROFILE_PATH)
        st.success("画像已保存")
        st.rerun()


def render_context_panel():
    session_path = get_active_session_path()
    messages = read_session_messages(session_path)
    summary_state = read_context_summary_state(session_path)
    context = build_context_messages(
        messages,
        summary=summary_state.text,
        recent_message_limit=RECENT_MESSAGE_LIMIT,
        compressed_message_count=summary_state.compressed_message_count,
    )
    preview_turn = prepare_learning_turn(
        st.session_state.learner_state,
        "上下文窗口预估",
        recent_messages=context.recent_messages,
        session_summary=context.summary,
    )
    prompt_text = preview_turn.payload["messages"][0]["content"]
    model_context_tokens = st.session_state.app_config.model_context_tokens
    prompt_tokens = estimate_tokens(prompt_text)
    usage = context_usage_ratio(prompt_text, model_context_tokens)
    will_compress = should_compress_context(
        prompt_tokens,
        model_context_tokens,
        threshold=CONTEXT_COMPRESSION_THRESHOLD,
    )

    st.subheader("上下文窗口")
    st.progress(min(1.0, usage), text=f"约 {usage:.0%}")
    st.caption(f"粗略估算 token：{prompt_tokens} / {model_context_tokens}")
    st.caption(
        "下次提问可能先压缩上下文"
        if will_compress
        else "当前会话上下文仍在安全范围内"
    )
    st.caption(f"已压缩消息数：{summary_state.compressed_message_count}")
    if summary_state.text:
        with st.expander("当前会话摘要", expanded=False):
            st.markdown(summary_state.text)
    else:
        st.info("当前会话还没有触发压缩摘要。")


def render_model_settings_panel():
    st.subheader("模型设置")
    config = st.session_state.app_config
    with st.form("model_settings_form"):
        base_url = st.text_input("基础 URL", value=config.base_url)
        api_key = st.text_input("API Key", value=config.api_key, type="password")
        model_name = st.text_input("模型名称", value=config.model_name)
        submitted = st.form_submit_button("应用设置", use_container_width=True)

    if submitted:
        updated_config = update_app_config(
            config,
            api_key=api_key,
            base_url=base_url,
            model_name=model_name,
        )
        save_app_config(updated_config)
        st.session_state.app_config = updated_config
        st.session_state.agent = build_agent(updated_config) if updated_config.api_key else None
        st.success("模型设置已应用")
        st.rerun()

    st.caption(f"当前模型：{config.model_name}")
    st.caption(f"当前基础 URL：{config.base_url or '未设置'}")


def main():
    load_dotenv()
    st.set_page_config(page_title="AI 学习助手", layout="wide")

    ensure_session_state()

    left, center, right = st.columns([1.1, 2.2, 1.1], gap="medium")
    with left:
        render_sidebar()
    with center:
        if not st.session_state.app_config.api_key:
            st.warning("未检测到 API Key，请先在右侧“模型设置”中填写。")
        render_chat()
    with right:
        render_model_settings_panel()
        st.divider()
        render_context_panel()
        st.divider()
        render_profile_panel()


if __name__ == "__main__":
    main()
