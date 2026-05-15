# 项目框架说明

> 这份文档是给后续 AI 使用的项目说明，目标是减少“想当然”。  
> 下面内容只描述当前代码库里**已经存在**的结构、入口、数据流和约束，不替代代码本身。

## 1. 项目定位

这是一个基于 Streamlit 的“AI 学习助手”项目，核心目标不是直接给标准答案，而是帮助用户完成：

- 学习目标梳理
- 水平判断
- 小步讲解
- 练习引导
- 错误反馈
- 会话复盘

项目内部把用户抽象成一个可持续更新的 `LearnerState`，并把每轮对话写入 Markdown 会话文件，同时保存一份长期学习画像 JSON。

## 2. 启动入口

### Web 前端

- `app.py`

这是主入口。使用 Streamlit 渲染界面，包含：

- 左侧：会话列表
- 中间：聊天窗口
- 右侧：上下文窗口与用户画像

### 命令行调试入口

- `dev_cli.py`

这是给开发调试用的 CLI 循环，不是正式前端。适合快速验证后端对话逻辑。

## 3. 依赖概况

`requirements.txt` 里当前依赖很少：

- `deepagents`
- `langchain-openai`
- `python-dotenv`
- `streamlit`

说明：

- 模型调用通过 `ChatOpenAI` 完成
- Agent 通过 `deepagents.create_deep_agent` 创建
- `.env` 用于读取 API 配置

## 4. 目录结构

### `learning_agent/`

这是核心业务包。对外暴露的主要能力都在这里。

### `session_memory/`

运行时数据目录，主要存：

- 会话 Markdown 日志
- 长期学习画像 JSON
- 会话压缩摘要侧车文件

### `docs/`

项目文档目录，当前已有 superpowers 的 spec/plan 文件。

## 5. 核心模块职责

### `learning_agent/models.py`

定义基础数据结构与长度上限：

- `LearnerState`
- `TeachingStrategy`
- 各种最大长度常量

`LearnerState` 里最重要的字段：

- `current_topic`
- `level`
- `known_points`
- `weak_points`
- `learning_goals`
- `preferences`
- `profile_summary`
- `last_activity`
- `next_step`
- `total_turns`
- `recent_intents`
- `updated_at`

### `learning_agent/intent.py`

基于关键词的轻量意图识别与主题推断：

- `classify_intent(user_input)`
- `infer_topic(user_input, learner_state)`

当前意图类别只有：

- `study_plan`
- `exercise`
- `review`
- `code_help`
- `concept_question`

### `learning_agent/strategy.py`

根据意图和画像选择本轮教学策略：

- `choose_teaching_strategy(intent, learner_state)`

这里返回的不是复杂对象，只是一个 `TeachingStrategy(name, instruction)`。

### `learning_agent/memory.py`

负责学习画像的持久化与更新：

- `load_learner_state(...)`
- `save_learner_state(...)`
- `update_learning_state(...)`
- `trim_learner_state(...)`

重要点：

- 画像保存在 `session_memory/learner_profile.json`
- 文件损坏或缺失时，会回退到默认 `LearnerState()`
- 保存前会裁剪长度，避免长期膨胀
- 画像更新是规则驱动，不是模型自动写回

### `learning_agent/session.py`

负责 Markdown 会话文件：

- `create_session_log()`
- `append_session_log(...)`
- `list_session_logs(...)`
- `read_session_messages(...)`
- `session_title_from_messages(...)`

会话文件命名形如：

- `session-YYYYMMDD-HHMMSS.md`

会话文件里用二级标题区分角色：

- `## 你`
- `## 学习助手`

### `learning_agent/context.py`

负责上下文压缩与摘要侧车文件：

- `build_context_messages(...)`
- `compress_session_context_if_needed(...)`
- `read_context_summary_state(...)`
- `write_context_summary(...)`
- `context_summary_path(...)`
- `estimate_tokens(...)`
- `should_compress_context(...)`

压缩摘要文件命名形如：

- `session-YYYYMMDD-HHMMSS.summary.md`

这里的压缩不是删除原会话，而是把旧内容转成摘要，保留最近消息。

### `learning_agent/prompts.py`

负责给模型拼装输入：

- `SYSTEM_PROMPT`
- `build_learning_context(...)`

`SYSTEM_PROMPT` 明确要求模型：

- 默认中文回答
- 优先帮助用户真正学会
- 先诊断，再讲解，再练习，再反馈
- 面对练习题不要直接泄露最终答案

### `learning_agent/streaming.py`

负责单轮对话流程、流式输出、会话压缩摘要生成：

