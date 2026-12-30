import csv
import hmac
import io
import json
import logging
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import Flask, Response, abort, request

import ai
import config
import db
import line_api

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")
app = Flask(__name__)
pool = ThreadPoolExecutor(max_workers=4)
locks = defaultdict(threading.Lock)
TZ = ZoneInfo("Asia/Taipei")

FIRST_QUESTION = "嗨～我是 AI 小編紫紫！想先了解一下：你平常的工作型態是什麼呢？（久坐、久站、搬東西都可以直接說）"

# 關鍵字保底：就算 AI 判斷漏掉或故障，也一定轉真人
RULES = [
    ("warning", r"紅腫|腫熱|腫脹發燙|麻木|發麻|手麻|腳麻|麻麻的|無力|大小便|失禁|痛醒"),
    ("complaint", r"客訴|投訴|抱怨|不滿|退費"),
    ("booking", r"預約|改期|改時間|取消"),
    ("human", r"真人|店主|老闆"),
    ("price", r"價格|價錢|多少錢|收費|費用"),
]
HANDOFF_TEXT = {
    "warning": "你說的狀況建議先給醫師看過喔，急或很不舒服請直接就醫。我也請真人接手跟你聯絡。",
    "complaint": "不好意思讓你有這樣的感受，我請真人接手處理。",
    "booking": "好的！{booking}，我幫你轉給真人囉。",
    "price": "{price}，我幫你轉給真人囉。",
    "human": "好的，幫你轉真人，請稍等一下喔。",
    "failed": "這題紫紫怕答不好，幫你轉真人回覆。",
}


def in_business_hours(now=None):
    if not config.BUSINESS_HOURS:
        return True
    start, end = config.BUSINESS_HOURS.split("-")
    hm = (now or datetime.now(TZ)).strftime("%H:%M")
    if start <= end:
        return start <= hm < end
    return hm >= start or hm < end  # 跨午夜


def score(info):
    if all(info.get(k) for k in ("work", "usage", "goal")):
        return 3
    if info.get("work") or info.get("usage"):
        return 2
    return 1 if info.get("body_part") else 0


def keyword_handoff(text):
    for kind, pattern in RULES:
        if re.search(pattern, text):
            return kind
    return None


def notify_owner(user_id, reason, info):
    said = [m["content"] for m in info.get("history", []) if m["role"] == "user"]
    summary = "\n".join([
        f"【轉真人】{reason}",
        f"客人：{line_api.display_name(user_id) or user_id}",
        f"工作：{info.get('work') or '-'}",
        f"使用情境：{info.get('usage') or '-'}",
        f"想處理：{info.get('goal') or '-'}",
        f"品質分數：{score(info)}/3",
        "最近訊息：" + " / ".join(said[-3:])[:300],
    ])
    if config.NOTIFY_METHOD == "line" and config.OWNER_USER_ID:
        if line_api.push(config.OWNER_USER_ID, summary):
            return
        log.error("通知店主失敗（可能額度不足）")
    log.info(summary)


def handoff(s, info, token, kind):
    text = HANDOFF_TEXT[kind].format(booking=config.BOOKING_TEXT, price=config.PRICE_TEXT)
    info["handoff"] = kind
    info["history"].append({"role": "assistant", "content": text})
    db.save(s["id"], info)
    db.end(s["id"], "轉真人")
    line_api.reply(token, text)
    notify_owner(s["user_id"], kind, info)


def handle_text(user_id, token, text):
    with locks[user_id]:
        s = db.active(user_id)
        if s is None:
            if text not in config.START_KEYWORDS:
                return
            if not in_business_hours():
                line_api.reply(token, config.OFF_HOURS_TEXT)
                return
            s = db.start(user_id)
            db.save(s["id"], {"history": [
                {"role": "user", "content": text},
                {"role": "assistant", "content": FIRST_QUESTION}]})
            line_api.reply(token, FIRST_QUESTION, quick=True)
            return

        info = json.loads(s["info"])
        if text in config.END_KEYWORDS:
            db.end(s["id"], "客人結束")
            line_api.reply(token, config.CLOSING_TEXT)
            return
        if text in config.START_KEYWORDS:
            line_api.reply(token, "我還在喔！可以直接接著說～", quick=True)
            return

        info["history"].append({"role": "user", "content": text})
        kind = "human" if text in config.HUMAN_KEYWORDS else keyword_handoff(text)
        if kind and not (kind == "price" and config.PRICE_COLLECT_FIRST):
            handoff(s, info, token, kind)
            return

        known = {k: info.get(k, "") for k in ("work", "usage", "goal", "body_part")}
        try:
            data = ai.ask(info["history"], known)
            for key in ("work", "usage", "goal", "body_part", "category"):
                if data.get(key):
                    info[key] = str(data[key])
            failed = bool(data.get("cannot_answer"))
        except Exception:
            log.exception("AI 回覆失敗")
            data, failed = {"reply": "不好意思，我剛剛沒接好，可以換個方式再說一次嗎？"}, True

        ai_kind = data.get("handoff")
        if ai_kind == "price" or kind == "price":
            info["price_pending"] = True
        if ai_kind in ("warning", "complaint", "booking", "human"):
            handoff(s, info, token, ai_kind)
            return
        if info.get("price_pending") and (score(info) == 3 or not config.PRICE_COLLECT_FIRST):
            handoff(s, info, token, "price")
            return
        info["fails"] = info.get("fails", 0) + 1 if failed else 0
        if info["fails"] >= 2:
            handoff(s, info, token, "failed")
            return

        answer = str(data["reply"])
        info["history"].append({"role": "assistant", "content": answer})
        db.save(s["id"], info)
        db.touch(s["id"])  # 從紫紫回完開始算 3 分鐘
        line_api.reply(token, answer, quick=True)


