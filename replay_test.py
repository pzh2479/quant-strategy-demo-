# -*- coding: utf-8 -*-
"""
历史日期离线演练脚本
支持输入任意历史交易日 (如 YYYYMMDD)，跑通盘后初选、情绪节点判定与异动精算全流程。
"""

import sys
import pandas as pd
from data_fetcher import DataFetcher
from market_node import evaluate_market_turnover, classify_sentiment_node
from abnormal_calc import AbnormalCalculator
from after_hours_screen import AfterHoursScreener

def run_replay(test_date="20240115"):
    """
    运行历史日复盘演练
    :param test_date: 格式 YYYYMMDD 或 YYYY-MM-DD
    """
    formatted_date = test_date.replace("-", "")
    print(f"==================================================")
    print(f" 开始历史回放演练测试 - 交易日: {formatted_date}")
    print(f"==================================================")

    fetcher = DataFetcher()

    # 1. 模拟市场总体成交额与情绪评估 (硬编码/历史拉取示例)
    turnover_eval = evaluate_market_turnover(15500.0, 14200.0)
    print(f"\n[1. 大盘成交额与水位分析]:")
    print(f" - 当日成交额: {turnover_eval['current_turnover_yi']} 亿元 ({turnover_eval['status_str']})")
    print(f" - 水位评级: {turnover_eval['level_label']}")
    print(f" - 策略建议: {turnover_eval['strategy_advice']}")

    # 2. 模拟短线情绪五步节点判定
    dummy_market_stats = {
        "limit_up_count": 45,
        "limit_down_count": 3,
        "fried_board_rate": 0.18,
        "max_height": 5,
        "prev_max_height": 4,
        "high_board_broken": False,
        "yesterday_zt_mean_pct": 1.5
    }
    sentiment_node = classify_sentiment_node(dummy_market_stats)
    print(f"\n[2. 短线情绪周期节点判定]:")
    print(f" - 当前节点: {sentiment_node['node_name']} ({sentiment_node['node_code']})")
    print(f" - 节点描述: {sentiment_node['description']}")
    print(f" - 指导动作: {sentiment_node['action']}")

    # 3. 运行盘后双轨初选
    print(f"\n[3. 执行盘后双轨初选]:")
    screener = AfterHoursScreener(target_date=formatted_date)
    screen_res = screener.run_screening()

    # 4. 示例：对筛选出的首排股票运行异动精算
    print(f"\n[4. 异动精算样例测试]:")
    abnormal_calc = AbnormalCalculator()
    sample_stock = "600001"
    
    # 构建模拟 K 线
    dates = pd.date_range(end="2024-01-15", periods=10, freq="B").strftime("%Y-%m-%d").tolist()
    stock_df = pd.DataFrame({
        "date": dates,
        "pct_chg": [1.2, 9.98, 10.01, -2.0, 9.95, 10.02, 3.1, 9.99, 10.0, 9.97],
        "close": [10.0 + i for i in range(10)]
    })
    index_df = pd.DataFrame({
        "date": dates,
        "pct_chg": [0.1, 0.5, -0.2, 0.3, 0.2, -0.1, 0.4, 0.1, -0.3, 0.2]
    })

    dev_df = abnormal_calc.calculate_deviations(stock_df, index_df)
    abnormal_status = abnormal_calc.evaluate_abnormal_status(sample_stock, dev_df)

    print(f" 股票代码: {sample_stock}")
    print(f" - 3日累计偏离值: {abnormal_status['cum_3d_dev']}%")
    print(f" - 10日累计偏离值: {abnormal_status['cum_10d_dev']}%")
    print(f" - 10日内异动触发次数: {abnormal_status['triggers_10d_count']} 次")
    print(f" - 明日安全涨幅上限: {abnormal_status['tomorrow_safe_max_pct']}%")
    print(f" - 风险预警标签: {', '.join(abnormal_status['risk_tags'])}")

    print(f"\n==================================================")
    print(f" 历史回放演练完成！")
    print(f"==================================================")

if __name__ == "__main__":
    test_date_input = sys.argv[1] if len(sys.argv) > 1 else "20240115"
    run_replay(test_date_input)