- `prepare_learning_turn(...)`
- `stream_learning_reply(...)`
- `finish_learning_turn(...)`
- `stream_learning_turn(...)`
- `summarize_session_context(...)`
- `compress_session_context_if_needed(...)`

这是对话主流程的核心中间层。

### `learning_agent/chat.py`

把一轮对话串起来：

- 先写用户消息
- 再准备 prompt
- 再流式拿回复
- 最后更新画像并写入助手消息

### `learning_agent/agent.py`

负责构建底层 Agent：

- 从 `.env` 读取模型名 `DEEPAGENTS_MODEL`
- 读取 `OPENAI_API_KEY`
- 读取可选 `OPENAI_BASE_URL`
- 用 `ChatOpenAI` 包装模型
- `tools=[]`

当前代码里没有给 agent 挂工具。

### `learning_agent/ui.py`

负责 Streamlit 侧的表单、标签转换与错误提示：

- `profile_state_to_form_data(...)`
- `apply_profile_form_data(...)`
- `level_to_label(...)`
- `label_to_level(...)`
- `humanize_chat_error(...)`
- `format_session_summary(...)`

这里还包含用户画像表单所需的中文标签映射。

### `learning_agent/__init__.py`

这是对外导出的公共接口汇总。后续代码如果要调用这个包，优先从这里看可用函数。

## 6. 运行数据流

### 一次聊天的主流程

1. 用户在 `app.py` 输入消息
2. 当前消息追加到会话 Markdown
3. 读取历史消息和摘要
4. `prepare_learning_turn(...)` 生成模型输入
5. 如果上下文接近阈值，先做摘要压缩
6. `stream_learning_reply(...)` 流式生成回复
7. `finish_learning_turn(...)` 更新画像并落盘
8. `save_learner_state(...)` 保存长期画像 JSON

### 会话压缩逻辑

当前实现不是无限截断，而是：

- 用估算 token 判断是否接近模型上下文上限
- 超阈值时，把旧消息压缩成 `.summary.md`
- 保留最近 `RECENT_MESSAGE_LIMIT` 条消息作为直接上下文

默认相关值：

- `RECENT_MESSAGE_LIMIT = 12`
- `CONTEXT_COMPRESSION_THRESHOLD = 0.75`

## 7. 运行时文件约定

### 长期画像

- `session_memory/learner_profile.json`

### 会话日志

- `session_memory/session-*.md`

### 会话摘要侧车

- `session_memory/session-*.summary.md`

## 8. 重要约束

### 语言

项目文案和用户交互默认中文。代码标识符仍然是英文。

### 模型配置

`app.py` 启动时会检查：

- `OPENAI_API_KEY` 必须存在

`dev_cli.py` 也是同样要求。

### 模型兼容性

`humanize_chat_error(...)` 里已经明确处理了两类常见问题：

- 模型名不被中转站支持
- 返回值格式不符合 OpenAI-compatible 预期

### Agent 工具

当前 agent 没有绑定任何工具。不要默认它能联网、查库或调用外部 API。

### 画像更新方式

画像主要靠规则更新，不是 LLM 自己决定写哪些字段。

### 上下文长度

不要假设消息会无限增长。代码里已经有摘要压缩和最近消息裁剪机制。

## 9. 测试覆盖大致范围

`test_learning_deepagent.py` 主要覆盖了：

- 意图识别
- 教学策略选择
- 画像更新与裁剪
- 画像 JSON 的读写
- 会话 Markdown 的读写
- 上下文摘要文件的读写
- 流式对话流程
- UI 辅助函数
- 错误提示文案

这意味着很多核心行为已经有回归测试，后续改动时优先保持这些接口和语义不变。

## 10. 给后续 AI 的提示

在这个项目里，尽量遵守下面几条：

- 先读代码，再推断行为
- 不要把 `tools=[]` 当成遗漏，当前就是没有工具
- 不要把 `session_memory/` 当成纯缓存，它同时是持久化数据
- 不要删除或改写会话摘要侧车文件格式，除非同步改动读取逻辑
- 不要假设 `LearnerState` 会被模型自动维护，它是代码主动更新的
- 不要把 Streamlit 前端和 CLI 入口混为一谈

## 11. 目前可确认的项目边界

当前仓库能确认的是：

- 这是一个学习辅导型 AI，而不是通用聊天机器人
- 核心是“状态化学习对话”
- 对话数据会落盘
- 长期画像会跨会话保存
- 上下文会被压缩
- 前端与调试 CLI 都已经存在

如果后续有人要继续扩展，建议优先沿着这些既有边界做，不要凭想象重构成另一个产品。