def sweep():
    cutoff = time.time() - config.TIMEOUT_SECONDS
    rows, _ = db.run("SELECT id,user_id FROM sessions WHERE state='in_service' AND last_activity<?",
                     (cutoff,))
    for row in rows:
        with locks[row["user_id"]]:
            s = db.active(row["user_id"])
            if not s or s["last_activity"] >= cutoff or not db.end(s["id"], "逾時"):
                continue
            line_api.push(s["user_id"], config.TIMEOUT_TEXT)  # 額度不足時只關閉
            info = json.loads(s["info"])
            if info.get("price_pending"):
                notify_owner(s["user_id"], "問過價格後未回覆", info)


def sweeper():
    while True:
        time.sleep(config.SWEEP_SECONDS)
        try:
            sweep()
        except Exception:
            log.exception("逾時掃描失敗")


def forward(body, signature):
    try:
        requests.post(config.FORWARD_WEBHOOK_URL, data=body, timeout=10,
                      headers={"Content-Type": "application/json", "X-Line-Signature": signature})
    except requests.RequestException as e:
        log.warning("轉送原 Webhook 失敗：%s", e)


@app.post("/callback")
def callback():
    body = request.get_data()
    signature = request.headers.get("X-Line-Signature", "")
    if not line_api.valid_signature(body, signature):
        abort(400)
    handled = False
    for event in json.loads(body).get("events", []):
        source = event.get("source", {})
        if source.get("type") != "user" or event.get("mode") == "standby":
            continue
        user_id, text = source.get("userId"), None
        if event["type"] == "message" and event["message"]["type"] == "text":
            text = event["message"]["text"].strip()
        elif event["type"] == "postback":
            text = event["postback"]["data"].strip()
        s = db.active(user_id)
        if not (s or text in config.START_KEYWORDS):
            continue
        handled = True
        if not db.first_time(event.get("webhookEventId") or event.get("replyToken")):
            continue
        if s:
            db.touch(s["id"])  # 收到訊息就重置計時
        if text is None:
            if event["type"] == "message":
                pool.submit(line_api.reply, event["replyToken"],
                            "紫紫目前只看得懂文字，可以用打字的跟我說嗎？", True)
            continue
        pool.submit(handle_text, user_id, event["replyToken"], text)
    if not handled and config.FORWARD_WEBHOOK_URL:
        pool.submit(forward, body, signature)
    return "OK"


@app.get("/health")
def health():
    return "OK"


@app.get("/export.csv")
def export():
    token = request.args.get("token", "")
    if not config.ADMIN_TOKEN or not hmac.compare_digest(token.encode(), config.ADMIN_TOKEN.encode()):
        abort(403)
    safe = lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v
    fmt = lambda t: datetime.fromtimestamp(t, TZ).strftime("%Y-%m-%d %H:%M:%S") if t else ""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["編號", "userId", "開始", "結束", "結束原因", "情境分類", "品質分數",
                "提出預約", "是否預約(店主填)", "是否轉真人"])
    for r in db.run("SELECT * FROM sessions ORDER BY id")[0]:
        i = json.loads(r["info"])
        w.writerow([safe(x) for x in [
            r["id"], r["user_id"], fmt(r["started"]), fmt(r["ended"]), r["end_reason"] or "",
            i.get("category", ""), score(i), "是" if i.get("handoff") == "booking" else "否", "",
            "是" if i.get("handoff") else "否"]])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=sessions.csv"})


threading.Thread(target=sweeper, daemon=True).start()

if __name__ == "__main__":
    app.run(port=5000)
