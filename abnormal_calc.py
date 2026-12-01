# -*- coding: utf-8 -*-
"""
沪深主板交易所异动精算模块
严格按照沪深交易所主板异动监管规则计算：
- 对比基准指数（沪市 000001 上证指数，深市 399001 深证成指）
- 单日偏离值计算
- 近 2/3 日累计偏离值及 +20% 异动红线触发与清零重置
- 近 10 日累计偏离值 +100% 监管与触发次数 (上限 4 次)
- 近 30 日累计偏离值 +200% 严重异动
- 明日安全涨幅上限 (Safe Ceiling Price/Pct) 及风险预警标签
"""

import pandas as pd
import numpy as np

class AbnormalCalculator:
    def __init__(self, manual_dates=None):
        """
        :param manual_dates: 手动校准异动公告日字典 {stock_code: ['YYYY-MM-DD']}
        """
        self.manual_dates = manual_dates or {}

    def get_benchmark_code(self, stock_code):
        """确定标的基准指数代码"""
        if str(stock_code).startswith("6"):
            return "000001"  # 上证指数
        else:
            return "399001"  # 深证成指

    def calculate_deviations(self, stock_df, index_df):
        """
        计算股票相对于基准指数的日偏离值与累计偏离值
        :param stock_df: DataFrame 包含 ['date', 'pct_chg', 'close']
        :param index_df: DataFrame 包含 ['date', 'pct_chg']
        :return: DataFrame 包含偏离值明细
        """
        merged = pd.merge(stock_df, index_df, on='date', suffixes=('_stock', '_index'))
        merged.sort_values('date', inplace=True)
        merged.reset_index(drop=True, inplace=True)

        # 单日偏离值 = 股票单日涨跌幅 - 指数单日涨跌幅
        merged['single_dev'] = merged['pct_chg_stock'] - merged['pct_chg_index']
        
        # 3日累计偏离值 (近3个交易日)
        merged['cum_3d_dev'] = merged['single_dev'].rolling(window=3, min_periods=1).sum()
        
        # 10日累计偏离值
        merged['cum_10d_dev'] = merged['single_dev'].rolling(window=10, min_periods=1).sum()

        # 30日累计偏离值
        merged['cum_30d_dev'] = merged['single_dev'].rolling(window=30, min_periods=1).sum()

        return merged

    def evaluate_abnormal_status(self, stock_code, dev_df):
        """
        判定异动状态与红线警告
        :param stock_code: 股票代码
        :param dev_df: calculate_deviations 计算后的 DataFrame
        :return: dict 包含最新异动状态、触发次数、明日安全涨幅上限
        """
        if dev_df.empty:
            return {"status": "UNKNOWN", "safe_max_pct": 10.0}

        latest = dev_df.iloc[-1]
        latest_cum_3d = latest['cum_3d_dev']
        latest_cum_10d = latest['cum_10d_dev']
        latest_cum_30d = latest['cum_30d_dev']

        # 检查 10 日内触发 +20% 异动红线的次数
        dev_3d_series = dev_df['cum_3d_dev'].tail(10)
        triggers_10d = 0
        in_trigger = False
        for val in dev_3d_series:
            if val >= 20.0:
                if not in_trigger:
                    triggers_10d += 1
                    in_trigger = True
            else:
                in_trigger = False

        # 手动校准异动日期补充
        if stock_code in self.manual_dates:
            manual_cnt = len(self.manual_dates[stock_code])
            triggers_10d = max(triggers_10d, manual_cnt)

        # 计算明日安全涨幅上限 (Safe Ceiling Price)
        # 条件 1: 3日累计偏离值不超过 +20%
        dev_2d_sum = dev_df['single_dev'].iloc[-2:].sum() if len(dev_df) >= 2 else dev_df['single_dev'].iloc[-1]
        max_single_dev_3d = 20.0 - dev_2d_sum

        # 条件 2: 10日累计偏离值不超过 +100%
        dev_9d_sum = dev_df['single_dev'].iloc[-9:].sum() if len(dev_df) >= 9 else dev_df['single_dev'].sum()
        max_single_dev_10d = 100.0 - dev_9d_sum

        safe_max_pct = min(10.0, max_single_dev_3d, max_single_dev_10d)
        safe_max_pct = max(-10.0, round(safe_max_pct, 2))

        risk_tags = []
        if latest_cum_3d >= 20.0:
            risk_tags.append("已触发3日20%普通异动")
        elif latest_cum_3d >= 16.0:
            risk_tags.append("临近3日20%异动警戒线")

        if triggers_10d >= 3:
            risk_tags.append(f"10日内已异动{triggers_10d}次(临近4次严重异动停牌)")

        if latest_cum_10d >= 80.0:
            risk_tags.append("临近10日100%严重异动")

        if latest_cum_30d >= 180.0:
            risk_tags.append("临近30日200%严重异动")

        if not risk_tags:
            risk_tags.append("异动安全区")

        return {
            "stock_code": stock_code,
            "latest_date": str(latest['date']),
            "cum_3d_dev": round(latest_cum_3d, 2),
            "cum_10d_dev": round(latest_cum_10d, 2),
            "cum_30d_dev": round(latest_cum_30d, 2),
            "triggers_10d_count": triggers_10d,
            "tomorrow_safe_max_pct": safe_max_pct,
            "risk_tags": risk_tags,
            "is_severe_warning": (triggers_10d >= 3 or latest_cum_10d >= 85.0 or latest_cum_30d >= 180.0)
        }
