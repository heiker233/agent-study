# 项目框架说明

> 这份文档是给后续 AI 使用的项目说明，目标是减少“想当然”。  
> 下面内容只描述当前代码库里**已经存在**的结构、入口、数据流和约束，不替代代码本身。

## 1. 项目定位

这是一个基于 Streamlit、Deep Agents 和 OpenAI-compatible 模型接口的“编程学习教练”项目。

当前产品主线已经从通用学习聊天，调整为以做题为核心的练习系统：

- 选择学习方向和题型
- 由 LLM 生成题目
- 用户作答或中途提问
- 系统评估答案并给出解析
- 记录错题、做题统计和薄弱点
- 根据近期正确率自动建议难度
- 保留 Markdown 会话历史，并可手动压缩上下文摘要
- 新建空会话可作为普通聊天会话直接提问

项目不再维护旧版的长期 `LearnerState` 学习画像，也不再使用旧版 `intent/strategy/memory/profile_update/ui/chat/prompts/models` 那套模块。

## 2. 启动入口

### Web 前端

- `app.py`

这是正式入口。使用 Streamlit 渲染三栏界面：

- 左侧：练习设置、题型选择、难度覆盖、历史会话（包含新建会话和删除当前，不再提供单独的“重置练习”按钮）
- 中间：聊天区；做题时显示题目、回答和反馈，普通新建会话时显示输入框用于直接提问
- 右侧：做题统计、薄弱点分析、错题本、模型设置、上下文状态

推荐启动方式：

```powershell
python -m streamlit run app.py
```

如果本地依赖装在 `.venv` 中，应使用对应虚拟环境的 Python 或先激活虚拟环境。

### 命令行调试入口

- `dev_cli.py`

这是给开发调试用的 CLI 循环，不是正式前端。它会让用户选择方向和题型，然后循环出题、评估、记录错题。

## 3. 依赖概况

`requirements.txt` 当前依赖：

- `deepagents`
- `langchain-openai`
- `python-dotenv`
- `streamlit`

说明：

- 模型调用通过 `langchain_openai.ChatOpenAI` 完成
- Agent 通过 `deepagents.create_deep_agent` 创建
- `.env`、环境变量和 `config/` 下的本地配置共同提供模型连接参数
- 当前 agent 没有绑定外部工具，`tools=[]`

## 4. 目录结构

### `learning_agent/`

核心业务包，包含 agent 构建、配置、会话日志、上下文工具、出题评估、错题本和薄弱点统计。

### `session_memory/`

运行时数据目录，主要保存：

- Markdown 会话日志：`session-*.md`
- 会话摘要侧车文件：`session-*.summary.md`
- 错题本 JSON：`error_notebook.json`

### `config/`

本地模型配置目录。当前代码会读写：

- `config/auth.json`：保存 API Key
- `config/config.toml`：保存 base URL、模型名、上下文长度、温度、超时

### `docs/`

项目文档目录，包含当前上下文文档和 superpowers 产出的 spec/plan 文件。

## 5. 核心模块职责

### `learning_agent/quiz_models.py`

定义做题系统的数据模型和常量：

- `QuestionType`：`algorithm`、`true_false`、`multiple_choice`
- `QUESTION_TYPE_LABELS`：题型中文标签
- `DIFFICULTY_LEVELS`：`easy`、`medium`、`hard`
- `RECOMMENDED_TOPICS`：推荐学习方向
- `AttemptRecord`：单次做题记录
- `DeficiencyRecord`：薄弱点统计记录
- `QuizStats`：做题统计
- `QuizState`：当前 Streamlit 会话中的做题状态，不持久化

`QuizState` 里的关键字段：

- `topic`
- `subtopic`
- `question_type`
- `current_question`
- `difficulty`
- `difficulty_override`
- `questions_this_session`
- `awaiting_answer`

### `learning_agent/quiz_prompts.py`

负责构建做题相关 prompt：

- `build_quiz_system_prompt(...)`
- `build_generate_prompt(...)`
- `build_evaluate_prompt(...)`

