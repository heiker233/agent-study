# 个人 AI 学习助手聊天界面设计

## 背景

当前项目是一个轻量 Python CLI agent，核心逻辑集中在 `learning_deepagent.py`。第一版前端目标不是做完整产品架构，而是把现有命令行交互变成一个可长期自用、好修改的网页聊天界面。

技术路线采用 Streamlit 单页应用。它可以直接复用现有 Python 代码，避免引入 Vue、React、独立 API 服务和数据库等较重架构。

## 目标范围

第一版只做三个核心能力：

- 聊天对话：用户可以在网页输入问题，看到助手回复。
- 会话记录：用户可以新建、切换、继续和查看历史会话。
- 用户画像：用户可以维护学习目标、当前水平、学习偏好等信息，并让这些信息真实影响 agent 回复。

第一版暂不做知识库上传、多用户登录、权限系统、远程部署、复杂数据分析和自动学习计划系统。

## 页面结构

页面使用三栏布局：

- 左侧栏：会话记录
- 中间区：聊天对话
- 右侧栏：用户画像

### 左侧会话栏

左侧显示：

- 应用名称：AI 学习助手
- 新建会话按钮
- 会话列表
- 当前选中会话高亮

每条会话显示：

- 会话标题
- 最近更新时间
- 消息数量

会话标题默认取用户第一条消息的前若干字符，后续可以支持手动重命名。

### 中间聊天区

中间聊天区显示：

- 当前会话标题
- 当前画像摘要
- 聊天消息流
- 底部输入框
- 发送按钮

消息分为用户消息和助手消息。第一版先不做流式输出，优先保证逻辑清楚；如果现有 agent 调用稳定后，再增加流式展示。

### 右侧用户画像栏

右侧用户画像始终展示当前全局画像。用户可以点击编辑按钮，在表单中修改并保存。

画像不是装饰信息，必须和后端字段一一对应。页面展示的字段，就是实际注入 agent 上下文的字段。

## 用户画像数据模型

画像使用本地 JSON 文件保存，建议路径：

```text
session_memory/learner_profile.json
```

字段结构：

```json
{
  "learning_goals": ["提升 Python 与 AI Agent 开发能力"],
  "current_level": "Python 基础已掌握，正在进入项目实战",
  "learning_preferences": ["先给例子", "少术语", "要练习题"],
  "focus_topics": ["Python", "LangChain", "AI Agent"],
  "weak_points": ["闭包", "异步编程"],
  "response_rules": ["默认使用中文", "复杂概念分步骤解释"]
}
```

字段用途：

- `learning_goals`：学习目标，用来影响回答方向。
- `current_level`：当前水平，用来控制解释深度。
- `learning_preferences`：学习偏好，用来决定回答组织方式。
- `focus_topics`：关注领域，用来帮助助手关联长期学习主题。
- `weak_points`：薄弱点，用来提醒助手补充基础。
- `response_rules`：回答要求，用来约束输出风格和格式。

## 画像接入方式

每次调用 agent 前，Streamlit 应用读取 `session_memory/learner_profile.json`，把画像格式化成一段中文上下文，和原有 `SYSTEM_PROMPT` 合并。

示例上下文：

```text
当前用户画像：
- 学习目标：提升 Python 与 AI Agent 开发能力
- 当前水平：Python 基础已掌握，正在进入项目实战
- 学习偏好：先给例子、少术语、要练习题
- 关注领域：Python、LangChain、AI Agent
- 薄弱点：闭包、异步编程
- 回答要求：默认使用中文、复杂概念分步骤解释
```

这样后端画像功能和前端画像内容保持一致：用户在右侧栏看到什么，agent 就能使用什么。

## 会话记录数据模型

会话记录建议使用 JSON 保存，便于 Streamlit 渲染和切换。建议目录：

```text
session_memory/sessions/
```

单个会话文件示例：

```json
{
  "id": "20260515-211000",
  "title": "Python 装饰器复习",
  "created_at": "2026-05-15T21:10:00+08:00",
  "updated_at": "2026-05-15T21:18:00+08:00",
  "messages": [
    {
      "role": "user",
      "content": "我想复习 Python 装饰器。"
    },
    {
      "role": "assistant",
      "content": "可以。先用一句话理解：装饰器是在不改原函数代码的情况下，给函数额外加一层行为。"
    }
  ]
}
```

现有的 Markdown 日志可以保留为导出或调试用途，但前端第一版以 JSON 会话文件为主，避免从 Markdown 反向解析消息。

## 代码组织建议

新增文件：

- `app.py`：Streamlit 前端入口。
- `profile_store.py`：读取、保存和格式化用户画像。
- `session_store.py`：创建、读取、更新和列出会话。

调整现有文件：

- `learning_deepagent.py` 保留 agent 构建逻辑。
- 把 CLI 专属逻辑留在 `main()` 中，避免影响 Streamlit import。
- 增加一个可复用调用函数，例如 `run_agent(user_input, profile_context)`，供 `app.py` 调用。

## 数据流

一次聊天请求的流程：

1. 用户在 Streamlit 输入框提交问题。
2. `app.py` 读取当前会话和用户画像。
3. `profile_store.py` 把画像格式化成中文上下文。
4. `learning_deepagent.py` 构建或复用 agent。
5. agent 根据用户输入和画像上下文生成回复。
6. `session_store.py` 把用户消息和助手回复写入当前会话 JSON。
7. Streamlit 页面刷新并展示最新消息。

## 错误处理

第一版需要处理这些情况：

- `.env` 缺少 `OPENAI_API_KEY`：页面显示中文错误提示，并提示用户配置环境变量。
- `session_memory/learner_profile.json` 不存在：自动创建默认画像。
- 会话目录不存在：自动创建。
- agent 调用失败：把错误显示在聊天区，并保留用户输入，方便重试。
- 会话文件损坏：跳过损坏文件，并在侧边栏显示提示。

## 测试与验证

第一版完成后需要验证：

- 启动 `streamlit run app.py` 后页面可打开。
- 可以新建会话。
- 可以发送消息并得到回复。
- 刷新页面后历史消息仍存在。
- 切换会话后消息正确。
- 修改用户画像后，`session_memory/learner_profile.json` 正确更新。
- agent 调用前实际包含画像上下文。

## 后续扩展

后续可以增量加入：

- 流式输出。
- 会话重命名。
- 会话删除。
- 学习摘要保存。
- 每个会话关联独立学习主题。
- 从聊天中自动提取薄弱点并写入用户画像，但第一版先不自动修改画像，避免误判。
