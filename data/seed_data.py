"""
电商数据库初始化 & 种子数据
首次运行时自动创建 SQLite 数据库并灌入逼真的电商数据。
"""

import sqlite3
import os
import json
from datetime import datetime, timedelta
import random

DATABASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(DATABASE_DIR, "ecomm.db")


def get_db_path():
    """获取数据库路径，优先从环境变量读取"""
    from dotenv import load_dotenv
    load_dotenv()
    db_path = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)
    if not os.path.isabs(db_path):
        # 相对路径基于项目根目录
        project_root = os.path.dirname(DATABASE_DIR)
        db_path = os.path.join(project_root, db_path)
    return db_path


def create_tables(conn):
    """创建所有表"""
    cursor = conn.cursor()

    cursor.executescript("""
    -- 用户表
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        phone TEXT NOT NULL,
        address TEXT NOT NULL,
        vip_level INTEGER DEFAULT 0
    );

    -- 商品表
    CREATE TABLE IF NOT EXISTS products (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        price REAL NOT NULL,
        stock INTEGER NOT NULL DEFAULT 0,
        description TEXT,
        tech_tags TEXT,  -- JSON array
        status TEXT DEFAULT 'ON_SALE'  -- ON_SALE / OFF_SHELF / PRE_SALE
    );

    -- 订单表
    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        product_id TEXT NOT NULL,
        product_name TEXT NOT NULL,
        status TEXT NOT NULL,  -- UNSHIPPED / TRANSIT / DELIVERED / RECEIVED / CLOSED
        price REAL NOT NULL,
        quantity INTEGER DEFAULT 1,
        address TEXT NOT NULL,
        created_at TEXT NOT NULL,
        shipped_at TEXT,
        delivered_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (product_id) REFERENCES products(id)
    );

    -- 物流节点表
    CREATE TABLE IF NOT EXISTS tracking (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT NOT NULL,
        location TEXT NOT NULL,
        status TEXT NOT NULL,
        update_time TEXT NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(id)
    );

    -- 知识库表
    CREATE TABLE IF NOT EXISTS knowledge_base (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,  -- refund_policy / logistics / general_faq / product_manual / promotion
        query_keywords TEXT NOT NULL,
        content TEXT NOT NULL
    );

    -- 售后记录表
    CREATE TABLE IF NOT EXISTS aftersales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        action_type TEXT NOT NULL,  -- CANCEL_ORDER_REFUND / INTERCEPT_LOGISTICS / RETURN_AND_REFUND / EXCHANGE_GOODS
        status TEXT DEFAULT 'PENDING',  -- PENDING / PROCESSING / SUCCESS / FAILED
        reason TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(id)
    );

    -- 人工客服坐席表
    CREATE TABLE IF NOT EXISTS human_agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        status TEXT DEFAULT 'ONLINE',  -- ONLINE / BUSY / OFFLINE
        work_start TEXT NOT NULL,  -- HH:MM format
        work_end TEXT NOT NULL
    );

    -- 会话持久化表（记忆系统）
    CREATE TABLE IF NOT EXISTS chat_sessions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT DEFAULT '新对话',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        summary TEXT,  -- 压缩后的上下文摘要
        is_active INTEGER DEFAULT 1
    );

    -- 消息记录表（记忆系统）
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,  -- user / assistant / system
        content TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        metadata TEXT,  -- JSON: steps, tool calls 等
        FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
    );

    -- 用户画像表（记忆系统）
    CREATE TABLE IF NOT EXISTS user_profiles (
        user_id TEXT PRIMARY KEY,
        profile_data TEXT NOT NULL DEFAULT '{}',  -- JSON: 尺码、偏好、过敏等
        updated_at TEXT NOT NULL
    );
    """)
    conn.commit()