当前支持三类出题 prompt：

- 算法题：要求用户描述思路，不要求写完整代码
- 判断题：要求模型返回 `correct_answer: true/false`
- 选择题：要求模型返回 A/B/C/D 四个选项和唯一正确项

生成题目和算法题评估都要求模型严格输出 JSON。

### `learning_agent/agent.py`

负责构建底层 agent 和收集模型输出：

- `build_quiz_agent(config=None, system_prompt="")`
- `invoke_for_json(agent, prompt, max_retries=2)`
- `invoke_for_text(agent, prompt)`
- `stream_agent_reply(agent, prompt)`

重要点：

- 使用 `ChatOpenAI` 包装模型
- 使用 `create_deep_agent(..., tools=[], ...)`
- `invoke_for_json` 会尝试从纯文本或 Markdown 代码块中提取 JSON
- JSON 解析失败时会重试，最终仍失败则返回 `None`

### `learning_agent/quiz_flow.py`

负责做题主流程中的业务动作：

- `generate_question(...)`：调用 LLM 生成一道新题
- `evaluate_algorithm_answer(...)`：调用 LLM 评估算法题思路
- `evaluate_true_false_answer(...)`：本地评估判断题
- `evaluate_multiple_choice_answer(...)`：本地评估选择题
- `record_attempt(...)`：把本次作答写入错题本结构
- `format_question_display(...)`：格式化题目展示文案
- `format_feedback(...)`：格式化答题反馈
- `build_chat_prompt(...)`：用户中途提问时构造教练回复 prompt

算法题无论对错都会记录，因为用户需要保留标准代码和代码解释作为复盘材料。判断题和选择题答对时只更新统计，不写入 `attempts` 错题列表。

### `learning_agent/error_notebook.py`

负责错题本 JSON 的读写和基础统计：

- `load_notebook(...)`
- `save_notebook(...)`
- `add_attempt(...)`
- `get_done_ids(...)`
- `mark_question_done(...)`
- `get_attempts_by_topic(...)`
- `get_incorrect_attempts(...)`
- `get_current_difficulty(...)`
- `set_current_difficulty(...)`

错题本默认路径：

- `session_memory/error_notebook.json`

空错题本结构包含：

- `attempts`
- `deficiencies`
- `done_question_ids`
- `current_difficulty`
- `stats`

### `learning_agent/deficiency_tracker.py`

负责薄弱点和难度建议：

- `compute_deficiencies(attempts)`
- `get_weak_tags(deficiencies, top_n=5)`
- `suggest_difficulty(notebook)`
- `update_notebook_deficiencies(notebook)`

当前薄弱点按 `topic + subtopic` 聚合，不按更细的 tags 拆分。难度规则：

- 至少 5 次作答后才调整
- 最近正确率 `>= 70%` 时尝试升一级
- 最近正确率 `<= 40%` 时尝试降一级
- 其他情况保持当前难度

### `learning_agent/config.py`

集中读取和保存运行配置：

- `load_app_config(...)`
- `save_app_config(...)`
- `update_app_config(...)`
- `AppConfig`

配置来源优先级大致是：

- `config/auth.json` / `config/config.toml`
- 环境变量
- 默认值

相关环境变量包括：

- `OPENAI_API_KEY`
- `OPENAI_BASE_URL`
- `DEEPAGENTS_MODEL`
- `MODEL_CONTEXT_TOKENS`
- `OPENAI_TEMPERATURE`
- `OPENAI_TIMEOUT_SECONDS`

默认模型名当前是 `gpt-5.4-mini`。

### `learning_agent/session.py`

负责 Markdown 会话文件：

- `create_session_log()`
- `append_session_log(...)`
- `list_session_logs(...)`
- `read_session_messages(...)`
- `session_title_from_messages(...)`
- `message_to_text(...)`

会话文件命名形如：

- `session-YYYYMMDD-HHMMSS.md`

会话文件里用二级标题区分角色：

- `## 你`
- `## 学习助手`

