# -*- coding: utf-8 -*-
"""
市场情绪周期与成交额水位线判定模块
提供沪深两市成交额水位评级（放量/缩量精算）及短线情绪五步节点自动识别逻辑。
"""

import pandas as pd
import numpy as np

def evaluate_market_turnover(current_turnover_yi, prev_turnover_yi):
    """
    沪深两市成交额水位线评级
    :param current_turnover_yi: 当日成交额（亿元）
    :param prev_turnover_yi: 前一交易日成交额（亿元）
    :return: dict 包含评级等级、放量/缩量金额（亿元）、放量/缩量比例
    """
    diff_yi = current_turnover_yi - prev_turnover_yi
    pct_change = (diff_yi / prev_turnover_yi * 100) if prev_turnover_yi > 0 else 0.0
    
    if current_turnover_yi < 13000.0:
        level_label = "地量水域 (存量/缩量极度低迷 <1.3万亿)"
        strategy_advice = "控制仓位，防守为主，严控防守线"
    elif 13000.0 <= current_turnover_yi < 15000.0:
        level_label = "中度水域 (存量博弈 1.3-1.5万亿)"
        strategy_advice = "聚焦主线前排龙头，切忌盲目拓展跟风"
    elif 15000.0 <= current_turnover_yi < 18000.0:
        level_label = "活跃水域 (温和增量 1.5-1.8万亿)"
        strategy_advice = "情绪轮动顺畅，可适当提高仓位积极参与"
    else:
        if current_turnover_yi >= 20000.0:
            level_label = "超强水域 (全面爆发 >=2.0万亿)"
        else:
            level_label = "高能水域 (强增量 1.8-2.0万亿)"
        strategy_advice = "市场容错率极高，主线抱团与分歧低吸并行"

    status_str = f"放量 {abs(diff_yi):.2f} 亿元 (+{pct_change:.2f}%)" if diff_yi >= 0 else f"缩量 {abs(diff_yi):.2f} 亿元 ({pct_change:.2f}%)"

    return {
        "current_turnover_yi": round(current_turnover_yi, 2),
        "prev_turnover_yi": round(prev_turnover_yi, 2),
        "diff_yi": round(diff_yi, 2),
        "status_str": status_str,
        "level_label": level_label,
        "strategy_advice": strategy_advice
    }


def classify_sentiment_node(market_stats):
    """
    短线情绪周期五步节点自动判定模块
    :param market_stats: dict 包含以下指标:
        - limit_up_count: 涨停家数
        - limit_down_count: 跌停家数
        - fried_board_rate: 炸板率 (0.0~1.0)
        - max_height: 空间板最高连板高度
        - prev_max_height: 前一日空间板高度
        - high_board_broken: 高位板是否大幅杀跌/开闸炸板 (True/False)
        - yesterday_zt_mean_pct: 昨日涨停今日平均表现(%)
    :return: dict 判定节点名称、置信度及操作指令
    """
    zt_cnt = market_stats.get("limit_up_count", 0)
    dt_cnt = market_stats.get("limit_down_count", 0)
    fried_rate = market_stats.get("fried_board_rate", 0.0)
    height = market_stats.get("max_height", 0)
    prev_height = market_stats.get("prev_max_height", 0)
    high_broken = market_stats.get("high_board_broken", False)
    yest_zt_perf = market_stats.get("yesterday_zt_mean_pct", 0.0)

    # 1. 退潮通杀节点 (Receding Tide Selloff)
    if dt_cnt >= 15 or (high_broken and dt_cnt > 8) or (yest_zt_perf < -2.0 and dt_cnt >= 10):
        node_name = "退潮通杀节点"
        node_code = "NODE_RECEDING_TIDE"
        description = "高位股连续跌停跳水，防守杀跌情绪蔓延，极易核按钮"
        action = "空仓观望/严禁接盘中高位位板"

    # 2. 冰点破冰节点 (Ice Breaking Node)
    elif (zt_cnt < 25 and dt_cnt <= 5 and fried_rate < 0.25) or (prev_height <= 3 and height >= 3 and zt_cnt > 20 and yest_zt_perf > 0.5):
        node_name = "冰点破冰节点"
        node_code = "NODE_ICE_BREAKING"
        description = "恐慌情绪释放完毕，地量冰点后试错资金打造新龙头破冰"
        action = "试错新主线首板/试错1进2试错仓"

    # 3. 一致高潮节点 (Consensus Climax Node)
    elif zt_cnt >= 60 and dt_cnt <= 2 and fried_rate < 0.15 and yest_zt_perf > 3.0:
        node_name = "一致高潮节点"
        node_code = "NODE_CONSENSUS_CLIMAX"
        description = "情绪全面高潮，板块批量涨停，跟风股无脑推高"
        action = "不盲目追高，警惕次日开盘分歧兑现，只持不加"

    # 4. 高位首分歧节点 (High Level First Divergence Node)
    elif height >= 4 and (fried_rate >= 0.30 or high_broken) and dt_cnt < 10:
        node_name = "高位首分歧节点"
        node_code = "NODE_HIGH_FIRST_DIVERGENCE"
        description = "空间板或主线板块首次大面积分歧炸板，筹码松动"
        action = "关注核心龙头回踩低吸机会，淘汰杂毛跟风"

    # 5. 分歧转一致节点 (Divergence to Consensus Node)
    elif fried_rate < 0.22 and yest_zt_perf > 1.0 and zt_cnt >= 35:
        node_name = "分歧转一致节点"
        node_code = "NODE_DIVERGENCE_TO_CONSENSUS"
        description = "前日分歧后龙头快速强转弱或放量回封，资金重新形成合力"
        action = "重仓主线换手龙头/加仓确认板"

    else:
        node_name = "震荡轮动节点"
        node_code = "NODE_OSCILLATION"
        description = "情绪处于中间震荡过渡状态，主线不突出"
        action = "轻仓参与高性价比打板或低吸"

    return {
        "node_name": node_name,
        "node_code": node_code,
        "description": description,
        "action": action,
        "metrics": {
            "limit_up_count": zt_cnt,
            "limit_down_count": dt_cnt,
            "fried_board_rate": round(fried_rate, 4),
            "max_height": height
        }
    }
