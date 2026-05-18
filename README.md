# agent-study

一个基于 Streamlit、Deep Agents 和 OpenAI-compatible 模型接口的编程学习教练。项目当前主线是“做题练习”：用户选择学习方向、题型和难度后，由 LLM 出题、评估答案，并把错题、统计和薄弱点沉淀到本地。

## 功能概览

- 支持算法题、判断题、选择题三类练习。
- 支持推荐方向和自定义方向，例如数据结构、算法、Python 基础、计算机网络等。
- 根据近期正确率自动建议难度，也可以在界面中手动覆盖。
- 算法题由模型评估思路，并展示分析、标准代码和代码解释。
- 判断题和选择题在本地判分，答错时进入错题本。
- 保留 Markdown 会话历史，并支持上下文摘要压缩。
- 新建空会话时可作为普通聊天入口直接提问。

## 快速开始

建议使用虚拟环境安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

启动 Web 前端：

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

也可以使用命令行调试入口：

```powershell
.\.venv\Scripts\python.exe dev_cli.py
```

## 模型配置

应用会从环境变量和 `config/` 下的本地配置读取模型连接信息。常用环境变量如下：

- `OPENAI_API_KEY`：模型 API Key。
- `OPENAI_BASE_URL`：OpenAI-compatible 服务地址，可为空。
- `DEEPAGENTS_MODEL`：模型名称，默认值见 `learning_agent/config.py`。
- `MODEL_CONTEXT_TOKENS`：模型上下文长度。
- `OPENAI_TEMPERATURE`：采样温度。
- `OPENAI_TIMEOUT_SECONDS`：请求超时时间。

也可以在 Streamlit 右侧设置区填写并保存配置。保存后会写入：

- `config/auth.json`
- `config/config.toml`

这些本地配置文件已被 `.gitignore` 忽略，不应提交密钥。

## 运行时数据

运行过程中会在 `session_memory/` 下保存本地数据：

- `session-*.md`：会话日志。
- `session-*.summary.md`：上下文摘要。
- `error_notebook.json`：错题本、做题统计、薄弱点和已做题 ID。

这些文件属于本地运行状态，默认不提交。

## 开发与测试

运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

当前核心模块位于 `learning_agent/`：

- `agent.py`：构建 Deep Agent，并收集文本或 JSON 输出。
- `quiz_models.py`：题型、做题状态、错题记录等数据结构。
- `quiz_prompts.py`：生成题目和评估答案的 prompt。
- `quiz_flow.py`：出题、判分、记录和反馈格式化主流程。
- `error_notebook.py`：错题本读写与基础统计。
- `deficiency_tracker.py`：薄弱点聚合和难度建议。

更完整的代码库上下文见 `docs/project_context.md`。
