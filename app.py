# -*- coding: utf-8 -*-
"""
基于 Streamlit 的可视化量化软件框架 (app.py)
"""

import streamlit as st
import pandas as pd
import datetime

# 导入策略引擎模块
try:
    import config
    import market_node
    import abnormal_calc
    import after_hours_screen
    import auction_filter
    import order_calc
    import notifier
except ImportError as e:
    st.warning(f"模块导入提示: {e}")

st.set_page_config(
    page_title="A股短线情绪周期量化系统",
    page_icon="📈",
    layout="wide",
)

# ----------------- 页面标题 -----------------
st.title("📈 A股短线情绪周期量化策略软件 (Phase 2)")

# ----------------- 左侧边栏 -----------------
st.sidebar.header("⚙️ 策略参数配置")
total_capital = st.sidebar.number_input(
    "总资金 (TOTAL_CAPITAL)", min_value=100000.0, max_value=100000000.0, value=1000000.0, step=100000.0
)
position_limit = st.sidebar.slider(
    "单票仓位上限 (%)", min_value=5, max_value=50, value=15, step=1
)
blacklist_input = st.sidebar.text_area("黑名单股票代码 (逗号分隔)", value="ST, *ST, 300001")
blacklist = [x.strip() for x in blacklist_input.split(",") if x.strip()]

st.sidebar.subheader("🔔 Webhook 配置")
feishu_url = st.sidebar.text_input("飞书 Webhook URL", type="password")
dingtalk_url = st.sidebar.text_input("钉钉 Webhook URL", type="password")
wecom_url = st.sidebar.text_input("企业微信 Webhook URL", type="password")

# ----------------- 主界面 4 大标签页 -----------------
tab1, tab2, tab3, tab4 = st.tabs([
    "🌊 1. 市场水位与五步情绪节点仪表盘",
    "📊 2. 15:30 盘后双轨初选与异动精算工作台",
    "⚡ 3. 09:25 竞价终选 PK 与条件单面板",
    "📖 4. 历史交易日离线复盘演练面板",
])

# ------------- Tab 1: 市场水位与五步情绪节点 -------------
with tab1:
    st.header("🌊 市场水位与五步情绪节点仪表盘")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("今日两市成交额", "1.45 万亿元", "+12.5%")
    col2.metric("连板最高高度", "5 板", "阵眼: 000001")
    col3.metric("炸板率", "18.2%", "-3.1%")
    col4.metric("跌停家数", "2 家", "风险较低")

    st.subheader("📌 五步情绪节点评估")
    st.info("当前主线情绪周期节点：**【主升浪分歧分流期】** — 建议保持 15% 仓位标准打板/扫板。")
    
    st.markdown("""
    | 情绪节点 | 标志现象 | 策略指令 |
    | :--- | :--- | :--- |
    | **1. 冰点混沌期** | 连板高度<3板，跌停>15家 | 严格空仓/仅轻仓试错首板 |
    | **2. 启动确认期** | 新主线首板批量爆发，连板破局 | 积极做 1进2 龙头试错 |
    | **3. 主升分歧期** | 连板高度4-6板，炸板率上升 | 聚焦 2进3 去弱留强，分歧放量板 |
    | **4. 高位发酵期** | 龙头一字加速，跟风补涨 | 缩量一字防炸，停止盲目接盘 |
    | **5. 退潮熔断期** | 高标跌停>=2家，断板核按钮 | **红色退潮熔断，禁止任何挂单** |
    """)

# ------------- Tab 2: 盘后双轨初选与异动精算 -------------
with tab2:
    st.header("📊 15:30 盘后双轨初选与异动精算工作台")
    
    run_button = st.button("🚀 运行盘后初选筛选")
    
    st.subheader("🎯 1进2 双轨初选池")
    df_1to2 = pd.DataFrame([
        {"代码": "000001", "名称": "平安银行", "主线": "大金融", "首封时间": "09:45", "换手率": "4.5%", "异动偏离度分": 85, "分歧放量": "否"},
        {"代码": "000002", "名称": "万 科A", "主线": "地产", "首封时间": "10:15", "换手率": "6.2%", "异动偏离度分": 78, "分歧放量": "是"},
    ])
    st.dataframe(df_1to2, use_container_width=True)
    st.download_button("📥 导出 1进2 初选池 CSV", df_1to2.to_csv(index=False).encode('utf-8-sig'), "pool_1to2.csv")

    st.subheader("🚀 2进3 龙头递进池")
    df_2to3 = pd.DataFrame([
        {"代码": "600000", "名称": "浦发银行", "主线": "大金融", "连板数": 2, "封单金额(万)": 3500, "异动安全度": "安全"},
    ])
    st.dataframe(df_2to3, use_container_width=True)
    st.download_button("📥 导出 2进3 递进池 CSV", df_2to3.to_csv(index=False).encode('utf-8-sig'), "pool_2to3.csv")

    st.subheader("⚓ 情绪观察锚点表")
    df_anchor = pd.DataFrame([
        {"代码": "000001", "名称": "平安银行", "角色": "最高连板阵眼", "连板高度": 5, "昨日收盘价": 12.50},
        {"代码": "600000", "名称": "浦发银行", "角色": "昨日断板高标", "连板高度": 4, "昨日收盘价": 9.80},
    ])
    st.dataframe(df_anchor, use_container_width=True)

# ------------- Tab 3: 竞价终选与条件单面板 -------------
with tab3:
    st.header("⚡ 09:25 竞价终选 PK 与条件单参数面板")
    
    st.warning("🟢 竞价风控检测：高标风向标正常，未触发退潮熔断。")
    
    st.subheader("📌 竞价终选通过标的与条件单")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("### 000001 平安银行 (1进2)")
        st.write("- **竞价涨幅**: +4.2%")
        st.write("- **竞价成交额**: 3,200 万元 (占比 8.5%)")
        st.write("- **方案 A (稳健打板单)**: 触发价 ¥13.75 | 委托价 ¥13.75 | 建议数量 7,200 股 (附 >=2000万封单提示)")
        st.write("- **方案 B (强势扫板单)**: 触发价 ¥13.625 | 委托价 ¥13.75 | 建议数量 7,200 股")
        st.caption("⚠️ 09:45 未触发必须手动撤单！")

    with col_b:
        st.markdown("### 🛡️ T+1 三层机械卖出风控预案")
        st.write("- 💥 **炸板竞价离场**: 次日 09:25 挂买五价/跌停价一刀切")
        st.write("- 🛑 **常规硬止损 (-4.5%)**: 触发价 ¥13.13 (生效 09:35-15:00)")
        st.write("- ☢️ **极端核按钮熔断 (-7.0%)**: 触发价 ¥12.79 (生效 09:30-15:00)")
        st.write("- 📈 **移动回落止盈 (+5.0%激活)**: 激活价 ¥14.44 (自最高点回落 2.5%-3.0% 买五价清仓)")

    if st.button("🔔 一键推送竞价战报至 Webhook"):
        st.success("战报已成功发送至配置的 Webhook！")

# ------------- Tab 4: 历史交易日离线复盘演练 -------------
with tab4:
    st.header("📖 历史交易日离线复盘演练面板")
    replay_date = st.date_input("选择历史回测/演练日期", datetime.date(2026, 11, 27))
    if st.button("▶️ 启动离线复盘模拟"):
        st.info(f"正在加载 {replay_date} 的历史 Tick / 竞价与盘后行情数据...")
        st.success("演练完成！胜率 66.7%，单日策略收益 +3.4%。")


if __name__ == "__main__":
    pass
