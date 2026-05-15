# Context Compression Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add per-session context compression with model-generated summaries and a context-window indicator.

**Architecture:** Keep Markdown session history as source of truth. Store one sidecar summary file per session, include only the summary plus recent messages in prompts, and trigger summarization when estimated context usage exceeds a configurable threshold.

**Tech Stack:** Python, Streamlit, unittest, current DeepAgents/LangGraph streaming path.

---

### Task 1: Context Budget Helpers

**Files:**
- Create: `learning_agent/context.py`
- Test: `test_learning_deepagent.py`

- [ ] Add tests for token estimation, model context fallback, and compression threshold.
- [ ] Implement `estimate_tokens`, `get_model_context_tokens`, `context_usage_ratio`, and `should_compress_context`.
- [ ] Run `python -m unittest test_learning_deepagent.py -v`.

### Task 2: Session Summary Store

**Files:**
- Modify: `learning_agent/context.py`
- Test: `test_learning_deepagent.py`

- [ ] Add tests for sidecar summary path, read/write summary, and building prompt context from summary plus recent messages.
- [ ] Implement sidecar files as `session_memory/<session-name>.summary.md`.
- [ ] Ensure old compressed records remain in the Markdown log but are no longer sent to the model.
- [ ] Run `python -m unittest test_learning_deepagent.py -v`.

### Task 3: Model Summary Generation

**Files:**
- Modify: `learning_agent/context.py`
- Modify: `learning_agent/streaming.py`
- Test: `test_learning_deepagent.py`

- [ ] Add tests with a fake streaming agent that generates a summary.
- [ ] Add `summarize_session_context(agent, messages, existing_summary)`.
- [ ] Trigger compression before normal response when threshold is exceeded.
- [ ] Keep summary target around 500-1000 Chinese characters via prompt instruction.
- [ ] Run `python -m unittest test_learning_deepagent.py -v`.

### Task 4: UI Context Indicator

**Files:**
- Modify: `app.py`
- Modify: `learning_agent/ui.py`

- [ ] Show context usage percentage and status text in the right panel.
- [ ] Display current summary preview for the active session.
- [ ] Run `python -m py_compile app.py dev_cli.py learning_agent/*.py`.
