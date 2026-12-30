"""所有設定。金鑰只從環境變數讀取。"""
import os

def env(name, default=""):
    return os.environ.get(name, "").strip() or default

CHANNEL_SECRET = env("LINE_CHANNEL_SECRET")
CHANNEL_TOKEN = env("LINE_CHANNEL_ACCESS_TOKEN")
AI_API_KEY = env("ANTHROPIC_API_KEY")
AI_MODEL = env("AI_MODEL", "claude-haiku-5-5")

OWNER_USER_ID = env("OWNER_USER_ID")            # 店主的 userId（U 開頭）
NOTIFY_METHOD = env("NOTIFY_METHOD", "line")    # line 或 log
ADMIN_TOKEN = env("ADMIN_TOKEN")                # 匯出 CSV 用的密碼
FORWARD_WEBHOOK_URL = env("FORWARD_WEBHOOK_URL")  # 原本的 Webhook，沒處理的事件轉過去

BUSINESS_HOURS = env("BUSINESS_HOURS")          # 例 "10:00-21:00"，空白 = 不限
TIMEOUT_SECONDS = int(env("TIMEOUT_SECONDS", "180"))
SWEEP_SECONDS = int(env("SWEEP_SECONDS", "60"))
DB_PATH = env("DB_PATH", "data.db")

PRICE_COLLECT_FIRST = env("PRICE_COLLECT_FIRST", "1") == "1"  # 問價先收三件事再轉真人
PRICE_TEXT = env("PRICE_TEXT", "價格會依處理時間和方向不同，由真人幫你確認")
LOCATION_TEXT = env("LOCATION_TEXT", "地點由真人回覆你")
BOOKING_TEXT = env("BOOKING_TEXT", "預約時段由真人幫你確認")
CLOSING_TEXT = env("CLOSING_TEXT", "紫紫先下線囉～需要時再點「與我聯絡」找我！")
TIMEOUT_TEXT = env("TIMEOUT_TEXT", "紫紫先不打擾你～想繼續聊，再點一次「與我聯絡」就可以了！")
OFF_HOURS_TEXT = env("OFF_HOURS_TEXT", "現在不是客服時間，訊息我們看到後會回覆你喔！")

START_KEYWORDS = {"我要聯絡", "與我聯絡"}
END_KEYWORDS = {"結束", "結束對話"}
HUMAN_KEYWORDS = {"轉真人", "真人"}
