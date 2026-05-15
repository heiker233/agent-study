# Streamlit Chat UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a lightweight Streamlit chat UI for the personal AI learning assistant with Markdown session history and editable learner profile.

**Architecture:** Reuse the existing `learning_agent` package. Add Markdown session listing/parsing helpers, a reusable chat-turn service, and a Streamlit `app.py` that renders sessions, chat, and learner profile.

**Tech Stack:** Python, Streamlit, unittest, existing DeepAgents/LangChain integration.

---

### Task 1: Markdown Session Helpers

**Files:**
- Modify: `learning_agent/session.py`
- Modify: `learning_agent/__init__.py`
- Test: `test_learning_deepagent.py`

- [ ] Add tests for listing Markdown session files and parsing `## 你` / `## 学习助手` sections.
- [ ] Run `python -m unittest test_learning_deepagent.py -v` and verify the new tests fail because helpers do not exist.
- [ ] Add `SessionSummary`, `list_session_logs`, `read_session_messages`, and `session_title_from_messages`.
- [ ] Export the helpers from `learning_agent/__init__.py`.
- [ ] Run `python -m unittest test_learning_deepagent.py -v` and verify all tests pass.

### Task 2: Reusable Chat Turn Service

**Files:**
- Create: `learning_agent/chat.py`
- Modify: `learning_agent/__init__.py`
- Test: `test_learning_deepagent.py`

- [ ] Add a fake-agent test proving one user input returns a reply, updates learner state, and appends Markdown log entries.
- [ ] Run `python -m unittest test_learning_deepagent.py -v` and verify the test fails because `run_learning_turn` does not exist.
- [ ] Implement `run_learning_turn(agent, learner_state, user_input, session_log)`.
- [ ] Export `run_learning_turn` from `learning_agent/__init__.py`.
- [ ] Run `python -m unittest test_learning_deepagent.py -v` and verify all tests pass.

### Task 3: Streamlit App

**Files:**
- Create: `app.py`
- Modify: `requirements.txt`

- [ ] Add `streamlit` to `requirements.txt`.
- [ ] Build `app.py` with three areas: sidebar session list, main chat, right profile panel.
- [ ] Use existing Markdown logs in `session_memory/*.md`; do not create JSON session files.
- [ ] Use `session_memory/learner_profile.json` for the structured learner profile.
- [ ] Show a clear Chinese warning if `OPENAI_API_KEY` is missing.
- [ ] Run import/syntax checks with `python -m py_compile app.py learning_agent/*.py`.

### Task 4: Verification

**Files:**
- Verify current codebase only.

- [ ] Run `python -m unittest test_learning_deepagent.py -v`.
- [ ] Run `python -m py_compile app.py learning_agent/*.py`.
- [ ] If Streamlit is installed, run `streamlit run app.py`; otherwise report that dependency installation is needed.
