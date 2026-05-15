import unittest
import dev_cli
from tempfile import TemporaryDirectory
from pathlib import Path

from learning_agent import (
    LearnerState,
    classify_intent,
    choose_teaching_strategy,
    list_session_logs,
    load_learner_state,
    read_session_messages,
    run_learning_turn,
    save_learner_state,
    session_title_from_messages,
    trim_learner_state,
    update_learning_state,
)
from learning_agent.context import (
    build_context_messages,
    context_summary_path,
    context_usage_ratio,
    estimate_tokens,
    get_model_context_tokens,
    read_context_summary,
    read_context_summary_state,
    select_messages_to_compress,
    should_compress_context,
    write_context_summary,
)
from learning_agent.streaming import (
    compress_session_context_if_needed,
    finish_learning_turn,
    prepare_learning_turn,
    stream_learning_turn,
    summarize_session_context,
)
from learning_agent.profile_update import update_learning_state_with_llm
from learning_agent.ui import (
    apply_profile_form_data,
    format_session_summary,
    humanize_chat_error,
    label_to_level,
    level_to_label,
    profile_state_to_form_data,
    split_profile_lines,
)
from learning_agent.config import load_app_config, save_app_config, update_app_config


class LearningThinkingLogicTest(unittest.TestCase):
    def test_classify_intent_detects_study_plan_request(self):
        self.assertEqual(classify_intent("我想制定一个 Python 学习计划"), "study_plan")

    def test_choose_strategy_guides_before_answer_for_exercise(self):
        state = LearnerState()

        strategy = choose_teaching_strategy("exercise", state)

        self.assertEqual(strategy.name, "提示优先")
        self.assertIn("不要直接给最终答案", strategy.instruction)

    def test_update_learning_state_records_wrong_answer_as_weak_point(self):
        state = LearnerState(current_topic="Python 函数")

        updated = update_learning_state(
            state,
            "我还是不懂 return",
            "这里你的理解有误，需要区分 print 和 return。",
        )

        self.assertEqual(updated.current_topic, "Python 函数")
        self.assertIn("Python 函数", updated.weak_points)
        self.assertEqual(updated.last_activity, "纠错反馈")

    def test_update_learning_state_with_llm_merges_structured_patch(self):
        class FakeLLM:
            def invoke(self, payload):
                self.payload = payload
                return {
                    "content": (
                        '{'
                        '"current_topic":"Python 装饰器",'
                        '"level":"intermediate",'
                        '"learning_goals_add":["理解闭包"],'
                        '"known_points_add":["函数"],'
                        '"weak_points_add":["装饰器参数"],'
                        '"preferences_add":["喜欢先看例子"],'
                        '"last_activity":"画像已更新",'
                        '"next_step":"先做一个装饰器练习",'
                        '"profile_summary":"用户正在学习装饰器，已掌握函数，需要继续练习闭包。"'
                        '}'
                    )
                }

        state = LearnerState(
            current_topic="Python 函数",
            learning_goals=["写自动化脚本"],
        )

        updated = update_learning_state_with_llm(
            FakeLLM(),
            state,
            "我想继续学装饰器",
            "我们先看闭包。",
            intent="concept_question",
        )

        self.assertEqual(updated.current_topic, "Python 装饰器")
        self.assertEqual(updated.level, "intermediate")
        self.assertEqual(updated.learning_goals, ["写自动化脚本", "理解闭包"])
        self.assertIn("函数", updated.known_points)
        self.assertIn("装饰器参数", updated.weak_points)
        self.assertIn("喜欢先看例子", updated.preferences)
        self.assertEqual(updated.last_activity, "画像已更新")
        self.assertEqual(updated.next_step, "先做一个装饰器练习")
        self.assertIn("用户正在学习装饰器", updated.profile_summary)

    def test_update_learning_state_with_llm_falls_back_on_bad_json(self):
        class BadLLM:
            def invoke(self, payload):
                self.payload = payload
                return {"content": "不是 JSON"}

        state = LearnerState(current_topic="Python 函数")

        updated = update_learning_state_with_llm(
            BadLLM(),
            state,
            "我还是不懂 return",
            "这里需要区分 print 和 return。",
            intent="code_help",
        )

        self.assertEqual(updated.last_activity, "纠错反馈")
        self.assertIn("Python 函数", updated.weak_points)

    def test_load_learner_state_returns_default_when_profile_missing(self):
        with TemporaryDirectory() as temp_dir:
            profile_path = Path(temp_dir) / "learner_profile.json"

            state = load_learner_state(profile_path)

        self.assertEqual(state.level, "unknown")
        self.assertEqual(state.total_turns, 0)

    def test_save_and_load_learner_state_preserves_long_term_profile(self):
        state = LearnerState(
            current_topic="Python 函数",
            level="beginner",
            learning_goals=["用 Python 写自动化脚本"],
            known_points=["变量"],
            weak_points=["return"],
            preferences=["喜欢小步练习"],
            total_turns=3,
            recent_intents=["concept_question", "exercise"],
        )

        with TemporaryDirectory() as temp_dir:
            profile_path = Path(temp_dir) / "learner_profile.json"
            save_learner_state(state, profile_path)
            loaded = load_learner_state(profile_path)

        self.assertEqual(loaded.current_topic, "Python 函数")
        self.assertEqual(loaded.learning_goals, ["用 Python 写自动化脚本"])
        self.assertEqual(loaded.preferences, ["喜欢小步练习"])
        self.assertEqual(loaded.total_turns, 3)
        self.assertEqual(loaded.recent_intents, ["concept_question", "exercise"])

    def test_update_learning_state_accumulates_overall_judgment(self):
        state = LearnerState()

        updated = update_learning_state(
            state,
            "我想学 Python，目标是写自动化脚本",
            "我们可以先从 Python 基础开始。",
            intent="study_plan",
        )

        self.assertEqual(updated.total_turns, 1)
        self.assertEqual(updated.recent_intents, ["study_plan"])
        self.assertIn("写自动化脚本", updated.learning_goals)

    def test_trim_learner_state_limits_profile_size(self):
        state = LearnerState(
            learning_goals=[f"目标{i}" for i in range(12)],
            known_points=[f"已掌握{i}" for i in range(35)],
            weak_points=[f"薄弱点{i}" for i in range(35)],
            preferences=[f"偏好{i}" for i in range(12)],
            recent_intents=[f"intent{i}" for i in range(8)],
            profile_summary="学" * 900,
        )

        trimmed = trim_learner_state(state)

        self.assertEqual(trimmed.learning_goals, [f"目标{i}" for i in range(2, 12)])
        self.assertEqual(len(trimmed.known_points), 30)
        self.assertEqual(len(trimmed.weak_points), 30)
        self.assertEqual(trimmed.preferences, [f"偏好{i}" for i in range(2, 12)])
        self.assertEqual(trimmed.recent_intents, [f"intent{i}" for i in range(3, 8)])
        self.assertEqual(len(trimmed.profile_summary), 800)

    def test_save_learner_state_trims_profile_before_writing(self):
        state = LearnerState(
            weak_points=[f"薄弱点{i}" for i in range(35)],
            profile_summary="学" * 900,
        )

        with TemporaryDirectory() as temp_dir:
            profile_path = Path(temp_dir) / "learner_profile.json"
            save_learner_state(state, profile_path)
            loaded = load_learner_state(profile_path)

        self.assertEqual(len(loaded.weak_points), 30)
        self.assertEqual(len(loaded.profile_summary), 800)

    def test_list_session_logs_returns_markdown_sessions_newest_first(self):
        with TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            older = session_dir / "session-20260515-091000.md"
            newer = session_dir / "session-20260515-101000.md"
            older.write_text("# 会话记录 20260515-091000\n\n", encoding="utf-8")
            newer.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")

            sessions = list_session_logs(session_dir)

        self.assertEqual([session.path.name for session in sessions], [newer.name, older.name])
        self.assertEqual(sessions[0].title, "会话记录 20260515-101000")

    def test_read_session_messages_parses_markdown_roles(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text(
                "# 会话记录 20260515-101000\n\n"
                "## 你\n\n我想复习 Python 装饰器。\n\n"
                "## 学习助手\n\n可以，先从一个小例子开始。\n\n",
                encoding="utf-8",
            )

            messages = read_session_messages(session_path)

        self.assertEqual(
            messages,
            [
                {"role": "user", "content": "我想复习 Python 装饰器。"},
                {"role": "assistant", "content": "可以，先从一个小例子开始。"},
            ],
        )

    def test_read_session_messages_keeps_non_role_headings_inside_content(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text(
                "# 会话记录 20260515-101000\n\n"
                "## 你\n\n"
                "先给我一个总结。\n"
                "## 总结\n"
                "这只是正文里的二级标题，不应该被当成新角色。\n\n"
                "## 学习助手\n\n"
                "明白了，我会把它当作正文处理。\n\n",
                encoding="utf-8",
            )

            messages = read_session_messages(session_path)

        self.assertEqual(
            messages,
            [
                {
                    "role": "user",
                    "content": "先给我一个总结。\n## 总结\n这只是正文里的二级标题，不应该被当成新角色。",
                },
                {"role": "assistant", "content": "明白了，我会把它当作正文处理。"},
            ],
        )

    def test_session_title_from_messages_uses_first_user_message(self):
        messages = [
            {"role": "assistant", "content": "你好"},
            {"role": "user", "content": "请帮我制定 Python 学习计划，重点是项目实战。"},
        ]

        title = session_title_from_messages(messages, max_length=12)

        self.assertEqual(title, "请帮我制定 Python...")

    def test_run_learning_turn_updates_profile_and_markdown_session(self):
        class FakeAgent:
            def __init__(self):
                self.payloads = []

            def invoke(self, payload):
                self.payloads.append(payload)
                self.payload = payload
                return {"messages": [{"content": "我们先从一个最小例子开始。"}]}

        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")
            agent = FakeAgent()

            reply, updated = run_learning_turn(
                agent=agent,
                learner_state=LearnerState(),
                user_input="我想学 Python，目标是写自动化脚本",
                session_log=session_path,
            )

            written = session_path.read_text(encoding="utf-8")

        self.assertEqual(reply, "我们先从一个最小例子开始。")
        self.assertIn("## 你\n\n我想学 Python，目标是写自动化脚本", written)
        self.assertIn("## 学习助手\n\n我们先从一个最小例子开始。", written)
        self.assertIn("写自动化脚本", updated.learning_goals)
        self.assertIn("【学习状态】", agent.payloads[0]["messages"][0]["content"])
        self.assertIn("结构化 JSON", agent.payloads[1]["messages"][0]["content"])

    def test_dev_cli_entry_imports_shared_learning_turn(self):
        self.assertIs(dev_cli.run_learning_turn, run_learning_turn)

    def test_split_profile_lines_handles_commas_and_newlines(self):
        self.assertEqual(
            split_profile_lines("Python, LangChain\nAI Agent\nPython"),
            ["Python", "LangChain", "AI Agent"],
        )

    def test_profile_form_roundtrip_rebuilds_summary(self):
        state = LearnerState(
            current_topic="Python 函数",
            level="beginner",
            learning_goals=["写自动化脚本"],
            known_points=["变量"],
            weak_points=["return"],
            preferences=["喜欢小步练习"],
            profile_summary="旧摘要",
            next_step="先复习函数",
        )

        form_data = profile_state_to_form_data(state)
        form_data["learning_goals"] = "写自动化脚本\n做项目"
        form_data["weak_points"] = "return\n闭包"
        updated = apply_profile_form_data(state, form_data)

        self.assertEqual(updated.learning_goals, ["写自动化脚本", "做项目"])
        self.assertEqual(updated.weak_points, ["return", "闭包"])
        self.assertIn("做项目", updated.profile_summary)
        self.assertEqual(updated.next_step, "先复习函数")

    def test_format_session_summary_shows_title_time_and_count(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")
            summary = list_session_logs(temp_dir)[0]

        label = format_session_summary(summary)

        self.assertIn("会话记录 20260515-101000", label)
        self.assertIn("条", label)

    def test_level_labels_are_chinese_but_saved_as_backend_values(self):
        self.assertEqual(level_to_label("beginner"), "入门")
        self.assertEqual(label_to_level("进阶"), "intermediate")
        self.assertEqual(label_to_level("不存在的标签"), "unknown")

    def test_humanize_chat_error_explains_model_not_found(self):
        message = humanize_chat_error(
            Exception("model_not_found: No available channel for model gpt-5.4-mini"),
            model_name="gpt-5.4-mini",
            base_url="https://example.com/v1",
        )

        self.assertIn("当前模型不可用", message)
        self.assertIn("gpt-5.4-mini", message)

    def test_humanize_chat_error_explains_malformed_provider_response(self):
        message = humanize_chat_error(
            AttributeError("'str' object has no attribute 'model_dump'"),
            model_name="gpt-5.4-mini",
            base_url="https://example.com/v1",
        )

        self.assertIn("模型服务返回格式不兼容", message)
        self.assertIn("OPENAI_BASE_URL", message)

    def test_stream_learning_turn_uses_stream_method_when_available(self):
        class FakeAgent:
            def stream(self, payload):
                self.payload = payload
                yield {"content": "第一段"}
                yield {"content": "第二段"}

        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")
            agent = FakeAgent()

            result = stream_learning_turn(
                agent=agent,
                learner_state=LearnerState(),
                user_input="我想学 Python，目标是写自动化脚本",
                session_log=session_path,
            )

        self.assertEqual(result.reply, "第一段第二段")
        self.assertIn("messages", agent.payload)
        self.assertEqual(agent.payload["messages"][0]["role"], "user")

    def test_finish_learning_turn_returns_updated_state_not_wrapper(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            session_path.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")

            result = finish_learning_turn(
                LearnerState(),
                "我想学 Python，目标是写自动化脚本",
                "我们先从一个最小例子开始。",
                "study_plan",
                session_path,
            )

        self.assertTrue(hasattr(result, "updated_state"))
        self.assertFalse(hasattr(result.updated_state, "updated_state"))
        self.assertIn("写自动化脚本", result.updated_state.learning_goals)

    def test_prepare_learning_turn_includes_recent_session_context(self):
        recent_messages = [
            {"role": "user", "content": "我们刚刚在学闭包。"},
            {"role": "assistant", "content": "闭包会记住外层函数的变量。"},
            {"role": "user", "content": "那装饰器和它有什么关系？"},
        ]

        prepared = prepare_learning_turn(
            LearnerState(current_topic="Python 函数"),
            "继续讲刚才那个例子",
            recent_messages=recent_messages,
        )
        content = prepared.payload["messages"][0]["content"]

        self.assertIn("【最近会话上下文】", content)
        self.assertIn("用户：我们刚刚在学闭包。", content)
        self.assertIn("学习助手：闭包会记住外层函数的变量。", content)
        self.assertIn("继续讲刚才那个例子", content)

    def test_estimate_tokens_uses_conservative_character_ratio(self):
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("a" * 100), 25)

    def test_get_model_context_tokens_uses_env_fallback(self):
        self.assertEqual(get_model_context_tokens({"MODEL_CONTEXT_TOKENS": "64000"}), 64000)
        self.assertEqual(get_model_context_tokens({"MODEL_CONTEXT_TOKENS": "不是数字"}), 32000)

    def test_load_app_config_reads_shared_runtime_settings(self):
        with TemporaryDirectory() as temp_dir:
            config = load_app_config(
                {
                    "OPENAI_API_KEY": "test-key",
                    "OPENAI_BASE_URL": "https://relay.example.com/v1",
                    "DEEPAGENTS_MODEL": "gpt-test",
                    "MODEL_CONTEXT_TOKENS": "64000",
                    "OPENAI_TEMPERATURE": "0.2",
                    "OPENAI_TIMEOUT_SECONDS": "30",
                },
                config_dir=Path(temp_dir) / "missing-config",
            )

        self.assertEqual(config.api_key, "test-key")
        self.assertEqual(config.base_url, "https://relay.example.com/v1")
        self.assertEqual(config.model_name, "gpt-test")
        self.assertEqual(config.model_context_tokens, 64000)
        self.assertAlmostEqual(config.temperature, 0.2)
        self.assertEqual(config.timeout_seconds, 30)

    def test_update_app_config_overrides_frontend_editable_model_settings(self):
        with TemporaryDirectory() as temp_dir:
            config = load_app_config(
                {
                    "OPENAI_API_KEY": "old-key",
                    "OPENAI_BASE_URL": "https://old.example.com/v1",
                    "DEEPAGENTS_MODEL": "old-model",
                    "MODEL_CONTEXT_TOKENS": "64000",
                },
                config_dir=Path(temp_dir) / "missing-config",
            )

        updated = update_app_config(
            config,
            api_key="new-key",
            base_url="https://new.example.com/v1",
            model_name="new-model",
        )

        self.assertEqual(updated.api_key, "new-key")
        self.assertEqual(updated.base_url, "https://new.example.com/v1")
        self.assertEqual(updated.model_name, "new-model")
        self.assertEqual(updated.model_context_tokens, 64000)

    def test_load_app_config_prefers_auth_json_and_config_toml_over_env(self):
        with TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir) / "config"
            config_dir.mkdir()
            (config_dir / "auth.json").write_text(
                '{"api_key": "file-key"}\n',
                encoding="utf-8",
            )
            (config_dir / "config.toml").write_text(
                "[model]\n"
                'base_url = "https://file.example.com/v1"\n'
                'name = "file-model"\n'
                "context_tokens = 128000\n"
                "temperature = 0.3\n"
                "timeout_seconds = 45\n",
                encoding="utf-8",
            )

            config = load_app_config(
                {
                    "OPENAI_API_KEY": "env-key",
                    "OPENAI_BASE_URL": "https://env.example.com/v1",
                    "DEEPAGENTS_MODEL": "env-model",
                    "MODEL_CONTEXT_TOKENS": "64000",
                },
                config_dir=config_dir,
            )

        self.assertEqual(config.api_key, "file-key")
        self.assertEqual(config.base_url, "https://file.example.com/v1")
        self.assertEqual(config.model_name, "file-model")
        self.assertEqual(config.model_context_tokens, 128000)
        self.assertAlmostEqual(config.temperature, 0.3)
        self.assertEqual(config.timeout_seconds, 45)

    def test_save_app_config_writes_auth_json_and_config_toml(self):
        with TemporaryDirectory() as temp_dir:
            config_dir = Path(temp_dir) / "config"
            config = update_app_config(
                load_app_config({"OPENAI_API_KEY": "old-key"}),
                api_key="saved-key",
                base_url="https://saved.example.com/v1",
                model_name="saved-model",
            )

            save_app_config(config, config_dir=config_dir)
            loaded = load_app_config({}, config_dir=config_dir)

        self.assertEqual(loaded.api_key, "saved-key")
        self.assertEqual(loaded.base_url, "https://saved.example.com/v1")
        self.assertEqual(loaded.model_name, "saved-model")

    def test_should_compress_context_uses_threshold(self):
        self.assertFalse(should_compress_context(100, 1000, threshold=0.8))
        self.assertTrue(should_compress_context(850, 1000, threshold=0.8))

    def test_context_summary_sidecar_uses_session_name(self):
        path = context_summary_path(Path("session_memory/session-20260515-101000.md"))

        self.assertEqual(path.name, "session-20260515-101000.summary.md")

    def test_read_write_context_summary_roundtrip(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            summary_path = context_summary_path(session_path)

            write_context_summary(session_path, "这是压缩摘要。")
            loaded = read_context_summary(session_path)

        self.assertEqual(loaded, "这是压缩摘要。")
        self.assertTrue(summary_path.name.endswith(".summary.md"))

    def test_context_usage_ratio_is_computable(self):
        ratio = context_usage_ratio("a" * 1000, 2000)

        self.assertGreater(ratio, 0)
        self.assertLess(ratio, 1)

    def test_build_context_messages_uses_summary_plus_recent_messages(self):
        messages = [
            {"role": "user", "content": f"旧问题{i}"}
            for i in range(10)
        ]
        context = build_context_messages(
            messages,
            summary="旧记录摘要",
            recent_message_limit=3,
        )

        self.assertEqual(context.summary, "旧记录摘要")
        self.assertEqual([m["content"] for m in context.recent_messages], ["旧问题7", "旧问题8", "旧问题9"])

    def test_context_summary_state_tracks_compressed_message_count(self):
        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"

            write_context_summary(
                session_path,
                "这是压缩后的会话摘要。",
                compressed_message_count=6,
            )
            state = read_context_summary_state(session_path)
            loaded_summary = read_context_summary(session_path)

        self.assertEqual(state.text, "这是压缩后的会话摘要。")
        self.assertEqual(state.compressed_message_count, 6)
        self.assertEqual(loaded_summary, "这是压缩后的会话摘要。")

    def test_select_messages_to_compress_skips_already_summarized_and_recent_tail(self):
        messages = [
            {"role": "user", "content": f"消息{i}"}
            for i in range(10)
        ]

        selected = select_messages_to_compress(
            messages,
            compressed_message_count=4,
            recent_message_limit=3,
        )

        self.assertEqual([m["content"] for m in selected], ["消息4", "消息5", "消息6"])

    def test_prepare_learning_turn_includes_session_summary(self):
        prepared = prepare_learning_turn(
            LearnerState(current_topic="Python 函数"),
            "继续刚才的问题",
            session_summary="用户正在学习闭包和装饰器，已经理解外层变量会被记住。",
            recent_messages=[
                {"role": "assistant", "content": "刚才我们讲到了闭包。"},
            ],
        )
        content = prepared.payload["messages"][0]["content"]

        self.assertIn("【会话压缩摘要】", content)
        self.assertIn("用户正在学习闭包和装饰器", content)
        self.assertIn("【最近会话上下文】", content)

    def test_summarize_session_context_uses_current_model_stream(self):
        class FakeAgent:
            def stream(self, payload, stream_mode=None):
                self.payload = payload
                yield {"content": "新版摘要"}

        agent = FakeAgent()

        summary = summarize_session_context(
            agent,
            messages=[
                {"role": "user", "content": "我想学习 Python 装饰器。"},
                {"role": "assistant", "content": "先从函数作为参数讲起。"},
            ],
            existing_summary="旧摘要：用户在学闭包。",
        )

        prompt = agent.payload["messages"][0]["content"]
        self.assertEqual(summary, "新版摘要")
        self.assertIn("500-1000", prompt)
        self.assertIn("旧摘要：用户在学闭包。", prompt)
        self.assertIn("用户：我想学习 Python 装饰器。", prompt)

    def test_compress_session_context_updates_rolling_summary_when_threshold_exceeded(self):
        class FakeAgent:
            def stream(self, payload, stream_mode=None):
                self.payload = payload
                yield {"content": "更新后的滚动摘要"}

        with TemporaryDirectory() as temp_dir:
            session_path = Path(temp_dir) / "session-20260515-101000.md"
            write_context_summary(session_path, "旧摘要", compressed_message_count=2)
            messages = [
                {"role": "user" if index % 2 == 0 else "assistant", "content": f"消息{index}"}
                for index in range(8)
            ]

            state = compress_session_context_if_needed(
                agent=FakeAgent(),
                session_path=session_path,
                messages=messages,
                prompt_text="x" * 4000,
                model_context_tokens=1000,
                recent_message_limit=2,
                threshold=0.75,
            )

        self.assertEqual(state.text, "更新后的滚动摘要")
        self.assertEqual(state.compressed_message_count, 6)


if __name__ == "__main__":
    unittest.main()
