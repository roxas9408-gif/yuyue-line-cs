import base64, hashlib, hmac, json, os, tempfile
os.environ.update(LINE_CHANNEL_SECRET="s", DB_PATH=tempfile.mktemp(), ADMIN_TOKEN="t", OWNER_USER_ID="Uowner")
import ai, app, config, db, line_api

sent, pushed = [], []
line_api.reply = lambda tok, text, quick=False: sent.append((text, quick))
line_api.push = lambda to, text: pushed.append((to, text)) or True
line_api.display_name = lambda u: "測試客人"
full = dict(reply="收到", work="久坐", usage="打電腦", goal="肩膀", body_part="肩", category="久坐辦公", handoff="none")
ai.ask = lambda h, k: full

def say(text, user="U1"):
    app.handle_text(user, "tok", text)

def test_flow_and_end():
    say("我要聯絡"); assert sent[-1][1] and "工作型態" in sent[-1][0]
    say("我坐辦公室"); assert sent[-1] == ("收到", True)
    say("結束對話"); assert db.active("U1") is None

def test_handoffs():
    for text in ("我想預約", "最近手麻", "轉真人"):
        say("與我聯絡"); say(text)
        assert db.active("U1") is None and pushed[-1][0] == "Uowner"

def test_price_after_three():
    say("我要聯絡"); say("多少錢")
    assert db.active("U1") is None and "真人" in sent[-1][0]

def test_two_failures():
    def boom(h, k): raise RuntimeError
    ai.ask = boom
    say("我要聯絡"); say("a"); assert db.active("U1"); say("b"); assert db.active("U1") is None
    ai.ask = lambda h, k: full

def test_timeout():
    say("我要聯絡", "U2"); db.run("UPDATE sessions SET last_activity=0 WHERE user_id='U2'")
    app.sweep()
    assert db.active("U2") is None and pushed[-1] == ("U2", config.TIMEOUT_TEXT)

def test_off_hours():
    config.BUSINESS_HOURS = "00:00-00:00"
    app.in_business_hours = lambda now=None: False
    say("我要聯絡", "U3"); assert db.active("U3") is None and sent[-1][0] == config.OFF_HOURS_TEXT

def test_signature_and_export():
    c = app.app.test_client()
    body = json.dumps({"events": []}).encode()
    sig = base64.b64encode(hmac.new(b"s", body, hashlib.sha256).digest()).decode()
    assert c.post("/callback", data=body, headers={"X-Line-Signature": sig}).status_code == 200
    assert c.post("/callback", data=body, headers={"X-Line-Signature": "x"}).status_code == 400
    assert c.get("/export.csv?token=t").status_code == 200
    assert c.get("/export.csv").status_code == 403
