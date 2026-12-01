# -*- coding: utf-8 -*-
"""
券商条件单与 T+1 三层机械风控参数自动生成模块 (order_calc.py)
"""

import math
from typing import Dict, Any, Optional

try:
    import config
    TOTAL_CAPITAL_DEFAULT = getattr(config, "TOTAL_CAPITAL", 1000000.0)
except ImportError:
    TOTAL_CAPITAL_DEFAULT = 1000000.0


def calculate_limit_up_price(close_price: float, stock_code: str) -> float:
    """按 A 股标准 2 位小数四舍五入精确计算当日涨停价"""
    pct = 0.10
    if stock_code.startswith("300") or stock_code.startswith("301") or stock_code.startswith("688"):
        pct = 0.20
    elif stock_code.startswith("8") or stock_code.startswith("4"):
        pct = 0.30
    elif "ST" in stock_code:
        pct = 0.05
    limit_price = round(close_price * (1.0 + pct) + 1e-8, 2)
    return limit_price


def calculate_limit_down_price(close_price: float, stock_code: str) -> float:
    """按 A 股标准 2 位小数四舍五入精确计算当日跌停价"""
    pct = 0.10
    if stock_code.startswith("300") or stock_code.startswith("301") or stock_code.startswith("688"):
        pct = 0.20
    elif stock_code.startswith("8") or stock_code.startswith("4"):
        pct = 0.30
    elif "ST" in stock_code:
        pct = 0.05
    limit_price = round(close_price * (1.0 - pct) + 1e-8, 2)
    return limit_price


def get_position_ratio(
    is_friday: bool = False,
    market_turnover_wan: float = 140000000.0,
    base_ratio: float = 0.15,
) -> float:
    """
    计算当前仓位档位:
    默认单票 10%-20% (base_ratio=0.15)
    周五或昨日两市成交额 < 1.3万亿 (130000000 万) 时自动减半
    """
    ratio = base_ratio
    if is_friday or (market_turnover_wan < 130000000.0 and market_turnover_wan > 0):
        ratio = ratio * 0.5
    return ratio


def calculate_buy_shares(
    total_capital: float,
    buy_price: float,
    position_ratio: float,
    max_loss_ratio: float = 0.01,
    routine_stop_loss_pct: float = 0.045,
) -> int:
    """
    按 100 股整数倍向下取整计算可买股数，
    并校验保证单笔常规止损额 <= 总资金的 1%
    """
    if buy_price <= 0:
        return 0

    target_amount = total_capital * position_ratio
    max_shares_by_risk = (total_capital * max_loss_ratio) / (buy_price * routine_stop_loss_pct)
    
    shares = min(target_amount / buy_price, max_shares_by_risk)
    shares_100 = math.floor(shares / 100.0) * 100
    return max(0, int(shares_100))


def generate_buy_conditional_orders(
    stock_code: str,
    stock_name: str,
    prev_close: float,
    total_capital: float = TOTAL_CAPITAL_DEFAULT,
    is_friday: bool = False,
    market_turnover_wan: float = 140000000.0,
    base_position_ratio: float = 0.15,
) -> Dict[str, Any]:
    """
    生成 09:30-09:45 买入条件单参数
    - 方案 A (稳健打板单)
    - 方案 B (强势扫板单)
    """
    limit_up = calculate_limit_up_price(prev_close, stock_code)
    pos_ratio = get_position_ratio(is_friday, market_turnover_wan, base_position_ratio)
    shares = calculate_buy_shares(total_capital, limit_up, pos_ratio)

    scheme_b_trigger = min(round(prev_close * 1.09, 2), limit_up)

    order_a = {
        "name": "方案A (稳健打板单)",
        "trigger_price": limit_up,
        "order_price": limit_up,
        "shares": shares,
        "valid_time": "09:30-09:45",
        "note": "附封单 >= 2000 万元提示；09:45 未触发必须手动撤单",
    }

    order_b = {
        "name": "方案B (强势扫板单)",
        "trigger_price": scheme_b_trigger,
        "order_price": limit_up,
        "shares": shares,
        "valid_time": "09:30-09:45",
        "note": "09:45 未触发必须手动撤单",
    }

    return {
        "code": stock_code,
        "name": stock_name,
        "limit_up_price": limit_up,
        "position_ratio": pos_ratio,
        "calculated_shares": shares,
        "scheme_a": order_a,
        "scheme_b": order_b,
    }


def generate_t1_sell_plans(
    stock_code: str,
    stock_name: str,
    buy_cost: float,
) -> Dict[str, Any]:
    """
    生成 T+1 三层机械卖出条件单预案（按涨停价买入成本预演）
    1. T 日炸板次日 09:25 竞价挂买五价/跌停价一刀切离场
    2. 常规硬止损单 (买入成本 * 0.955, 生效 09:35-15:00, 委托买五价/跌停价)
    3. 极端核按钮熔断单 (买入成本 * 0.93, 生效 09:30-15:00, 委托跌停价)
    4. 移动回落止盈单 (激活阈值 = 当日涨停收盘价 * 1.05, 从日内最高价回落 2.5%-3.0% 以买五价清仓)
    """
    routine_stop = round(buy_cost * 0.955, 2)
    extreme_stop = round(buy_cost * 0.93, 2)
    take_profit_active = round(buy_cost * 1.05, 2)

    return {
        "code": stock_code,
        "name": stock_name,
        "buy_cost": buy_cost,
        "auction_exit": {
            "name": "T日炸板次日竞价一刀切离场",
            "time": "09:25",
            "order_price": "买五价 / 跌停价",
            "desc": "若 T 日买入后炸板未封回，次日 09:25 竞价直接挂买五价/跌停价清仓",
        },
        "routine_stop_loss": {
            "name": "常规硬止损单",
            "trigger_price": routine_stop,
            "pct": "-4.5%",
            "valid_time": "09:35-15:00",
            "order_price": "买五价 / 跌停价",
        },
        "extreme_stop_loss": {
            "name": "极端核按钮熔断单",
            "trigger_price": extreme_stop,
            "pct": "-7.0%",
            "valid_time": "09:30-15:00",
            "order_price": "跌停价",
        },
        "trailing_stop_profit": {
            "name": "移动回落止盈单",
            "activation_price": take_profit_active,
            "activation_pct": "+5.0%",
            "pullback_ratio": "2.5% - 3.0%",
            "order_price": "买五价",
            "desc": "日内最高价超过激活价后，自最高点回落 2.5%-3.0% 自动触发买五价清仓",
        },
    }


if __name__ == "__main__":
    print("order_calc 测试:")
    res_buy = generate_buy_conditional_orders("000001", "平安银行", 10.0)
    print("买入条件单:", res_buy)
    res_sell = generate_t1_sell_plans("000001", "平安银行", 11.0)
    print("T+1 卖出预案:", res_sell)
