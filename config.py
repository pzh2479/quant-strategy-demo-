# -*- coding: utf-8 -*-
"""
全局策略配置文件
包含资金分配、仓位控制、风险控制黑名单、异动日期校准及推送通知配置
"""

import os

# =======================
# 1. 资金与仓位管理配置
# =======================
# 总资金（单位：元 RMB）
TOTAL_CAPITAL = 1000000.0

# 单只股票仓位上限（百分比 0.0 ~ 1.0）
SINGLE_STOCK_POSITION_LIMIT = 0.20  # 20% 单票仓位上限

# 最大持仓股票只数
MAX_HOLDING_COUNT = 5

# 仓位控制与加减分系数
LOW_PRICE_SMALL_CAP_BONUS = 1.2  # 20-60亿流通市值且4-15元股价加分系数

# =======================
# 2. 标的筛选与黑名单规则
# =======================
# 流通市值上限（单位：亿元）
MAX_FLOAT_MARKET_CAP_BD = 120.0  # 120亿上限

# 优选流通市值区间（单位：亿元）
PREFERRED_FLOAT_CAP_MIN = 20.0
PREFERRED_FLOAT_CAP_MAX = 60.0

# 优选股价区间（单位：元）
PREFERRED_PRICE_MIN = 4.0
PREFERRED_PRICE_MAX = 15.0

# 板块共振门槛（同板块涨停家数 >= N）
SECTOR_RESONANCE_THRESHOLD = 3

# 自定义股票黑名单（代码列表）
BLACKLIST = [
    "600000",  # 示例：排除大盘银行等不适合短线博弈标的
    "000001",  # 示例：排除平安银行
]

# =======================
# 3. 交易所异动计算参数
# =======================
# 主板普通异动/严重异动基准指数
BENCHMARK_INDEX = {
    "SH": "000001",  # 上证指数
    "SZ": "399001",  # 深证成指
}

# 异动监管阈值配置
ABNORMAL_THRESHOLD = {
    "SINGLE_DAY_DEV": 0.08,       # 单日偏离度阈值 (8%)
    "CUMULATIVE_3D_DEV": 0.20,    # 3日偏离度阈值 (+20% 红线)
    "CUMULATIVE_10D_DEV": 1.00,   # 10日偏离度阈值 (+100%)
    "CUMULATIVE_30D_DEV": 2.00,   # 30日偏离度阈值 (+200%)
    "MAX_10D_TRIGGERS": 4,        # 10日内严重异动触发次数上限
}

# 手动校准异动公告日字典 {stock_code: [date_string]} 格式: 'YYYY-MM-DD'
MANUAL_ABNORMAL_DATES = {
    # 示例: "600001": ["2024-01-15", "2024-02-01"]
}

# =======================
# 4. 实时数据与网络请求配置
# =======================
# 盘后筛选运行时间
AFTER_HOURS_TIME = "15:30:00"

# 竞价抓取时间
MORNING_AUCTION_TIME = "09:25:00"

# 请求指数退避重试参数
MAX_RETRIES = 5
RETRY_BACKOFF_FACTOR = 1.5

# 本地 SQLite / CSV 缓存配置
CACHE_DB_PATH = os.path.join(os.path.dirname(__file__), "data_cache.db")
CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache_data")

# =======================
# 5. 消息推送配置 (Webhook)
# =======================
# 飞书 Webhook URL
FEISHU_WEBHOOK_URL = os.getenv("FEISHU_WEBHOOK_URL", "")

# 钉钉 Webhook URL
DINGTALK_WEBHOOK_URL = os.getenv("DINGTALK_WEBHOOK_URL", "")

# 企业微信 Webhook URL
WECHAT_WORK_WEBHOOK_URL = os.getenv("WECHAT_WORK_WEBHOOK_URL", "")
