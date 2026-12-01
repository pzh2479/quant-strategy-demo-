# -*- coding: utf-8 -*-
"""
数据拉取与缓存模块
实现盘后 akshare 数据拉取（涨停池、连板天梯、日线K线、大盘指数、龙虎榜）、
本地 SQLite/CSV 缓存与指数退避重试机制，
以及 09:25 毫秒级批量单股实时竞价拉取模块（腾讯/新浪 HTTP 批量接口，预留 pytdx/xtquant 扩展位）。
"""

import time
import sqlite3
import os
import requests
import pandas as pd
import numpy as np
import akshare as ak
from config import CACHE_DB_PATH, CACHE_DIR, MAX_RETRIES, RETRY_BACKOFF_FACTOR

# 确保缓存目录存在
os.makedirs(CACHE_DIR, exist_ok=True)

def retry_on_failure(max_retries=MAX_RETRIES, backoff_factor=RETRY_BACKOFF_FACTOR):
    """指数退避重试装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            retries = 0
            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    retries += 1
                    sleep_time = backoff_factor ** retries
                    print(f"[{func.__name__}] 调用失败 ({e}), 第 {retries}/{max_retries} 次重试，等待 {sleep_time:.2f} 秒...")
                    time.sleep(sleep_time)
            raise RuntimeError(f"[{func.__name__}] 达到最大重试次数 ({max_retries})，任务失败。")
        return wrapper
    return decorator

class DataFetcher:
    def __init__(self, db_path=CACHE_DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """初始化 SQLite 数据缓存库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_kline (
                symbol TEXT,
                date TEXT,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                amount REAL,
                pct_chg REAL,
                PRIMARY KEY (symbol, date)
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS market_index (
                symbol TEXT,
                date TEXT,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                amount REAL,
                pct_chg REAL,
                PRIMARY KEY (symbol, date)
            )
        ''')
        conn.commit()
        conn.close()

    @retry_on_failure()
    def fetch_limit_up_pool(self, date_str):
        """
        拉取指定日期的涨停池数据 (YYYYMMDD)
        """
        try:
            df = ak.stock_zt_pool_em(date=date_str)
            return df
        except Exception as e:
            print(f"获取涨停池数据失败: {e}")
            return pd.DataFrame()

    @retry_on_failure()
    def fetch_limit_up_ladder(self, date_str):
        """
        拉取连板天梯数据
        """
        try:
            df = ak.stock_zt_pool_previous_em(date=date_str)
            return df
        except Exception as e:
            print(f"获取连板天梯数据失败: {e}")
            return pd.DataFrame()

    @retry_on_failure()
    def fetch_daily_kline(self, symbol, start_date, end_date):
        """
        拉取单股日线 K 线数据（前复权），并写入本地 SQLite 缓存
        """
        conn = sqlite3.connect(self.db_path)
        query = f"SELECT * FROM daily_kline WHERE symbol='{symbol}' AND date>='{start_date}' AND date<='{end_date}'"
        cached_df = pd.read_sql_query(query, conn)
        
        if not cached_df.empty and len(cached_df) >= 20:
            conn.close()
            return cached_df

        try:
            df = ak.stock_zh_a_hist(symbol=symbol, period="daily", start_date=start_date, end_date=end_date, adjust="qfq")
            if not df.empty:
                df['symbol'] = symbol
                df.rename(columns={
                    '日期': 'date', '开盘': 'open', '最高': 'high', 
                    '最低': 'low', '收盘': 'close', '成交量': 'volume', 
                    '成交额': 'amount', '涨跌幅': 'pct_chg'
                }, inplace=True)
                
                df[['symbol', 'date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'pct_chg']].to_sql(
                    'daily_kline', conn, if_exists='append', index=False, method='multi'
                )
            conn.close()
            return df
        except Exception as e:
            conn.close()
            print(f"拉取股票 {symbol} K线失败: {e}")
            return pd.DataFrame()

    @retry_on_failure()
    def fetch_index_data(self, index_code, start_date, end_date):
        """
        拉取大盘指数数据（如 000001 上证指数、399001 深证成指）
        """
        conn = sqlite3.connect(self.db_path)
        query = f"SELECT * FROM market_index WHERE symbol='{index_code}' AND date>='{start_date}' AND date<='{end_date}'"
        cached_df = pd.read_sql_query(query, conn)
        
        if not cached_df.empty:
            conn.close()
            return cached_df

        try:
            df = ak.stock_zh_index_daily(symbol=f"sh{index_code}" if index_code.startswith("0") else f"sz{index_code}")
            if not df.empty:
                df['symbol'] = index_code
                df['date'] = df['date'].astype(str)
                df = df[(df['date'] >= start_date) & (df['date'] <= end_date)].copy()
                df.rename(columns={'change': 'pct_chg'}, inplace=True)
                df.to_sql('market_index', conn, if_exists='append', index=False, method='multi')
            conn.close()
            return df
        except Exception as e:
            conn.close()
            print(f"拉取指数 {index_code} 失败: {e}")
            return pd.DataFrame()

    @retry_on_failure()
    def fetch_dragon_tiger_list(self, date_str):
        """
        拉取指定日期的龙虎榜数据
        """
        try:
            df = ak.stock_lhb_detail_em(start_date=date_str, end_date=date_str)
            return df
        except Exception as e:
            print(f"获取龙虎榜数据失败: {e}")
            return pd.DataFrame()

class RealtimeAuctionFetcher:
    """
    09:25 毫秒级批量单股实时竞价拉取模块
    封装腾讯/新浪 HTTP 批量接口，同时预留 pytdx 或券商 xtquant/QMT 扩展接口
    """
    def __init__(self, provider="tencent"):
        self.provider = provider

    def fetch_auction_batch_http(self, stock_list):
        """
        使用 HTTP 批量接口获取 09:25 竞价数据
        :param stock_list: 股票代码列表，如 ['sh600001', 'sz000002']
        """
        if not stock_list:
            return {}
        
        formatted_codes = []
        for code in stock_list:
            if code.startswith("6") or code.startswith("9"):
                formatted_codes.append(f"sh{code}")
            elif code.startswith("0") or code.startswith("3"):
                formatted_codes.append(f"sz{code}")
            else:
                formatted_codes.append(code)
                
        url = f"http://qt.gtimg.cn/q={','.join(formatted_codes)}"
        try:
            resp = requests.get(url, timeout=2.0)
            result = {}
            if resp.status_code == 200:
                lines = resp.text.split(";")
                for line in lines:
                    if "=" in line:
                        code_part, data_part = line.split("=")
                        code = code_part.strip().replace("v_", "")
                        data = data_part.strip('"').split("~")
                        if len(data) > 30:
                            result[code] = {
                                "name": data[1],
                                "code": data[2],
                                "current_price": float(data[3]),
                                "pre_close": float(data[4]),
                                "open_price": float(data[5]),
                                "volume": float(data[6]),
                                "amount": float(data[37]) if len(data) > 37 and data[37] else 0.0,
                                "bid1_price": float(data[9]),
                                "bid1_volume": float(data[10]),
                                "ask1_price": float(data[19]),
                                "ask1_volume": float(data[20]),
                                "timestamp": time.time()
                            }
            return result
        except Exception as e:
            print(f"批量获取实时竞价 HTTP 失败: {e}")
            return {}

    def fetch_auction_pytdx_extension(self, stock_list):
        """
        预留: 通达信 PyTDX L2 / 09:25 毫秒级竞价高并发扩展位
        """
        raise NotImplementedError("PyTDX 扩展尚未连接实际行情服务器，请通过配置文件切换。")

    def fetch_auction_xtquant_extension(self, stock_list):
        """
        预留: 券商 QMT / xtquant 迅投原生行情扩展位
        """
        raise NotImplementedError("xtquant/QMT 扩展位尚未绑定终端实例。")
