# -*- coding: utf-8 -*-
"""
战报推送模块 (notifier.py)
支持飞书 (Feishu)、钉钉 (DingTalk)、企业微信 (WeCom) Webhook 消息推送
支持 Markdown / 文本格式推送盘后双轨初选报告与 09:25 竞价终选战报（含红色退潮熔断置顶警报）
具备重试机制 (Exponential Backoff) 与完整异常处理
"""

import os
import sys
import time
import json
import logging
import requests
from typing import Dict, Any, Optional, List

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class WebhookNotifier:
    """Webhook战报推送器"""

    def __init__(
        self,
        feishu_url: Optional[str] = None,
        dingtalk_url: Optional[str] = None,
        wecom_url: Optional[str] = None,
        max_retries: int = 3,
        backoff_factor: float = 1.0,
    ):
        self.feishu_url = feishu_url or os.getenv("FEISHU_WEBHOOK_URL", "")
        self.dingtalk_url = dingtalk_url or os.getenv("DINGTALK_WEBHOOK_URL", "")
        self.wecom_url = wecom_url or os.getenv("WECOM_WEBHOOK_URL", "")
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor

    def _http_post_with_retry(self, url: str, payload: Dict[str, Any]) -> bool:
        if not url:
            logger.debug("Webhook URL 未配置，跳过推送")
            return False

        headers = {"Content-Type": "application/json; charset=utf-8"}
        for attempt in range(1, self.max_retries + 1):
            try:
                response = requests.post(url, json=payload, headers=headers, timeout=10)
                if response.status_code == 200:
                    res_json = response.json()
                    if "errcode" in res_json and res_json["errcode"] != 0:
                        logger.warning(f"推送响应失败 ({url}): {res_json}")
                    elif "code" in res_json and res_json["code"] != 0:
                        logger.warning(f"推送响应失败 ({url}): {res_json}")
                    else:
                        logger.info(f"推送成功 [尝试 {attempt}/{self.max_retries}]")
                        return True
                else:
                    logger.warning(f"HTTP 请求失败 ({response.status_code}): {response.text}")
            except Exception as e:
                logger.error(f"推送异常 [尝试 {attempt}/{self.max_retries}]: {e}")

            if attempt < self.max_retries:
                sleep_time = self.backoff_factor * (2 ** (attempt - 1))
                time.sleep(sleep_time)

        logger.error(f"推送最终失败，已重试 {self.max_retries} 次: {url}")
        return False

    def send_feishu(self, title: str, content_markdown: str) -> bool:
        if not self.feishu_url:
            return False

        payload = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": "red" if ("熔断" in title or "警报" in title) else "blue",
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {"tag": "lark_md", "content": content_markdown},
                    }
                ],
            },
        }
        return self._http_post_with_retry(self.feishu_url, payload)

    def send_dingtalk(self, title: str, content_markdown: str) -> bool:
        if not self.dingtalk_url:
            return False

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": f"### {title}\n\n{content_markdown}",
            },
        }
        return self._http_post_with_retry(self.dingtalk_url, payload)

    def send_wecom(self, title: str, content_markdown: str) -> bool:
        if not self.wecom_url:
            return False

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "content": f"### {title}\n\n{content_markdown}",
            },
        }
        return self._http_post_with_retry(self.wecom_url, payload)

    def push_all(self, title: str, content_markdown: str) -> Dict[str, bool]:
        return {
            "feishu": self.send_feishu(title, content_markdown),
            "dingtalk": self.send_dingtalk(title, content_markdown),
            "wecom": self.send_wecom(title, content_markdown),
        }

    def push_after_hours_report(self, date_str: str, report_data: Dict[str, Any]) -> Dict[str, bool]:
        title = f"【盘后战报】A股短线情绪周期双轨初选 ({date_str})"
        market_stage = report_data.get("market_stage", "未知/震荡")
        node_info = report_data.get("node_info", {})
        pool_1to2 = report_data.get("pool_1to2", [])
        pool_2to3 = report_data.get("pool_2to3", [])
        anchor_table = report_data.get("anchor_table", [])

        md_lines = [
            f"**📅 交易日期**: `{date_str}`",
            f"**🌊 市场情绪阶段**: `{market_stage}`",
            f"**📊 情绪节点数据**: 连板高度 `{node_info.get('max_height', 0)}`板 | 炸板率 `{node_info.get('broken_rate', '0%')}` | 跌停数 `{node_info.get('limit_down_count', 0)}`",
            "---",
            "### 🎯 1进2 双轨初选池",
        ]

        if pool_1to2:
            for item in pool_1to2:
                md_lines.append(
                    f"- **{item.get('code')} {item.get('name')}** | 主线: `{item.get('main_line')}` | 首封: `{item.get('first_limit_time')}` | 换手: `{item.get('turnover_rate', 0)}%` | 异动分: `{item.get('anomaly_score', 0)}`"
                )
        else:
            md_lines.append("_无符合条件的 1进2 标的_")

        md_lines.append("\n### 🚀 2进3 龙头递进池")
        if pool_2to3:
            for item in pool_2to3:
                md_lines.append(
                    f"- **{item.get('code')} {item.get('name')}** | 主线: `{item.get('main_line')}` | 连板: `{item.get('height', 2)}`板 | 封单额: `{item.get('seal_amount_wan', 0)}万` | 异动安全: `{item.get('anomaly_safety', '安全')}`"
                )
        else:
            md_lines.append("_无符合条件的 2进3 标的_")

        md_lines.append("\n### ⚓ 情绪观察锚点表")
        if anchor_table:
            for item in anchor_table:
                md_lines.append(
                    f"- **{item.get('code')} {item.get('name')}** ({item.get('role', '风向标')}) | 连板: `{item.get('height')}` | 昨日收盘价: `¥{item.get('close_price')}`"
                )
        else:
            md_lines.append("_无观察锚点标的_")

        content = "\n".join(md_lines)
        return self.push_all(title, content)

    def push_auction_report(self, date_str: str, auction_data: Dict[str, Any]) -> Dict[str, bool]:
        is_melt_down = auction_data.get("is_melt_down", False)
        melt_down_reason = auction_data.get("melt_down_reason", "")

        if is_melt_down:
            title = f"🚨【红色退潮熔断警报】09:25 竞价终选战报 ({date_str})"
        else:
            title = f"⚡【竞价终选】09:25 策略挂单战报 ({date_str})"

        md_lines = [f"**📅 竞价时间**: `{date_str} 09:25:10`"]

        if is_melt_down:
            md_lines.extend(
                [
                    "### 🛑 【退潮熔断生效】",
                    f"**原因**: {melt_down_reason}",
                    "**指令**: **今日停止全部 1进2 / 2进3 买入条件单挂单！严控风险！**",
                    "---",
                ]
            )

        final_targets = auction_data.get("final_targets", [])
        md_lines.append("### 🎯 今日竞价通过标的与条件单")

        if final_targets and not is_melt_down:
            for tgt in final_targets:
                code = tgt.get("code")
                name = tgt.get("name")
                pct = tgt.get("auction_pct", 0.0)
                vol_wan = tgt.get("auction_amount_wan", 0.0)
                tag = tgt.get("tag", "1进2")
                ord_a = tgt.get("order_scheme_a", {})
                ord_b = tgt.get("order_scheme_b", {})
                t1_plan = tgt.get("t1_sell_plan", {})

                md_lines.append(f"#### 📌 [{tag}] {code} {name}")
                md_lines.append(f"- **竞价表现**: 开盘 `{pct:+.2f}%` | 竞价成交 `{vol_wan:.0f}万元`")
                md_lines.append(
                    f"- **方案A (稳健打板)**: 触发价 `¥{ord_a.get('trigger_price', 0)}` | 委托价 `¥{ord_a.get('order_price', 0)}` | 建议数量 `{ord_a.get('shares', 0)}股` | 提示: `{ord_a.get('note', '')}`"
                )
                md_lines.append(
                    f"- **方案B (强势扫板)**: 触发价 `¥{ord_b.get('trigger_price', 0)}` | 委托价 `¥{ord_b.get('order_price', 0)}` | 建议数量 `{ord_b.get('shares', 0)}股`"
                )
                md_lines.append(
                    f"- **T+1 风控预案**: 硬止损 `¥{t1_plan.get('routine_stop_loss', 0)}` (-4.5%) | 核按钮熔断 `¥{t1_plan.get('extreme_stop_loss', 0)}` (-7.0%) | 止盈激活 `¥{t1_plan.get('take_profit_active', 0)}` (+5%)"
                )
                md_lines.append("- ⚠️ **注意**: 09:45 未触发必须手动撤单！\n")
        elif is_melt_down:
            md_lines.append("_由于市场高标出现极端核按钮退潮，今日无拟挂单标的。_")
        else:
            md_lines.append("_今日无标的通过 09:25 竞价机械筛选规则。_")

        content = "\n".join(md_lines)
        return self.push_all(title, content)


if __name__ == "__main__":
    notifier = WebhookNotifier()
    print("WebhookNotifier 初始化完成。")
