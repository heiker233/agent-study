import unittest
import dev_cli
from tempfile import TemporaryDirectory
from pathlib import Path

from learning_agent import (
    list_session_logs,
    read_session_messages,
    session_title_from_messages,
)
from learning_agent.config import load_app_config, save_app_config, update_app_config
from learning_agent.error_notebook import (
    add_attempt,
    get_done_ids,
    get_incorrect_attempts,
    load_notebook,
    save_notebook,
)
from learning_agent.deficiency_tracker import (
    compute_deficiencies,
    suggest_difficulty,
    update_notebook_deficiencies,
)
from learning_agent.quiz_flow import (
    evaluate_multiple_choice_answer,
    evaluate_true_false_answer,
    format_feedback,
    format_question_display,
)
from learning_agent.quiz_models import AttemptRecord, QuizState


class SessionTest(unittest.TestCase):
    def test_list_session_logs_returns_markdown_sessions_newest_first(self):
        with TemporaryDirectory() as temp_dir:
            session_dir = Path(temp_dir)
            older = session_dir / "session-20260515-091000.md"
            newer = session_dir / "session-20260515-101000.md"
            older.write_text("# 会话记录 20260515-091000\n\n", encoding="utf-8")
            newer.write_text("# 会话记录 20260515-101000\n\n", encoding="utf-8")

            sessions = list_session_logs(session_dir)

        self.assertEqual([s.path.name for s in sessions], [newer.name, older.name])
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

        self.assertEqual(messages, [
            {"role": "user", "content": "我想复习 Python 装饰器。"},
            {"role": "assistant", "content": "可以，先从一个小例子开始。"},
        ])

    def test_session_title_from_messages_uses_first_user_message(self):
        messages = [
            {"role": "assistant", "content": "你好"},
            {"role": "user", "content": "请帮我制定 Python 学习计划，重点是项目实战。"},
        ]
        title = session_title_from_messages(messages, max_length=12)
        self.assertEqual(title, "请帮我制定 Python...")

    def test_start_practice_message_can_be_used_as_session_title(self):
        from app import build_start_practice_message

        message = build_start_practice_message("数据结构", "算法题")
        messages = [
            {"role": "user", "content": message},
            {"role": "assistant", "content": "正在为你出题..."},
        ]

        self.assertEqual(message, "数据结构 - 算法题")
        self.assertEqual(session_title_from_messages(messages), "数据结构 - 算法题")

    def test_empty_created_session_can_show_chat_input(self):
        from app import should_show_chat_input

        quiz_state = QuizState()

        self.assertTrue(
            should_show_chat_input(
                quiz_state=quiz_state,
                messages=[],
                active_session_path=Path("session_memory/session-20260516-100000.md"),
            )
        )
        self.assertFalse(
            should_show_chat_input(
                quiz_state=quiz_state,
                messages=[],
                active_session_path=None,
            )
        )

    def test_sidebar_actions_do_not_include_reset_practice(self):
        from app import sidebar_action_labels

        self.assertNotIn("重置练习", sidebar_action_labels())


class ConfigTest(unittest.TestCase):
    def test_load_app_config_reads_env(self):
        with TemporaryDirectory() as temp_dir:
            config = load_app_config(
                {
                    "OPENAI_API_KEY": "test-key",
                    "OPENAI_BASE_URL": "https://relay.example.com/v1",
                    "DEEPAGENTS_MODEL": "gpt-test",
                    "MODEL_CONTEXT_TOKENS": "64000",
                },
                config_dir=Path(temp_dir) / "missing-config",
            )
        self.assertEqual(config.api_key, "test-key")
        self.assertEqual(config.base_url, "https://relay.example.com/v1")
        self.assertEqual(config.model_name, "gpt-test")
        self.assertEqual(config.model_context_tokens, 64000)

    def test_save_and_load_config_roundtrip(self):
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


