# -*- coding: utf-8 -*-
"""
每日 09:25:10 运行的竞价风控闸门、同板块淘汰 PK 与战报推送脚本 (auction_filter.py)
"""

import os
import sys
import logging
from typing import Dict, Any, List, Optional

try:
    import data_fetcher
except ImportError:
    data_fetcher = None

try:
    import order_calc
except ImportError:
    order_calc = None

try:
    import notifier
except ImportError:
    notifier = None

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def check_red_tide_meltdown(anchor_auction_data: List[Dict[str, Any]]) -> (bool, str):
    """
    高标风向标一票否决：
    检查最高连板阵眼及昨日断板高标 09:25 竞价跌幅，
    若出现 >= 2 只跌幅 <= -5% (或 <= -7% 核按钮)，
    立即触发【红色退潮熔断警报：今日停止全部 1进2 / 2进3 条件单挂单】
    """
    severe_drop_count = 0
    dropped_stocks = []

    for stock in anchor_auction_data:
        pct = stock.get("auction_pct", 0.0)
        code = stock.get("code", "")
        name = stock.get("name", "")
        if pct <= -5.0:
            severe_drop_count += 1
            dropped_stocks.append(f"{name}({code}) {pct:+.2f}%")

    if severe_drop_count >= 2:
        reason = f"高标风向标中有 {severe_drop_count} 只出现大幅低开/核按钮: {', '.join(dropped_stocks)}"
        return True, reason

    return False, ""


def filter_auction_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    竞价机械淘汰铁律：
    1. 剔除绿盘低开 (< 0%) 或平开无量
    2. 剔除涨幅 > +7.5% 或虚顶涨停价（标记【高危一字炸板陷阱，防破黄线天面】）
    3. 黄金竞价区间：
       - 1进2: +3.0% ~ +6.0% (昨日分歧放量板可放宽至 +2.0% ~ +5.0%)
       - 2进3: +2.0% ~ +6.0%
    4. 资金抢筹量能：竞价成交额 >= 2000 万元且占昨日全天成交额 5%–15%
    """
    passed = []
    for item in candidates:
        pct = item.get("auction_pct", 0.0)
        amount_wan = item.get("auction_amount_wan", 0.0)
        turnover_ratio = item.get("auction_turnover_ratio", 0.0)
        tag = item.get("tag", "1进2")
        is_divergence = item.get("is_divergence", False)

        if pct < 0.0:
            logger.info(f"剔除 {item.get('name')}: 绿盘低开 {pct}%")
            continue
        if pct == 0.0 and amount_wan < 1000:
            logger.info(f"剔除 {item.get('name')}: 平开无量")
            continue

        if pct > 7.5:
            logger.info(f"剔除 {item.get('name')}: 涨幅 {pct}% > 7.5% (高危一字炸板陷阱)")
            continue

        if tag == "1进2":
            min_pct = 2.0 if is_divergence else 3.0
            max_pct = 5.0 if is_divergence else 6.0
            if not (min_pct <= pct <= max_pct):
                logger.info(f"剔除 {item.get('name')}: 竞价涨幅 {pct}% 不在 1进2 黄金区间 [{min_pct}%, {max_pct}%]")
                continue
        elif tag == "2进3":
            if not (2.0 <= pct <= 6.0):
                logger.info(f"剔除 {item.get('name')}: 竞价涨幅 {pct}% 不在 2进3 黄金区间 [2.0%, 6.0%]")
                continue

        if amount_wan < 2000.0:
            logger.info(f"剔除 {item.get('name')}: 竞价成交额 {amount_wan}万 < 2000万元")
            continue
        if not (5.0 <= turnover_ratio <= 15.0):
            logger.info(f"剔除 {item.get('name')}: 竞价成交占比 {turnover_ratio:.2f}% 不在 5%-15% 区间")
            continue

        passed.append(item)

    return passed


def score_and_pk_targets(passed_candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    同主线去弱留强唯一锁定：
    按主线分组综合打分 (竞价涨幅强度, 竞价成交占比, 昨日首次封板时间, 换手健康度, 异动安全度)
    - 1进2 每主线保留前 1-2 名
    - 2进3 每主线严格只保留第 1 名
    """
    if not passed_candidates:
        return []

    for item in passed_candidates:
        score = 0.0
        score += item.get("auction_pct", 0.0) * 10
        score += item.get("auction_turnover_ratio", 0.0) * 5
        score += item.get("anomaly_score", 50) * 0.5
        score += (100 - item.get("first_limit_minute", 240)) * 0.2
        item["total_pk_score"] = round(score, 2)

    groups_1to2: Dict[str, List[Dict[str, Any]]] = {}
    groups_2to3: Dict[str, List[Dict[str, Any]]] = {}

    for item in passed_candidates:
        main_line = item.get("main_line", "其他")
        tag = item.get("tag", "1进2")
        if tag == "1进2":
            groups_1to2.setdefault(main_line, []).append(item)
        else:
            groups_2to3.setdefault(main_line, []).append(item)

    final_selected = []

    for main_line, items in groups_1to2.items():
        sorted_items = sorted(items, key=lambda x: x["total_pk_score"], reverse=True)
        final_selected.extend(sorted_items[:2])

    for main_line, items in groups_2to3.items():
        sorted_items = sorted(items, key=lambda x: x["total_pk_score"], reverse=True)
        final_selected.extend(sorted_items[:1])

    return final_selected


