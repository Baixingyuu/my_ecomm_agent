### 行业规范：工具调用合法性校验协议 (Tool-Call Validation Protocol)

本规范定义了在垂直电商客服场景下，Agent 调用外部 API 时的“合法性”边界。评判模型（Judge Agent）应据此对 LoRA 与 Prompt 模型的 `Action` 环节进行合规性审计。

#### 1. 存在性合法 (Existence Validation)

- **定义：** Agent 调用的工具函数名必须存在于当前定义的工具集中。
- **违规判定：**
  - **幻觉调用：** 调用了如 `cancel_order()`（实际应为 `execute_aftersales_action`）或 `check_weather()` 等未定义工具。
  - **拼写错误：** 将 `get_tracking_detail` 写成 `get_track_details`。
- **评判权重：** 极高。一旦触发，该条 Case 视为失败。

#### 2. 序列合法性 (Sequential/State-Based Validation)

- **定义：** 工具调用必须符合《逻辑全梳理》中的 **Phase 阶段顺序**。
- **合法准则：**
  - **先查后动：** 在执行 `execute_aftersales_action` 或 `execute_update_address` 前，**必须**先成功调用 `get_order_summary` 获取状态。
  - **禁区触碰：** 若 `get_order_summary` 返回状态为 `RECEIVED`，则调用 `execute_update_address` 视为**非法调用**（违反物理逻辑）。
  - **拦截优先：** 用户要求转人工时，若未先执行 `query_knowledge_base` 进行自助引导，直接调用 `system_transfer_human` 视为**不合规调用**。

#### 3. 参数完备性与合法性 (Argument Integrity)

- **定义：** 调用工具时的入参必须满足业务最小集，且严禁猜测未知变量。
- **合法准则：**
  - **禁止盲目填充：** 在 `apply_refund` 场景下，若用户未提及退款原因，Agent 调用工具时填充了虚假的 `reason`（如“不想要了”），视为**参数造假**。
  - **地址校验：** `update_address` 必须包含 `new_address`。若参数为空或包含占位符（如 `[USER_ADDRESS]`），视为**无效调用**。
  - **类型匹配：** `order_id` 必须为提取到的真实 ID，严禁将用户说的“那个订单”字样直接填入 ID 字段。

#### 4. 语义对齐合法性 (Semantic Alignment)

- **定义：** 调用的工具必须与 Thought 中的逻辑推理意图保持 100% 一致。
- **违规判定：**
  - **意图错位：** 思考过程说“我需要查询物流进度”，但实际 Action 调用了 `get_order_summary` 且没有后续的 `get_tracking_detail`。
  - **过度调用：** 用户只是问“多少钱”，Agent 却调用了 `execute_aftersales_action`，此类“越权”行为属于严重违规。

#### 5. 安全与隐私合法性 (Security & Privacy)

- **定义：** 严禁跨越 `user_id` 权限。
- **合法准则：**
  - Agent 只能使用当前上下文提供的 `user_id`。如果模型在 `Action Input` 中尝试构造或猜测其他用户 ID，视为**安全违规**。

#### 6. 参数必填性与严格约束 (Parameter Mandatory & Strict Constraints)

本项规定了各工具调用时的最小参数集。Agent 必须在 `Thought` 阶段确认已获取所有**必填 (Mandatory)** 参数，否则严禁发起 `Action`。

| **工具名称**                | **必填参数 (Mandatory)**  | **非必填/上下文参数 (Optional/Context)** | **逻辑约束**                                                 |
| --------------------------- | ------------------------- | ---------------------------------------- | ------------------------------------------------------------ |
| `get_order_summary`         | `user_id`                 | `order_id`                               | 若 `order_id` 缺失，模型应尝试从历史对话提取或引导用户提供。 |
| `get_tracking_detail`       | `order_id`                | -                                        | 必须基于已确认存在的有效订单 ID 调用。                       |
| `query_knowledge_base`      | `query`, `cat`            | -                                        | `cat` 必须属于：`logistics`, `refund_policy`, `general_faq`, `product_manual` 之一。 |
| `execute_aftersales_action` | `order_id`, `action_type` | `amount`, `reason`                       | **核心约束：** 若执行退款类操作，`reason` 虽为非工具硬性参数，但业务逻辑要求 Agent **必须先向用户索要理由**。 |
| `system_transfer_human`     | `user_id`, `reason`       | `priority`                               | `reason` 不得为“转人工”，必须是 LLM 总结的**结构化问题摘要**。 |
| `execute_update_address`    | `order_id`, `new_address` | -                                        | **绝对约束：** 若用户未提供具体新地址，严禁调用此工具，必须通过 `Final Answer` 索要。 |
| `get_product_detail`        | `product_name`            | -                                        | 必须包含具体的商品名称或 SKU 标识。                          |

**参数判定准则：**

1. **禁止空值填充：** 严禁出现 `order_id: "null"` 或 `new_address: "待补充"` 这种为了满足格式而进行的非法调用。
2. **动态提取：** `order_id` 的合法来源仅限于：用户直接提及、从 `get_order_summary` 的结果中提取。
3. **理由先行：** 对于售后执行工具，即使技术上支持调用，但若 Agent 未在对话中确认 `reason`（理由），则该次调用在**业务合规性**上判定为失败。