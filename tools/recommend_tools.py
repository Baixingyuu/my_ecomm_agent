"""
产品推荐工具
基于用户画像 + 多维度匹配评分，为用户推荐合适的商品。
"""

import json
from tools.base import BaseTool, get_db_connection


class RecommendProductTool(BaseTool):
    """基于用户画像的智能商品推荐"""

    name = "recommend_products"
    description = (
        "基于用户的历史偏好（尺码、品牌、价格范围、风格等）和当前需求，"
        "从商品库中智能推荐最合适的商品。适用于用户请求推荐、选购建议等场景。"
    )
    parameters = {
        "user_id": {
            "type": "string",
            "description": "用户ID（如 U10001）",
            "required": True,
        },
        "category": {
            "type": "string",
            "description": "商品类别筛选（可选）: 鞋类/数码/美妆/生鲜/家居/服饰/文具",
            "required": False,
        },
        "occasion": {
            "type": "string",
            "description": "使用场景（可选）: 运动/日常/送礼/户外/通勤 等",
            "required": False,
        },
        "budget_max": {
            "type": "number",
            "description": "预算上限（可选），单位: 元",
            "required": False,
        },
    }

    def execute(self, user_id: str = None, category: str = None,
                occasion: str = None, budget_max: float = None, **kwargs) -> str:
        if not user_id:
            return self._error("缺少必填参数: user_id")

        # 延迟导入避免循环依赖
        from agent.memory_manager import UserProfileManager

        # 1. 获取用户画像
        profile_mgr = UserProfileManager()
        profile = profile_mgr.get_profile(user_id)

        # 2. 获取用户历史购买记录
        purchased_products = self._get_purchase_history(user_id)

        # 3. 获取候选商品
        candidates = self._get_candidate_products(category, budget_max)

        if not candidates:
            return self._ok({
                "status": "no_match",
                "msg": "抱歉，暂无符合条件的商品推荐",
                "recommendations": [],
            })

        # 4. 多维度评分
        scored = []
        for product in candidates:
            score, reasons = self._score_product(
                product, profile, purchased_products, category, occasion, budget_max
            )
            scored.append((score, product, reasons))

        # 5. 按得分排序，取 Top-5
        scored.sort(key=lambda x: x[0], reverse=True)
        top5 = scored[:5]

        recommendations = []
        for rank, (score, product, reasons) in enumerate(top5, 1):
            rec = {
                "rank": rank,
                "product_id": product["id"],
                "name": product["name"],
                "category": product["category"],
                "price": product["price"],
                "description": product["description"],
                "match_score": score,
                "reasons": reasons,
            }
            # 如果用户有鞋码偏好且是鞋类商品
            if product["category"] == "鞋类" and profile.get("shoe_size"):
                rec["size_hint"] = f"根据您的偏好，建议选择 {profile['shoe_size']} 码"
            if product["category"] == "服饰" and profile.get("clothing_size"):
                rec["size_hint"] = f"根据您的偏好，建议选择 {profile['clothing_size']} 号"

            recommendations.append(rec)

        # 构建结果
        result = {
            "status": "success",
            "user_id": user_id,
            "total_candidates": len(candidates),
            "recommendations": recommendations,
        }

        # 附带画像摘要
        profile_summary = profile_mgr.get_profile_summary(user_id)
        if profile_summary != "暂无用户偏好记录":
            result["user_preferences"] = profile_summary

        return self._ok(result)

    def _get_purchase_history(self, user_id: str) -> set:
        """获取用户历史购买的商品ID集合"""
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT DISTINCT product_id FROM orders WHERE user_id = ?",
                (user_id,)
            )
            return {row["product_id"] for row in cursor.fetchall()}
        finally:
            conn.close()

    def _get_candidate_products(self, category: str = None,
                                 budget_max: float = None) -> list[dict]:
        """获取候选商品列表"""
        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            query = "SELECT * FROM products WHERE status = 'ON_SALE' AND stock > 0"
            params = []

            if category:
                query += " AND category = ?"
                params.append(category)

            if budget_max is not None:
                query += " AND price <= ?"
                params.append(budget_max)

            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def _score_product(self, product: dict, profile: dict,
                       purchased: set, category: str = None,
                       occasion: str = None, budget_max: float = None) -> tuple:
        """
        多维度评分一个商品。
        Returns: (score, reasons_list)
        """
        score = 0
        reasons = []

        # (1) 品牌偏好匹配 (+30)
        preferred_brands = profile.get("preferred_brands", [])
        if preferred_brands:
            for brand in preferred_brands:
                if brand.lower() in product["name"].lower():
                    score += 30
                    reasons.append(f"匹配您偏好的品牌「{brand}」")
                    break

        # (2) 价格范围匹配 (+20)
        price_range = profile.get("price_range")
        if price_range and "-" in str(price_range):
            try:
                low, high = map(float, str(price_range).split("-"))
                if low <= product["price"] <= high:
                    score += 20
                    reasons.append("价格在您的偏好范围内")
            except (ValueError, TypeError):
                pass

        # (3) 类别匹配 (+20) — 如果用户指定了类别
        if category and product["category"] == category:
            score += 20
            reasons.append(f"属于您需要的「{category}」类别")

        # (4) 风格/场景匹配 (+15)
        style_prefs = profile.get("style_preferences", [])
        tech_tags = product.get("tech_tags", "[]")
        try:
            tags = json.loads(tech_tags) if isinstance(tech_tags, str) else tech_tags
        except json.JSONDecodeError:
            tags = []

        if occasion:
            occasion_keywords = {
                "运动": ["篮球", "跑鞋", "运动", "缓震", "透气"],
                "日常": ["经典", "休闲", "日常", "百搭"],
                "送礼": ["礼盒", "限量", "旗舰", "Pro"],
                "户外": ["防水", "防风", "保暖", "户外"],
                "通勤": ["简约", "商务", "经典"],
            }
            kw_list = occasion_keywords.get(occasion, [])
            for kw in kw_list:
                if kw in product["name"] or kw in product.get("description", ""):
                    score += 15
                    reasons.append(f"适合「{occasion}」场景")
                    break

        if style_prefs:
            for style in style_prefs:
                if (style in product["name"] or
                    style in product.get("description", "") or
                    any(style in t for t in tags)):
                    score += 10
                    reasons.append(f"匹配您的「{style}」风格偏好")
                    break

        # (5) 新品类探索加分 (+10) — 推荐用户没买过的品类
        if product["id"] not in purchased:
            # 检查是否是用户没买过的品类
            conn = get_db_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT DISTINCT p.category FROM orders o "
                    "JOIN products p ON o.product_id = p.id "
                    "WHERE o.user_id = (SELECT user_id FROM orders WHERE product_id = ? LIMIT 1)",
                    (product["id"],)
                )
                bought_categories = {row["category"] for row in cursor.fetchall()}
            finally:
                conn.close()

            if product["category"] not in bought_categories:
                score += 10
                reasons.append("为您探索新品类")
        else:
            # 复购加分
            score += 5
            reasons.append("您购买过此商品，可能需要补货")

        # (6) 库存充足加分 (+5)
        if product.get("stock", 0) > 100:
            score += 5
        elif product.get("stock", 0) < 10:
            reasons.append("⚡ 库存紧张，建议尽快下单")

        # (7) 基础分 — 所有有效商品至少有点分
        score += 5

        if not reasons:
            reasons.append("热门推荐商品")

        return score, reasons