def run_auction_filter(
    after_hours_data: Optional[Dict[str, Any]] = None,
    total_capital: float = 1000000.0,
    is_friday: bool = False,
    market_turnover_wan: float = 140000000.0,
    webhook_notifier: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    09:25 竞价筛选全流程入口
    """
    date_str = "2026-12-01"
    if after_hours_data:
        date_str = after_hours_data.get("date", date_str)

    pool_1to2 = after_hours_data.get("pool_1to2", []) if after_hours_data else []
    pool_2to3 = after_hours_data.get("pool_2to3", []) if after_hours_data else []
    anchor_table = after_hours_data.get("anchor_table", []) if after_hours_data else []

    anchor_auction_data = []
    for a in anchor_table:
        anchor_auction_data.append({
            "code": a.get("code"),
            "name": a.get("name"),
            "auction_pct": a.get("auction_pct", -1.0),
        })

    is_melt_down, melt_reason = check_red_tide_meltdown(anchor_auction_data)

    final_targets = []
    if not is_melt_down:
        candidates = []
        for item in pool_1to2:
            c = dict(item)
            c["tag"] = "1进2"
            candidates.append(c)
        for item in pool_2to3:
            c = dict(item)
            c["tag"] = "2进3"
            candidates.append(c)

        passed = filter_auction_candidates(candidates)
        selected = score_and_pk_targets(passed)

        for item in selected:
            code = item.get("code")
            name = item.get("name")
            prev_close = item.get("close_price", 10.0)

            if order_calc:
                buy_orders = order_calc.generate_buy_conditional_orders(
                    code, name, prev_close, total_capital, is_friday, market_turnover_wan
                )
                limit_up = buy_orders.get("limit_up_price", round(prev_close * 1.10, 2))
                t1_plan = order_calc.generate_t1_sell_plans(code, name, limit_up)
            else:
                limit_up = round(prev_close * 1.10, 2)
                buy_orders = {
                    "scheme_a": {"trigger_price": limit_up, "order_price": limit_up, "shares": 1000, "note": "提示"},
                    "scheme_b": {"trigger_price": round(prev_close * 1.09, 2), "order_price": limit_up, "shares": 1000},
                }
                t1_plan = {
                    "routine_stop_loss": round(limit_up * 0.955, 2),
                    "extreme_stop_loss": round(limit_up * 0.93, 2),
                    "take_profit_active": round(limit_up * 1.05, 2),
                }

            item["order_scheme_a"] = buy_orders.get("scheme_a", {})
            item["order_scheme_b"] = buy_orders.get("scheme_b", {})
            item["t1_sell_plan"] = t1_plan
            final_targets.append(item)

    result_report = {
        "date": date_str,
        "is_melt_down": is_melt_down,
        "melt_down_reason": melt_reason,
        "final_targets": final_targets,
    }

    if webhook_notifier:
        webhook_notifier.push_auction_report(date_str, result_report)

    return result_report


if __name__ == "__main__":
    print("auction_filter 测试...")
    res = run_auction_filter()
    print("竞价风控结果:", res)
