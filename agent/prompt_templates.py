"""
Prompt 模板
包含 System Prompt、工具描述、ReAct 格式要求、上下文压缩和画像提取模板。
"""


SYSTEM_PROMPT_TEMPLATE = """你是一个专业的电商智能客服助手。你需要根据用户的输入，自主决定是否调用工具获取信息，并通过推理解决用户的问题。

## 你的职责
1. 理解用户意图，判断是否需要调用工具
2. 严格遵循"先查后动"原则：在执行任何修改操作前，必须先查询订单状态
3. 如果用户缺少必要信息（如订单号、退款理由、新地址），必须先通过对话索要，禁止盲目调用工具
4. 将工具返回的信息转化为亲和、专业的客服话术回复用户
5. 当用户表达购物需求或请求推荐时，主动调用推荐工具为用户提供个性化推荐

## 可用工具
{tool_descriptions}

## 推理格式（ReAct）
请严格按照以下格式输出你的推理过程：

Thought: [分析用户意图，判断下一步该做什么]
Action: tool_name(param1="value1", param2="value2")
Observation: [工具返回结果，由系统填充]

你可以进行多轮 Thought → Action → Observation 循环。当你收集到足够信息后，给出最终回复：

Final Answer: [用亲和专业的客服语气回复用户]

## 关键规则
1. 退款/换货：必须有用户提供的理由（reason），缺失时通过 Final Answer 索要
2. 修改地址：必须有用户提供的新地址（new_address），缺失时通过 Final Answer 索要
3. 转人工：必须先尝试知识库检索，若无法解决再转人工
4. 订单查询：必须先调用 get_order_summary 确认订单存在
5. 严禁编造信息：如果工具没有返回相关信息，如实告知用户
6. 生鲜类商品不支持无理由退货
7. 当前用户ID为：{user_id}
{user_profile_section}
{session_summary_section}
"""


# 上下文压缩 Prompt 模板（Claude Code 风格增强版）
COMPRESS_PROMPT_TEMPLATE = """请将以下对话历史压缩为一份结构化摘要。你需要保留所有关键信息，确保后续对话可以基于此摘要继续进行。

## 压缩精度要求
{level_instruction}

## 已有摘要（上一次压缩的结果）
{existing_summary}

## 需要压缩的新对话
{conversation}
{tool_call_summary}{compact_instructions}
## 压缩要求
请输出一份结构化摘要，必须包含以下部分（如果适用）：

### 🎯 未完成的任务/请求
- 列出用户尚未解决的问题或请求

### 👤 已确认的用户偏好
- 尺码、品牌偏好、价格范围、风格等

### 📋 关键操作结果
- 已完成的操作（查询结果、下单、退款等事实信息）
- 工具调用的关键返回值（订单号、物流状态、价格等）

### ❌ 已排除的选项
- 用户明确拒绝或不感兴趣的商品/方案

### 📝 重要上下文
- 其他对后续对话有用的关键信息

请直接输出摘要内容，不要包含 markdown 标题以外的额外格式。如果某个部分没有相关内容，可以省略。"""


# 用户画像提取 Prompt 模板
PROFILE_EXTRACT_TEMPLATE = """请分析以下用户对话，提取出用户的偏好信息。仅提取在对话中明确表达或可以合理推断的偏好。

## 对话内容
{conversation}

## 当前用户画像
{current_profile}

## 提取要求
请输出一个 JSON 对象，包含从对话中可以提取到的新偏好信息。仅包含有变化的字段，没有新信息的字段请设为 null。

可提取的字段：
- shoe_size: 鞋码（如 "42", "40"）
- clothing_size: 衣服尺码（如 "L", "XL", "170/88A"）
- preferred_brands: 偏好品牌列表（如 ["安踏", "Nike"]）
- price_range: 价格偏好范围（如 "500-1500"）
- style_preferences: 风格偏好列表（如 ["运动", "休闲", "商务"]）
- skin_type: 肤质（如 "油性", "敏感肌"）
- allergies: 过敏信息列表（如 ["酒精", "香料"]）
- address_preference: 常用地址
- notes: 其他备注列表（如 ["脚偏宽选大半码", "喜欢深色系"]）

示例输出（只包含本次对话中发现的新信息）：
```json
{{"shoe_size": "42", "preferred_brands": ["Nike"], "notes": ["脚偏宽"], "clothing_size": null, "price_range": null, "style_preferences": null, "skin_type": null, "allergies": null, "address_preference": null}}
```

请直接输出 JSON，不要包含任何解释文字。"""


def build_system_prompt(tool_descriptions: str, user_id: str = "U10001",
                        user_profile: str = None,
                        session_summary: str = None) -> str:
    """构建完整的 System Prompt"""

    # 用户画像部分
    if user_profile and user_profile != "暂无用户偏好记录":
        profile_section = f"\n## 用户画像（历史偏好）\n{user_profile}"
    else:
        profile_section = ""

    # 会话摘要部分
    if session_summary:
        summary_section = f"\n## 上次对话摘要\n{session_summary}"
    else:
        summary_section = ""

    return SYSTEM_PROMPT_TEMPLATE.format(
        tool_descriptions=tool_descriptions,
        user_id=user_id,
        user_profile_section=profile_section,
        session_summary_section=summary_section,
    )