class ErrorNotebookTest(unittest.TestCase):
    def test_load_empty_notebook(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "notebook.json"
            notebook = load_notebook(path)
        self.assertEqual(notebook["attempts"], [])
        self.assertEqual(notebook["stats"]["total_attempts"], 0)

    def test_add_algorithm_attempt_always_records(self):
        notebook = load_notebook(Path("/nonexistent"))
        record = AttemptRecord(
            id="algo_001", type="algorithm", topic="数据结构",
            subtopic="链表", tags=[], difficulty="medium",
            timestamp="2026-05-16T10:00:00", question_text="判断链表有环",
            user_answer="快慢指针", is_correct=True,
            standard_code="def f(): pass", code_explanation="解释",
        )
        add_attempt(notebook, record)
        self.assertEqual(len(notebook["attempts"]), 1)
        self.assertEqual(notebook["stats"]["total_attempts"], 1)
        self.assertEqual(notebook["stats"]["correct_count"], 1)

    def test_add_true_false_correct_does_not_record_attempt(self):
        notebook = load_notebook(Path("/nonexistent"))
        record = AttemptRecord(
            id="tf_001", type="true_false", topic="Python",
            subtopic="类型", tags=[], difficulty="easy",
            timestamp="2026-05-16T10:00:00", question_text="列表可变",
            user_answer="对", is_correct=True,
        )
        add_attempt(notebook, record)
        self.assertEqual(len(notebook["attempts"]), 0)
        self.assertEqual(notebook["stats"]["total_attempts"], 1)

    def test_add_true_false_incorrect_records_attempt(self):
        notebook = load_notebook(Path("/nonexistent"))
        record = AttemptRecord(
            id="tf_002", type="true_false", topic="Python",
            subtopic="类型", tags=[], difficulty="easy",
            timestamp="2026-05-16T10:00:00", question_text="列表不可变",
            user_answer="对", is_correct=False, correct_answer="错",
        )
        add_attempt(notebook, record)
        self.assertEqual(len(notebook["attempts"]), 1)

    def test_save_and_load_roundtrip(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "notebook.json"
            notebook = load_notebook(path)
            record = AttemptRecord(
                id="mc_001", type="multiple_choice", topic="网络",
                subtopic="TCP", tags=[], difficulty="medium",
                timestamp="2026-05-16T10:00:00", question_text="TCP特点",
                user_answer="A", is_correct=False, correct_answer="B",
            )
            add_attempt(notebook, record)
            save_notebook(notebook, path)
            loaded = load_notebook(path)
        self.assertEqual(len(loaded["attempts"]), 1)
        self.assertEqual(loaded["stats"]["total_attempts"], 1)


class DeficiencyTrackerTest(unittest.TestCase):
    def test_compute_deficiencies_groups_by_topic_subtopic(self):
        attempts = [
            {"topic": "数据结构", "subtopic": "链表", "is_correct": False, "timestamp": "2026-05-16"},
            {"topic": "数据结构", "subtopic": "链表", "is_correct": True, "timestamp": "2026-05-16"},
            {"topic": "数据结构", "subtopic": "栈", "is_correct": False, "timestamp": "2026-05-16"},
        ]
        deficiencies = compute_deficiencies(attempts)
        tags = [d["tag"] for d in deficiencies]
        self.assertIn("数据结构 - 链表", tags)
        self.assertIn("数据结构 - 栈", tags)

    def test_suggest_difficulty_stays_medium_with_few_attempts(self):
        notebook = {"attempts": [], "stats": {"total_attempts": 2, "correct_count": 2}, "current_difficulty": "medium"}
        self.assertEqual(suggest_difficulty(notebook), "medium")

    def test_suggest_difficulty_upgrades_on_high_accuracy(self):
        attempts = [{"is_correct": True, "timestamp": "t"} for _ in range(5)]
        notebook = {"attempts": attempts, "stats": {"total_attempts": 5, "correct_count": 5}, "current_difficulty": "easy"}
        self.assertEqual(suggest_difficulty(notebook), "medium")


class QuizFlowTest(unittest.TestCase):
    def test_evaluate_true_false_correct(self):
        q = {"correct_answer": True, "explanation": "因为..."}
        result = evaluate_true_false_answer(q, "对")
        self.assertTrue(result["is_correct"])

    def test_evaluate_true_false_incorrect(self):
        q = {"correct_answer": False, "explanation": "因为..."}
        result = evaluate_true_false_answer(q, "对")
        self.assertFalse(result["is_correct"])

    def test_evaluate_true_false_invalid_returns_none(self):
        q = {"correct_answer": True}
        self.assertIsNone(evaluate_true_false_answer(q, "不知道"))

    def test_evaluate_multiple_choice_correct(self):
        q = {"correct_option": "B", "explanation": "因为..."}
        result = evaluate_multiple_choice_answer(q, "b")
        self.assertTrue(result["is_correct"])

    def test_evaluate_multiple_choice_incorrect(self):
        q = {"correct_option": "A", "explanation": "因为..."}
        result = evaluate_multiple_choice_answer(q, "C")
        self.assertFalse(result["is_correct"])

    def test_format_question_display_algorithm(self):
        q = {"question_text": "判断链表有环", "subtopic": "链表", "difficulty": "medium"}
        display = format_question_display(q, "algorithm")
        self.assertIn("判断链表有环", display)
        self.assertIn("算法题", display)

    def test_format_question_display_multiple_choice(self):
        q = {"question_text": "哪个是关键字", "subtopic": "语法",
             "options": {"A": "class", "B": "clazz"}, "difficulty": "easy"}
        display = format_question_display(q, "multiple_choice")
        self.assertIn("A.", display)
        self.assertIn("class", display)

    def test_format_feedback_correct(self):
        q = {"standard_code": "pass", "code_explanation": "解释"}
        evaluation = {"is_correct": True, "analysis": "正确"}
        feedback = format_feedback(q, evaluation, "algorithm")
        self.assertIn("正确", feedback)

    def test_format_feedback_incorrect_shows_answer(self):
        q = {}
        evaluation = {"is_correct": False, "correct_answer": "B", "explanation": "因为B对"}
        feedback = format_feedback(q, evaluation, "multiple_choice")
        self.assertIn("B", feedback)


class DevCliTest(unittest.TestCase):
    def test_dev_cli_imports_quiz_modules(self):
        self.assertTrue(hasattr(dev_cli, 'generate_question'))
        self.assertTrue(hasattr(dev_cli, 'build_quiz_agent'))


if __name__ == "__main__":
    unittest.main()