读取时也兼容 `用户/user/助手/assistant` 等角色标题。

### `learning_agent/context.py`

提供上下文估算和摘要侧车文件工具：

- `estimate_tokens(...)`
- `context_usage_ratio(...)`
- `should_compress_context(...)`
- `context_summary_path(...)`
- `write_context_summary(...)`
- `read_context_summary_state(...)`
- `build_context_messages(...)`
- `select_messages_to_compress(...)`

当前 `app.py` 里有右侧“上下文状态”面板和手动“压缩上下文”按钮。压缩不是删除原会话，而是把一部分旧消息总结到 `.summary.md` 侧车文件中。

### `learning_agent/streaming.py`

现在只保留一个通用流式 chunk 文本提取函数：

- `extract_stream_chunk_text(chunk)`

旧版完整流式学习回合流程已经删除，不要再假设这里负责 `prepare/finish` 之类的对话生命周期。

### `learning_agent/__init__.py`

汇总导出公共接口。后续代码如果要调用这个包，优先从这里确认可用函数。

## 6. Web 端运行数据流

### 开始一轮练习

1. 用户在左侧选择学习方向、题型和难度策略
2. `app.py` 创建新的 Markdown 会话文件
3. 初始化 `QuizState`
4. 把“学习方向 - 题型”作为用户的第一条消息写入会话，例如 `数据结构 - 算法题`
5. 设置 `st.session_state.generating = True`
6. 中间聊天区进入出题流程

### 生成题目

1. `generate_question(...)` 读取已做题 ID 和薄弱点
2. 根据题型调用 `build_generate_prompt(...)`
3. `invoke_for_json(...)` 调用 agent 并解析 JSON
4. 题目写入 `QuizState.current_question`
5. 格式化后的题目写入聊天消息和 Markdown 会话日志

### 用户输入

1. 用户通过 `st.chat_input` 输入内容
2. 做题状态下，如果命中“继续/下一题”等命令，则进入下一题
3. 做题状态下，如果命中“换方向/换题型/重新开始/reset”等命令，则重置当前练习状态
4. 做题状态下，如果命中“跳过/不会/看答案”等命令，则按错误记录并展示解析
5. 做题状态下，其他输入默认尝试按当前题型评估
6. 非做题状态下，新建空会话也会显示输入框，输入内容按普通聊天/提问处理

### 普通聊天会话

点击“新建会话”会创建空 Markdown 会话并重置 `QuizState`。即使没有选择学习方向和题型，只要存在当前会话，聊天区也会显示输入框。用户第一句话会写入会话日志，并可作为历史会话标题来源。

### 评估和记录

1. 算法题调用 LLM 评估思路
2. 判断题和选择题优先本地判分
3. 无法解析为判断题/选择题答案时，会当作中途提问，调用 `build_chat_prompt(...)` 让教练回复
4. `record_attempt(...)` 记录作答
5. `save_notebook(...)` 保存 `error_notebook.json`
6. `format_feedback(...)` 生成反馈并写入聊天区和会话日志
7. `suggest_difficulty(...)` 在未手动覆盖难度时更新推荐难度

## 7. CLI 端运行数据流

`dev_cli.py` 与 Web 端共用核心模块，但交互更线性：

1. 读取 `.env`
2. 检查 `OPENAI_API_KEY`
3. 构建 agent
4. 加载错题本
5. 选择方向和题型
6. 循环生成题目、等待输入、评估、保存错题本

CLI 适合快速验证后端逻辑，不承担完整 UI、历史会话切换和上下文面板职责。

## 8. 持久化文件约定

### 错题本

- `session_memory/error_notebook.json`

包含做题记录、薄弱点、已做题 ID、当前难度和统计数据。

### 会话日志

- `session_memory/session-*.md`

保存聊天区中的用户输入、题目、反馈和教练回复。开始做题时，首条记录是用户消息，内容为“学习方向 - 题型”，用于让历史会话名称更明确。

### 会话摘要侧车

- `session_memory/session-*.summary.md`

