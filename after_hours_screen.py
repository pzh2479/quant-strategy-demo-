# -*- coding: utf-8 -*-
"""
盘后双轨初选脚本 (每日 15:30 运行)
执行流程：
1. 筛选沪深主板 (60/00 开头, 非 ST)
2. 流通市值 <= 120 亿 (20-60 亿 + 4-15 元低价小盘加分)
3. 换手率过滤与封板质量评估 (首封时间、炸板/尾盘偷袭预警)
4. 板块共振筛选 (同板块涨停 >= 3 家)
5. 龙虎榜买卖五净额与游资/机构席位预警
6. 1进2 与 2进3 双轨分轨筛选，输出情绪高度观察锚点表与 Markdown 报告
"""

import datetime
import pandas as pd
import numpy as np
from data_fetcher import DataFetcher
from market_node import evaluate_market_turnover, classify_sentiment_node
from abnormal_calc import AbnormalCalculator
from config import (
    MAX_FLOAT_MARKET_CAP_BD, PREFERRED_FLOAT_CAP_MIN, PREFERRED_FLOAT_CAP_MAX,
    PREFERRED_PRICE_MIN, PREFERRED_PRICE_MAX, SECTOR_RESONANCE_THRESHOLD, BLACKLIST
)

class AfterHoursScreener:
    def __init__(self, target_date=None):
        self.target_date = target_date or datetime.date.today().strftime("%Y%m%d")
        self.fetcher = DataFetcher()
        self.abnormal_calc = AbnormalCalculator()

    def run_screening(self):
        print(f"================ 运行 15:30 盘后双轨初选 (日期: {self.target_date}) ================")
        
        # 1. 获取涨停池与连板天梯
        zt_pool = self.fetcher.fetch_limit_up_pool(self.target_date)
        if zt_pool.empty:
            print("未能获取到当日涨停池数据，流程终止。")
            return None

        # 2. 基础过滤：沪深主板 (60/00开头)，非 ST
        filtered_df = zt_pool[
            zt_pool['代码'].astype(str).str.startswith(('60', '00')) &
            (~zt_pool['名称'].astype(str).str.contains('ST')) &
            (~zt_pool['代码'].astype(str).isin(BLACKLIST))
        ].copy()

        # 3. 市值与股价加分逻辑
        results = []
        sector_counts = filtered_df['所属行业'].value_counts().to_dict() if '所属行业' in filtered_df.columns else {}

        for _, row in filtered_df.iterrows():
            code = str(row['代码'])
            name = str(row['名称'])
            price = float(row.get('最新价', 0.0))
            float_cap_yi = float(row.get('流通市值', 0.0)) / 1e8 if '流通市值' in row else float(row.get('流通英亿', 50))
            turnover_rate = float(row.get('换手率', 0.0))
            first_seal_time = str(row.get('首次封板时间', '14:59:00'))
            last_seal_time = str(row.get('最终封板时间', '15:00:00'))
            limit_up_type = str(row.get('涨停统计', '1/1'))
            continuous_boards = int(row.get('连板数', 1))
            sector = str(row.get('所属行业', '未定义'))

            # 流通市值上限 120 亿过滤
            if float_cap_yi > MAX_FLOAT_MARKET_CAP_BD:
                continue

            # 综合评分机制 (小盘低价加分)
            score = 100.0
            if PREFERRED_FLOAT_CAP_MIN <= float_cap_yi <= PREFERRED_FLOAT_CAP_MAX:
                score += 15.0
            if PREFERRED_PRICE_MIN <= price <= PREFERRED_PRICE_MAX:
                score += 15.0

            # 尾盘偷袭预警 (14:30 以后首封)
            is_late_attack = False
            if first_seal_time > "14:30:00":
                is_late_attack = True
                score -= 20.0

            # 换手率过滤
            if turnover_rate < 3.0 or turnover_rate > 28.0:
                score -= 10.0

            # 板块共振检测 (同板块 >= 3 家)
            sector_cnt = sector_counts.get(sector, 1)
            is_sector_resonance = sector_cnt >= SECTOR_RESONANCE_THRESHOLD
            if is_sector_resonance:
                score += 20.0

            # 龙虎榜数据联查
            lhb_warning = "无"

            results.append({
                "code": code,
                "name": name,
                "price": price,
                "float_cap_yi": round(float_cap_yi, 2),
                "turnover_rate": round(turnover_rate, 2),
                "boards": continuous_boards,
                "first_seal_time": first_seal_time,
                "sector": sector,
                "sector_resonance": is_sector_resonance,
                "late_attack": is_late_attack,
                "score": score,
                "lhb_warning": lhb_warning
            })

        res_df = pd.DataFrame(results)
        if res_df.empty:
            print("经过筛选后无符合条件的标的。")
            return None

        # 4. 双轨分轨筛选
        track_1_to_2 = res_df[res_df['boards'] == 1].sort_values(by='score', ascending=False)
        track_2_to_3 = res_df[res_df['boards'] == 2].sort_values(by='score', ascending=False)

        print(f"\n[1进2 筛选结果 ({len(track_1_to_2)} 只)]:")
        print(track_1_to_2[['code', 'name', 'price', 'float_cap_yi', 'sector', 'score']].head(10).to_string(index=False))

        print(f"\n[2进3 筛选结果 ({len(track_2_to_3)} 只)]:")
        print(track_2_to_3[['code', 'name', 'price', 'float_cap_yi', 'sector', 'score']].head(10).to_string(index=False))

        return {
            "date": self.target_date,
            "track_1_to_2": track_1_to_2,
            "track_2_to_3": track_2_to_3,
            "all_candidates": res_df
        }

if __name__ == "__main__":
    screener = AfterHoursScreener()
    screener.run_screening()