def seed_users(conn):
    """插入用户数据"""
    users = [
        ("U10001", "张伟", "138****1234", "北京市朝阳区建国路88号", 3),
        ("U10002", "李娜", "139****5678", "上海市浦东新区陆家嘴环路100号", 2),
        ("U10003", "王芳", "137****9012", "广州市天河区体育西路191号", 1),
        ("U10004", "刘洋", "136****3456", "深圳市南山区科技园南区", 0),
        ("U10005", "陈静", "135****7890", "杭州市西湖区文三路269号", 2),
        ("U10006", "赵强", "158****2345", "成都市武侯区天府大道北段1700号", 1),
        ("U10007", "孙丽", "159****6789", "武汉市江汉区解放大道688号", 0),
        ("U10008", "周明", "182****0123", "南京市鼓楼区中山北路283号", 3),
        ("U10009", "吴敏", "183****4567", "重庆市渝中区解放碑步行街", 1),
        ("U10010", "郑华", "186****8901", "天津市和平区南京路189号", 0),
        ("U10011", "马超", "152****1111", "西安市雁塔区高新路1号", 2),
        ("U10012", "黄丽丽", "153****2222", "苏州市工业园区星湖街328号", 1),
        ("U10013", "林峰", "155****3333", "厦门市思明区中山路120号", 0),
        ("U10014", "徐佳", "156****4444", "青岛市市南区香港中路76号", 2),
        ("U10015", "何婷", "157****5555", "长沙市岳麓区麓山南路2号", 1),
        ("U10016", "高远", "180****6666", "郑州市金水区花园路1号", 0),
        ("U10017", "宋雅", "181****7777", "济南市历下区经十路17923号", 1),
        ("U10018", "谢刚", "188****8888", "合肥市蜀山区长江西路189号", 0),
        ("U10019", "韩冰", "189****9999", "福州市台江区广达路68号", 2),
        ("U10020", "唐颖", "176****0000", "昆明市盘龙区北京路155号", 1),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO users (id, name, phone, address, vip_level) VALUES (?, ?, ?, ?, ?)",
        users
    )
    conn.commit()