保存手动压缩后的上下文摘要，并在 front matter 中记录 `compressed_message_count`。

### 模型配置

- `config/auth.json`
- `config/config.toml`

由右侧“模型设置”面板写入。注意 API Key 会保存在本地文件中。

## 9. 重要约束

### 语言

项目文案、注释、错误提示和面向用户的交互默认使用简体中文。代码标识符仍优先使用英文。

### API Key 与环境

`app.py` 可以在右侧模型设置里填写 API Key；`dev_cli.py` 启动时会检查 `OPENAI_API_KEY` 环境变量。

如果出现 `ModuleNotFoundError: No module named 'dotenv'`，优先确认当前运行的是项目虚拟环境，而不是系统 Python。`requirements.txt` 已包含 `python-dotenv`。

### Agent 工具

当前 agent 的 `tools=[]` 是现状。不要默认它能联网、查库、运行代码或调用外部 API。

### LLM JSON 输出

出题和算法题评估依赖模型返回可解析 JSON。`invoke_for_json` 有提取和重试，但前端仍需要处理 `None`，当前代码会显示“出题失败”或“评估失败”。

### 错题记录策略

算法题无论对错都记录；判断题和选择题答对时只更新统计，不写入 `attempts`。后续改动不要把 `attempts` 简单理解成所有作答历史。

### 已做题去重

`done_question_ids` 会传给出题 prompt，要求模型不要重复。这个机制依赖模型遵守 prompt，不是数据库级强约束。

### 难度调整

自动难度基于最近 5 次记录的正确率。用户在 UI 中手动覆盖难度时，不应被自动建议覆盖。

### 上下文压缩

当前压缩是手动入口，不是每轮对话自动压缩。摘要侧车文件不替代原始 Markdown 会话日志。

## 10. 测试覆盖大致范围

`test_learning_deepagent.py` 主要覆盖：

- Markdown 会话列表、标题生成和解析
- 配置读取、保存和更新
- 错题本加载、保存和记录策略
- 薄弱点聚合和难度建议
- 判断题、选择题本地评估
- 题目展示和反馈格式化
- `dev_cli.py` 是否正确导入做题模块
- 开始做题首条用户消息标题
- 空的新建会话是否允许显示聊天输入框
- 侧边栏操作是否不再包含“重置练习”

当前测试更偏核心纯函数和持久化逻辑，不覆盖完整 Streamlit UI 交互，也不真实调用 LLM。

## 11. 给后续 AI 的提示

在这个项目里，尽量遵守下面几条：

- 先读当前代码，再根据旧文档推断行为
- 不要继续引用已删除的 `LearnerState`、`intent`、`strategy`、`memory`、`chat`、`ui` 等旧模块
- 不要把 `attempts` 当作所有题目的完整历史，它更接近“算法题记录 + 客观题错题”
- 不要把 `session_memory/` 当成纯缓存，它保存用户可见历史和错题本
- 不要删除或改写 `.summary.md` 摘要侧车格式，除非同步修改读取逻辑
- 不要假设 agent 有工具能力；当前模型能力来自对话本身
- 修改 prompt JSON schema 时，同步检查 `quiz_flow.py` 的字段读取和测试断言
- 修改题型、难度或错题本结构时，同步更新 `quiz_models.py`、`quiz_prompts.py`、`quiz_flow.py`、`error_notebook.py` 和测试

## 12. 目前可确认的项目边界

当前仓库能确认的是：

- 这是一个编程做题教练，不是通用聊天机器人
- 做题流程是主线，自由聊天服务于答疑和引导回题目
- 题目由 LLM 生成，客观题判分尽量本地完成
- 错题本和统计会跨会话保存
- 会话日志会落盘为 Markdown，历史标题优先来自第一条用户消息
- 上下文摘要是侧车文件，不会覆盖原会话
- Web 前端和 CLI 调试入口共用核心做题模块

如果后续继续扩展，建议沿着“题型、评估、错题复盘、难度策略、统计展示”这些现有边界推进，不要凭旧文档把项目重构回学习画像式聊天助手。
