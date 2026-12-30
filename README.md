# 愉躍 AI 客服「紫紫」上線步驟

## 0. 先確認（很重要）
一個 LINE 頻道只能填一個 Webhook 網址。如果目前指向 n.no8.io，請先弄清楚它在做什麼。
要保留它：把原網址填到 FORWARD_WEBHOOK_URL，紫紫沒在處理的訊息會原封不動轉過去。
先記下原網址，出問題時填回去就能還原。

## 1. 放上 GitHub
建一個新的「私有」儲存庫，上傳本資料夾所有檔案（不要上傳任何金鑰）。

## 2. Render 建立 Web Service
- Build Command：pip install -r requirements.txt
- Start Command：gunicorn app:app --workers 1 --threads 4
  （workers 必須是 1，否則計時器會重複）
- 方案選付費的 Starter。免費方案閒置 15 分鐘會休眠，喚醒約 1 分鐘，逾時計時也會停。
- 加一個 Persistent Disk，Mount Path 填 /var/data，否則紀錄會在重啟後消失。

## 3. Environment 填入
- LINE_CHANNEL_SECRET：LINE Developers → Messaging API 頻道 → Basic settings
- LINE_CHANNEL_ACCESS_TOKEN：同頻道 → Messaging API 分頁
- ANTHROPIC_API_KEY：Claude API 後台申請（依用量另外計費，與 Claude 訂閱分開）
- OWNER_USER_ID：Basic settings 最下方的 Your user ID（店主需加官方帳號好友）
- ADMIN_TOKEN：自己設一組長密碼
- DB_PATH：/var/data/data.db
- FORWARD_WEBHOOK_URL：見步驟 0
- BUSINESS_HOURS：例如 10:00-21:00，不填 = 全天
- PRICE_TEXT / LOCATION_TEXT / BOOKING_TEXT：可先不填，用預設文字

## 4. LINE 設定
- Developers Console：Webhook URL 填 https://你的服務.onrender.com/callback，按 Verify，開啟 Use webhook
- 官方帳號管理後台 → 回應設定：聊天開啟、Webhook 開啟、自動回應訊息關閉
  （否則客人會同時收到「感謝您的來訊！」）
- 若有其他靠自動回應做的功能（例如生日月份回覆），關閉前請先確認
- 圖文選單「與我聯絡」要送出文字「我要聯絡」或「與我聯絡」，兩者都可以

## 5. 驗收（用自己的手機）
1. 點「與我聯絡」→ 紫紫問工作型態
2. 回答三題 → 一次只問一件
3. 按「結束對話」→ 收尾
4. 再開一次，放著不回 → 約 3～4 分鐘收尾
5. 打「想預約」「手麻」→ 轉真人，店主收到通知
6. 匯出紀錄：https://你的服務.onrender.com/export.csv?token=你的ADMIN_TOKEN

## 備註
- 轉真人後紫紫就不再出聲，直接在官方帳號聊天室回覆客人即可。
- 逾時收尾和店主通知都是 push，會算進每月訊息額度（免費 200 則）。
- 「是否預約」欄位由店主在 CSV 裡自己填。
- 本機測試：pip install pytest && python -m pytest test_app.py