def seed_products(conn):
    """插入商品数据"""
    products = [
        # 鞋类
        ("P001", "KT9篮球鞋", "鞋类", 899.0, 156, "安踏KT9旗舰篮球鞋，搭载氮科技中底", '["氮科技","碳板支撑","BOA系统"]', "ON_SALE"),
        ("P002", "NB574经典跑鞋", "鞋类", 599.0, 230, "New Balance 574 经典复古跑步鞋", '["ENCAP中底","猪巴革鞋面"]', "ON_SALE"),
        ("P003", "Air Jordan 1 Mid", "鞋类", 1299.0, 45, "Nike Air Jordan 1 Mid 经典篮球鞋", '["Air气垫","皮革鞋面"]', "ON_SALE"),
        ("P004", "飞织透气跑鞋", "鞋类", 299.0, 500, "轻量飞织面料透气跑步鞋", '["飞织面料","EVA中底"]', "ON_SALE"),
        ("P005", "ASICS Gel-Kayano 30", "鞋类", 1190.0, 78, "亚瑟士专业稳定跑鞋", '["GEL缓震","FF BLAST+","4D引导系统"]', "ON_SALE"),
        # 数码
        ("P006", "华为Mate60 Pro", "数码", 6999.0, 120, "华为旗舰5G智能手机", '["麒麟芯片","卫星通信","XMAGE影像"]', "ON_SALE"),
        ("P007", "AirPods Pro 2", "数码", 1899.0, 300, "苹果主动降噪无线耳机", '["H2芯片","自适应降噪","空间音频"]', "ON_SALE"),
        ("P008", "小米14 Ultra", "数码", 5999.0, 85, "小米旗舰影像手机", '["骁龙8Gen3","徕卡光学","大师人像"]', "ON_SALE"),
        ("P009", "iPad Air M2", "数码", 4799.0, 60, "苹果iPad Air M2芯片版", '["M2芯片","Liquid Retina","Apple Pencil"]', "ON_SALE"),
        ("P010", "索尼WH-1000XM5", "数码", 2999.0, 150, "索尼旗舰头戴降噪耳机", '["双芯片降噪","30mm驱动单元"]', "ON_SALE"),
        # 美妆
        ("P011", "完美日记动物眼影盘", "美妆", 129.0, 800, "16色动物眼影盘 大地色系", '["微粉技术","丝滑质地"]', "ON_SALE"),
        ("P012", "花西子同心锁口红", "美妆", 219.0, 350, "花西子浮雕工艺口红", '["花露精华","微浮雕工艺"]', "ON_SALE"),
        ("P013", "兰蔻小黑瓶精华", "美妆", 1080.0, 200, "兰蔻第二代小黑瓶精华液", '["二裂酵母","微生态科技"]', "ON_SALE"),
        ("P014", "珀莱雅双抗精华", "美妆", 249.0, 600, "珀莱雅抗糖抗氧双抗精华液", '["虾青素","麦角硫因"]', "ON_SALE"),
        # 生鲜
        ("P015", "阳澄湖大闸蟹礼盒", "生鲜", 388.0, 50, "正宗阳澄湖大闸蟹 4公4母", '["冰鲜直达","防伪溯源"]', "ON_SALE"),
        ("P016", "智利车厘子2斤装", "生鲜", 168.0, 100, "JJ级智利进口车厘子", '["产地直采","冷链配送"]', "ON_SALE"),
        ("P017", "新疆阿克苏苹果5斤", "生鲜", 39.9, 300, "正宗新疆冰糖心苹果", '["冰糖心","果径85mm+"]', "ON_SALE"),
        # 家居
        ("P018", "无印收纳盒三件套", "家居", 49.0, 400, "MUJI风格PP收纳盒 大中小三件套", '["PP材质","可叠放"]', "ON_SALE"),
        ("P019", "戴森V15吸尘器", "家居", 4490.0, 30, "戴森无线手持吸尘器V15", '["激光灰尘检测","HEPA过滤"]', "ON_SALE"),
        ("P020", "小米净水器1200G", "家居", 2499.0, 55, "小米厨下式净水器", '["RO反渗透","1200G大通量"]', "ON_SALE"),
        # 服饰
        ("P021", "优衣库摇粒绒外套", "服饰", 199.0, 500, "UNIQLO保暖摇粒绒拉链外套", '["摇粒绒","防静电处理"]', "ON_SALE"),
        ("P022", "波司登羽绒服", "服饰", 1599.0, 80, "波司登极寒系列长款羽绒服", '["800蓬鹅绒","防风防水"]', "ON_SALE"),
        ("P023", "Levi's 501经典牛仔裤", "服饰", 699.0, 200, "Levi's 501 Original直筒牛仔裤", '["原色丹宁","纽扣门襟"]', "ON_SALE"),
        # 文具
        ("P024", "百乐P500中性笔", "文具", 12.0, 2000, "PILOT百乐P-500中性笔0.5mm", '["针管笔尖","顺滑书写"]', "ON_SALE"),
        ("P025", "钢笔墨水50ml", "文具", 28.0, 800, "英雄牌非碳素钢笔墨水", '["不堵笔","防水"]', "ON_SALE"),
        # 下架商品
        ("P026", "KT7限量篮球鞋", "鞋类", 799.0, 0, "安踏KT7限量配色（已下架）", '["氮科技"]', "OFF_SHELF"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO products (id, name, category, price, stock, description, tech_tags, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        products
    )
    conn.commit()


def seed_orders(conn):
    """插入订单数据 — 覆盖各种状态"""
    now = datetime.now()

    orders = [
        # UNSHIPPED 订单 — 刚下单、未发货
        ("OD100001", "U10001", "P001", "KT9篮球鞋", "UNSHIPPED", 899.0, 1,
         "北京市朝阳区建国路88号", (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"), None, None),
        ("OD100002", "U10002", "P018", "无印收纳盒三件套", "UNSHIPPED", 49.0, 2,
         "上海市浦东新区陆家嘴环路100号", (now - timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S"), None, None),
        ("OD100003", "U10003", "P011", "完美日记动物眼影盘", "UNSHIPPED", 129.0, 1,
         "广州市天河区体育西路191号", (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"), None, None),
        ("OD100004", "U10005", "P007", "AirPods Pro 2", "UNSHIPPED", 1899.0, 1,
         "杭州市西湖区文三路269号", (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S"), None, None),

        # TRANSIT 订单 — 运输中
        ("OD100005", "U10001", "P002", "NB574经典跑鞋", "TRANSIT", 599.0, 1,
         "北京市朝阳区建国路88号", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1, hours=12)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100006", "U10004", "P006", "华为Mate60 Pro", "TRANSIT", 6999.0, 1,
         "深圳市南山区科技园南区", (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100007", "U10006", "P022", "波司登羽绒服", "TRANSIT", 1599.0, 1,
         "成都市武侯区天府大道北段1700号", (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100008", "U10008", "P019", "戴森V15吸尘器", "TRANSIT", 4490.0, 1,
         "南京市鼓楼区中山北路283号", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100009", "U10011", "P016", "智利车厘子2斤装", "TRANSIT", 168.0, 1,
         "西安市雁塔区高新路1号", (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(hours=20)).strftime("%Y-%m-%d %H:%M:%S"), None),

        # DELIVERED 订单 — 已送达
        ("OD100010", "U10002", "P003", "Air Jordan 1 Mid", "DELIVERED", 1299.0, 1,
         "上海市浦东新区陆家嘴环路100号", (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100011", "U10005", "P013", "兰蔻小黑瓶精华", "DELIVERED", 1080.0, 1,
         "杭州市西湖区文三路269号", (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")),

        # RECEIVED 订单 — 已签收
        ("OD100012", "U10001", "P004", "飞织透气跑鞋", "RECEIVED", 299.0, 1,
         "北京市朝阳区建国路88号", (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100013", "U10003", "P025", "钢笔墨水50ml", "RECEIVED", 28.0, 2,
         "广州市天河区体育西路191号", (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100014", "U10007", "P021", "优衣库摇粒绒外套", "RECEIVED", 199.0, 1,
         "武汉市江汉区解放大道688号", (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=9)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100015", "U10009", "P023", "Levi's 501经典牛仔裤", "RECEIVED", 699.0, 1,
         "重庆市渝中区解放碑步行街", (now - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100016", "U10010", "P015", "阳澄湖大闸蟹礼盒", "RECEIVED", 388.0, 1,
         "天津市和平区南京路189号", (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100017", "U10012", "P014", "珀莱雅双抗精华", "RECEIVED", 249.0, 1,
         "苏州市工业园区星湖街328号", (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")),

        # CLOSED 订单 — 已关闭/完成
        ("OD100018", "U10004", "P024", "百乐P500中性笔", "CLOSED", 12.0, 5,
         "深圳市南山区科技园南区", (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=29)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=27)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100019", "U10008", "P010", "索尼WH-1000XM5", "CLOSED", 2999.0, 1,
         "南京市鼓楼区中山北路283号", (now - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=19)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=17)).strftime("%Y-%m-%d %H:%M:%S")),

        # 额外订单 — 特殊测试场景
        ("OD100020", "U10013", "P017", "新疆阿克苏苹果5斤", "TRANSIT", 39.9, 2,
         "厦门市思明区中山路120号", (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(hours=16)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100021", "U10014", "P005", "ASICS Gel-Kayano 30", "RECEIVED", 1190.0, 1,
         "青岛市市南区香港中路76号", (now - timedelta(days=8)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100022", "U10015", "P008", "小米14 Ultra", "DELIVERED", 5999.0, 1,
         "长沙市岳麓区麓山南路2号", (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")),
        ("OD100023", "U10016", "P012", "花西子同心锁口红", "UNSHIPPED", 219.0, 1,
         "郑州市金水区花园路1号", (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S"), None, None),
        ("OD100024", "U10017", "P020", "小米净水器1200G", "TRANSIT", 2499.0, 1,
         "济南市历下区经十路17923号", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=1, hours=6)).strftime("%Y-%m-%d %H:%M:%S"), None),
        ("OD100025", "U10019", "P009", "iPad Air M2", "RECEIVED", 4799.0, 1,
         "福州市台江区广达路68号", (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
         (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
    ]

    conn.executemany(
        "INSERT OR IGNORE INTO orders (id, user_id, product_id, product_name, status, price, quantity, address, created_at, shipped_at, delivered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        orders
    )
    conn.commit()


def seed_tracking(conn):
    """插入物流节点数据"""
    now = datetime.now()

    tracking_data = [
        # OD100005 NB574 北京 TRANSIT
        ("OD100005", "浙江嘉兴仓库", "已揽收", (now - timedelta(days=1, hours=12)).strftime("%Y-%m-%d %H:%M")),
        ("OD100005", "浙江嘉兴转运中心", "已发出", (now - timedelta(days=1, hours=8)).strftime("%Y-%m-%d %H:%M")),
        ("OD100005", "上海分拨中心", "到达", (now - timedelta(hours=20)).strftime("%Y-%m-%d %H:%M")),
        ("OD100005", "北京顺义集散库", "运输中", (now - timedelta(hours=6)).strftime("%Y-%m-%d %H:%M")),

        # OD100006 华为Mate60 深圳 TRANSIT
        ("OD100006", "广东东莞仓库", "已揽收", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M")),
        ("OD100006", "广东深圳转运中心", "已发出", (now - timedelta(days=1, hours=18)).strftime("%Y-%m-%d %H:%M")),
        ("OD100006", "广东深圳南山配送站", "派送中", (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M")),

        # OD100007 波司登 成都 TRANSIT
        ("OD100007", "江苏常熟仓库", "已揽收", (now - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M")),
        ("OD100007", "上海转运中心", "已发出", (now - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M")),
        ("OD100007", "成都双流转运中心", "运输中", (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")),

        # OD100008 戴森 南京 TRANSIT
        ("OD100008", "苏州昆山仓库", "已揽收", (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")),
        ("OD100008", "南京栖霞转运中心", "到达", (now - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M")),
        ("OD100008", "南京鼓楼配送站", "派送中", (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")),

        # OD100009 车厘子 西安 TRANSIT (冷链)
        ("OD100009", "上海浦东冷链仓", "已揽收", (now - timedelta(hours=20)).strftime("%Y-%m-%d %H:%M")),
        ("OD100009", "西安未央冷链中转站", "运输中", (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")),

        # OD100020 苹果 厦门 TRANSIT
        ("OD100020", "新疆阿克苏产地仓", "已揽收", (now - timedelta(hours=16)).strftime("%Y-%m-%d %H:%M")),
        ("OD100020", "乌鲁木齐转运中心", "已发出", (now - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M")),

        # OD100024 净水器 济南 TRANSIT
        ("OD100024", "北京顺义仓库", "已揽收", (now - timedelta(days=1, hours=6)).strftime("%Y-%m-%d %H:%M")),
        ("OD100024", "北京通州转运中心", "已发出", (now - timedelta(hours=22)).strftime("%Y-%m-%d %H:%M")),
        ("OD100024", "济南历城中转站", "到达", (now - timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")),
        ("OD100024", "济南历下配送站", "派送中", (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")),
    ]

    conn.executemany(
        "INSERT INTO tracking (order_id, location, status, update_time) VALUES (?, ?, ?, ?)",
        tracking_data
    )
    conn.commit()


def seed_knowledge_base(conn):
    """插入知识库数据"""
    knowledge = [
        # 退款政策
        ("refund_policy", "退款 退货 退款政策",
         "【退款政策】未发货订单支持极速退款，预计10分钟内到账；已发货订单需物流拦截成功后退款；已签收商品支持7天无理由退货（商品需保持完好、吊牌完整）。"),
        ("refund_policy", "换货 换尺码 换颜色",
         "【换货政策】已签收商品支持7天内换货（限同款不同规格），商品需保持完好。换货运费：质量问题由店铺承担，非质量问题由买家承担。"),
        ("refund_policy", "生鲜 水果 退货",
         "【生鲜特殊政策】生鲜类商品（水果、海鲜等）不支持无理由退货。如存在坏果、变质等质量问题，请在签收后24小时内拍照联系客服处理。"),
        ("refund_policy", "数码 电子产品 退货",
         "【数码产品政策】电子产品签收后7天内如无拆封可全额退款；已拆封使用的电子产品，如无质量问题不支持退货。质量问题享受全国联保服务。"),
        ("refund_policy", "美妆 化妆品 退货",
         "【美妆产品政策】美妆产品已拆封使用不支持无理由退货。如产品存在过敏等质量问题，请提供医疗证明后联系客服申请退货退款。"),
        ("refund_policy", "超过7天 过期 售后",
         "【售后时效】签收后超过7天的非质量问题订单，不再支持退换货服务。质量问题订单可在签收后30天内申请售后。"),

        # 物流
        ("logistics", "发货时效 多久发货",
         "【发货时效】下单后24小时内发货（预售商品除外）。大促期间（双11、618等）发货时效延长至72小时。如超时未发货可申请赔付。"),
        ("logistics", "快递 顺丰 发什么快递",
         "【物流方式】普通商品默认顺丰发货，正常地区2-3天送达。偏远地区（西藏、新疆等）可能需要4-7天。生鲜类商品走冷链物流。"),
        ("logistics", "预计到货 多久到",
         "【时效预估】江浙沪次日达，华北/华南地区2-3天，西南/西北地区3-5天，偏远地区5-7天。节假日可能延迟。"),

        # 通用FAQ
        ("general_faq", "发票 开票",
         "【发票说明】本店支持开具电子发票，发货后自动发送至您的注册邮箱。如需纸质发票或增值税专用发票，请联系人工客服。"),
        ("general_faq", "真伪 验真 假货 正品",
         "【正品保障】本店所有商品均为正品行货，支持官方渠道验真。每件商品附带防伪码，可通过品牌官网/官方APP扫码验证。假一赔十。"),
        ("general_faq", "自提 上门取货 仓库地址",
         "【自提说明】抱歉，本店暂不支持自提服务。所有订单均通过快递配送。如有特殊需求请联系人工客服。"),
        ("general_faq", "比价 差价 价格保护",
         "【价格政策】本店不提供比价跨店差价补偿服务。店内价格保护：下单后7天内如遇降价，可申请差价退回。"),
        ("general_faq", "投诉 经理 领导",
         "【投诉渠道】如您对服务有任何不满，可通过以下渠道反馈：1. 在线客服→反馈投诉 2. 拨打400-888-9999 3. 发送邮件至complaint@shop.com。我们会在24小时内处理。"),
        ("general_faq", "工作时间 人工客服 上班",
         "【人工客服时间】人工客服工作时间：每天 09:00-22:00。非工作时间请留言，我们会在次日优先处理您的问题。"),

        # 商品说明
        ("product_manual", "KT9 篮球鞋 黑科技",
         "【KT9篮球鞋】搭载安踏自研氮科技中底，回弹率高达82.6%，配合碳板支撑和BOA快速系带系统。建议篮球、日常穿搭。清洁建议：湿布擦拭，不可水洗。"),
        ("product_manual", "NB574 跑鞋",
         "【NB574跑鞋】经典ENCAP中底技术，猪巴革+网布鞋面。US尺码偏大半码，建议选小半号。可机洗（冷水柔洗）。"),
        ("product_manual", "材质 面料 防火 防水",
         "【材质通用说明】纺织面料类商品采用聚酯纤维材质，不具备防火功能，请远离火源。部分商品经纳米防水处理，但不建议长时间浸泡。"),
        ("product_manual", "尺码 内长 偏大 偏小",
         "【鞋类尺码对照】38码≈24cm, 39码≈24.5cm, 40码≈25cm, 41码≈25.5cm, 42码≈26cm, 43码≈26.5cm, 44码≈27cm。不同品牌略有差异，建议参考商品详情页。"),
        ("product_manual", "洗涤 清洗 保养",
         "【通用洗涤建议】鞋类：湿布擦拭，避免暴晒。服饰：参考洗涤标签，建议冷水手洗。数码产品：干布擦拭即可。"),

        # 促销活动
        ("promotion", "优惠 活动 促销 满减 折扣 优惠券",
         "【当前活动】春季焕新季：全场满300减40，满500减80。鞋类专区买二送一运动袜。新用户首单立减15元（无门槛）。活动截止至2026年4月30日。"),
        ("promotion", "会员 VIP 积分",
         "【会员权益】VIP1：9.8折+免运费；VIP2：9.5折+优先发货+生日礼；VIP3：9折+专属客服+季度礼盒。积分规则：消费1元=1积分，100积分=1元抵扣。"),
    ]

    conn.executemany(
        "INSERT INTO knowledge_base (category, query_keywords, content) VALUES (?, ?, ?)",
        knowledge
    )
    conn.commit()


def seed_human_agents(conn):
    """插入人工客服坐席数据"""
    agents = [
        ("HA001", "小李", "ONLINE", "09:00", "18:00"),
        ("HA002", "小王", "ONLINE", "09:00", "18:00"),
        ("HA003", "小张", "BUSY", "09:00", "22:00"),
        ("HA004", "小陈", "ONLINE", "14:00", "22:00"),
        ("HA005", "小刘", "OFFLINE", "18:00", "02:00"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO human_agents (id, name, status, work_start, work_end) VALUES (?, ?, ?, ?, ?)",
        agents
    )
    conn.commit()


def init_database(db_path=None):
    """初始化数据库：建表 + 灌入种子数据"""
    if db_path is None:
        db_path = get_db_path()

    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # 检查是否已经初始化
    db_exists = os.path.exists(db_path)

    conn = sqlite3.connect(db_path)
    create_tables(conn)

    if not db_exists:
        print(f"🌱 初始化数据库: {db_path}")
        seed_users(conn)
        seed_products(conn)
        seed_orders(conn)
        seed_tracking(conn)
        seed_knowledge_base(conn)
        seed_human_agents(conn)
        print("✅ 种子数据灌入完成！")
        print(f"   - 用户: 20 条")
        print(f"   - 商品: 26 条")
        print(f"   - 订单: 25 条")
        print(f"   - 物流节点: 22 条")
        print(f"   - 知识库: 24 条")
        print(f"   - 人工客服: 5 条")
    else:
        print(f"📦 数据库已存在: {db_path}")

    conn.close()
    return db_path


if __name__ == "__main__":
    init_database()
