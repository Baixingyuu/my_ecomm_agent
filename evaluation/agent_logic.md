### 垂直电商客服 Agent 逻辑全梳理

#### 1. query_order (查询订单/物流)

- **核心工具集：**
  - `get_order_summary(user_id, order_id=None)`：返回订单基本状态、商品名、下单时间。
  - `get_tracking_detail(order_id)`：返回实时物流节点、快递公司。
  - `query_knowledge_base(query, cat='logistics')`：返回发货时效、物流赔付标准。
- **入参规范：**
  - `user_id`：全局继承。
  - `order_id`：优先从当前对话提取；若无，则从 `get_order_summary` 的结果中提取。
- **决策树逻辑：**
  - **Phase A (身份确认)：** 必须先通过 `get_order_summary` 确认订单存在。
  - **Phase B (意图分流)：**
    - **If** 订单状态为 `SHIPPED` 且问进度 -> 调 `get_tracking_detail`。
    - **If** 订单状态为 `UNSHIPPED` 或用户抱怨慢 -> 调 `query_knowledge_base`。
- **兜底策略：** 若多个工具调用后仍无法解决，输出 `Final Answer` 引导用户描述更具体的问题或转接人工。

#### 2. apply_refund（退款/退货/换货/补发）

- **工具集：**
  - `get_order_summary(user_id, order_id=None)`：获取订单状态、实付金额、类目。
  - `query_knowledge_base(query, cat='refund_policy')`：检索特定类目或状态下的售后政策。
  - `execute_aftersales_action(order_id, action_type, amount=None)`：执行具体售后指令。
- **入参规范：**
  - `reason`：**关键变量**。若用户输入缺失理由，Agent **必须优先**通过对话索要理由，禁止直接调用工具。
- **深化逻辑：**
  - **Phase A (前置检查)：** 先调 `get_order_summary`。若订单已超过售后有效期（如签收超过7天且非质量问题），直接 Final Answer 解释原因。
  - **Phase B (规则对齐)：** 调用 `query_knowledge_base` 获取“硬性准则”。
    - **示例：** 若用户想退生鲜，RAG 返回“不支持无理由”，而 reason 是“不喜欢”，则直接拒绝。
  - **Phase C (状态化执行 `action_type` 映射)：**
    - `UNSHIPPED` -> 映射为 `CANCEL_ORDER_REFUND` (极速退款)。
    - `TRANSIT` -> 映射为 `INTERCEPT_LOGISTICS` (物流拦截)。
    - `DELIVERED/RECEIVED` -> 映射为 `RETURN_AND_REFUND` (退货退款) 或 `EXCHANGE_GOODS` (换货)。
- **异常处理：**若 `execute_aftersales_action` 返回“当前状态不可修改”，需告知用户人工介入或说明具体冲突点。

#### 3. transfer_human（转人工客服）

- **工具集：**
  - `query_knowledge_base(query, cat='general_faq')`：通用业务知识库检索。
  - `system_transfer_human(user_id, reason, priority='normal')`：触发后端人工坐席分配逻辑。
- **深化逻辑：**
  - **Phase A (知识库拦截 - 降本增效)：** 即使意图是转人工，也必须先尝试 `query_knowledge_base`。
    - **Thought 引导：** “用户想找人工咨询开票，我应先查阅知识库看是否有自助开票指南。”
  - **Phase B (转人工触发准则)：** 满足以下任一条件时方可调用 `system_transfer_human`：
    1. 知识库返回结果与用户需求相关度极低。
    2. 用户情绪激烈（检测到辱骂、强烈投诉意愿）。
    3. 涉及复杂纠纷（如：多笔订单重复计费、退款金额争议）。
  - **Phase C (上下文传承)：** 调用工具时，`reason` 参数必须是 LLM 总结后的**结构化摘要**，而不是简单的“转人工”。
- **异常处理：** 若当前非人工工作时间（后端返回 `OFF_DUTY`），模型应 Final Answer 告知人工上班时间，并引导用户留言。

#### 4. update_address（更新收货地址）

- **工具集：**
  - `get_order_summary(user_id, order_id=None)`：确认订单当前的物理位置及拦截可能性。
  - `execute_update_address(order_id, new_address)`：实际写入新地址。
- **入参规范：**
  - `new_address`：**必填且需校验**。若用户只说“我想改地址”但没给新地址，Agent 必须执行 `Final Answer` 索要地址，禁止调用工具。
- **深化逻辑：**
  - **Phase A (状态硬约束)：** 获取订单状态后，执行严格的分支判断：
    - **If** `RECEIVED / DELIVERED`：直接拒绝，解释商品已到货，无法修改。
    - **If** `TRANSIT`：调用修改工具，但必须在 `Final Answer` 中**额外提示**：“由于订单已在运输中，修改地址可能产生转寄费用或物流延时”。
    - **If** `UNSHIPPED`：直接修改并确认成功。
- **异常处理：** 若 `execute_update_address` 返回“超出原订单配送区域（如跨省）”，Agent 应提示用户可能需要补运费或建议取消重下。

#### 5. query_product_info（查询商品信息/参数）

- **工具集：**
  - `get_product_detail(product_name)`：获取 SKU 级别数据（价格、库存、尺码、颜色属性）。
  - `query_knowledge_base(query, cat='product_manual')`：获取说明书、材质描述、黑科技卖点等文本。
- **深化逻辑：**
  - **Phase A (多源信息融合)：** Agent 需要识别用户问题的本质。
    - **场景 1 (买不买得到)：** 问“还有 42 码吗？”，应先调用 `get_product_detail` 查看实时库存。
    - **场景 2 (好不好用)：** 问“这个中底科技脚感如何？”，应调用 `query_knowledge_base` 检索营销话术。
  - **Phase B (语义对齐)：** 若用户只给简称（如“那双 KT 凉拖”），Agent 应在 `Thought` 中尝试联想全称，若无法确定则返回 `Final Answer` 请用户确认具体款式。
- **异常处理：** 若商品下架，Agent 应基于 `get_product_detail` 的返回状态，礼貌推荐该系列的后续新款。

#### 6. knowledge_retrieval（知识/促销/政策综合检索）

- **工具集：**
  - `query_knowledge_base(query, cat='general_faq')`：涵盖大促规则、平台协议、防伪指南。
- **深化逻辑：**
  - **Phase A (关键词映射)：** 识别用户意图中的“时效性”。
    - **示例：** 用户问“现在买有优惠吗？”，Agent 应自动在 `query` 中加入“2026年春节/当前活动”等上下文，以获取最新政策。
  - **Phase B (信息脱敏与转译)：** **这是最关键的一步。**
    - RAG 返回的可能是生硬的后台文档（Raw Text）。
    - **要求：** Agent 必须将文档中的“规则条款”转化为“客服话术”。
    - *错误示范：* “规则显示满300减40。”
    - *正确示范：* “亲，现在咱们店有满减活动，您凑单到300元就能立减40元哦，非常划算！”
- **兜底策略：** 若知识库未检索到匹配项，Agent 严禁胡编乱造（Hallucination），应引导用户关注店铺公告或转人工处理。