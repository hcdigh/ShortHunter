# -*- coding: utf-8 -*-
"""
ربات شکارچی شورت میم‌کوین‌ها - LBank (API نسخه ۳)
اجرا روی: اندروید (Termux) / ویندوز / لینوکس
فقط به بسته‌ی requests نیاز دارد (بدون ccxt و pandas)
"""
import sys, os, time, json, re, subprocess, configparser
import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

IS_WIN = sys.platform.startswith("win")
IS_TERMUX = "com.termux" in os.environ.get("PREFIX", "") or os.path.isdir("/data/data/com.termux")
if IS_WIN:
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass

HOST = "https://openapi.lbank.com"

# ======================= تنظیمات پیش‌فرض (از settings.ini خوانده می‌شود) =======================
TELEGRAM_TOKEN = ""
CHAT_ID = ""
CAPITAL = 1000.0
RISK_PCT = 1.0
LEVERAGE = 2.0
PUMP_24H_MIN = 50.0
MIN_QUOTE_VOL = 300_000.0
ALERT_SCORE = 70
TABLE_TOP = 10
TABLE_MIN_SCORE = 50
SCAN_EVERY_MIN = 15.0
ALERT_COOLDOWN_H = 6.0
SCAN_ALL = True
PROXY = ""
MT_HOST, MT_PORT, MT_SECRET, API_ID, API_HASH = "", 0, "", 0, ""
MEME_LIST = {
    "DOGE", "SHIB", "PEPE", "FLOKI", "BONK", "WIF", "BOME", "MEW", "POPCAT",
    "BRETT", "TURBO", "NEIRO", "PNUT", "MOODENG", "GOAT", "FARTCOIN", "TRUMP",
    "PENGU", "SPX", "MOG", "BABYDOGE", "DOGS", "CAT", "MEME", "PEOPLE", "ACT",
    "CHILLGUY", "WOJAK", "MYRO", "SLERF", "GIGA", "PONKE", "SUNDOG", "BAN",
}
# =============================================================================================

BASE_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.ini")
SESSION = requests.Session()
last_alert = {}


# ----------------------------- تنظیمات -----------------------------
def parse_mtproxy(link, host, port, secret):
    from urllib.parse import urlparse, parse_qs
    link = (link or "").strip()
    if link:
        q = parse_qs(urlparse(link).query)
        host = q.get("server", [host])[0]
        port = q.get("port", [port])[0]
        secret = q.get("secret", [secret])[0]
    host, port, secret = (host or "").strip(), str(port or "").strip(), (secret or "").strip()
    if not (host and port and secret):
        return "", 0, ""
    try:
        bytes.fromhex(secret)
        secret = secret.lower()
    except ValueError:
        import base64
        secret = base64.urlsafe_b64decode(secret + "=" * (-len(secret) % 4)).hex()
    return host, int(port), secret


def load_settings():
    global TELEGRAM_TOKEN, CHAT_ID, CAPITAL, RISK_PCT, LEVERAGE, PUMP_24H_MIN, MIN_QUOTE_VOL
    global ALERT_SCORE, TABLE_TOP, TABLE_MIN_SCORE, SCAN_EVERY_MIN, ALERT_COOLDOWN_H
    global SCAN_ALL, MEME_LIST, PROXY, MT_HOST, MT_PORT, MT_SECRET, API_ID, API_HASH
    cfg = configparser.ConfigParser()
    if not os.path.exists(SETTINGS_FILE):
        cfg["settings"] = {"telegram_token": "", "chat_id": "", "capital": CAPITAL, "risk_pct": RISK_PCT,
                           "leverage": LEVERAGE, "pump_24h_min": PUMP_24H_MIN, "min_quote_vol": MIN_QUOTE_VOL,
                           "alert_score": ALERT_SCORE, "table_top": TABLE_TOP, "table_min_score": TABLE_MIN_SCORE,
                           "scan_every_min": SCAN_EVERY_MIN, "alert_cooldown_h": ALERT_COOLDOWN_H,
                           "proxy": "", "scan_all": SCAN_ALL, "meme_list": ",".join(sorted(MEME_LIST))}
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            cfg.write(f)
        print("Created settings file:", SETTINGS_FILE)
    cfg.read(SETTINGS_FILE, encoding="utf-8-sig")
    s = cfg["settings"]
    TELEGRAM_TOKEN = s.get("telegram_token", "").strip()
    CHAT_ID = s.get("chat_id", "").strip()
    CAPITAL = s.getfloat("capital", fallback=CAPITAL)
    RISK_PCT = s.getfloat("risk_pct", fallback=RISK_PCT)
    LEVERAGE = s.getfloat("leverage", fallback=LEVERAGE)
    PUMP_24H_MIN = s.getfloat("pump_24h_min", fallback=PUMP_24H_MIN)
    MIN_QUOTE_VOL = s.getfloat("min_quote_vol", fallback=MIN_QUOTE_VOL)
    ALERT_SCORE = s.getint("alert_score", fallback=ALERT_SCORE)
    TABLE_TOP = s.getint("table_top", fallback=TABLE_TOP)
    TABLE_MIN_SCORE = s.getint("table_min_score", fallback=TABLE_MIN_SCORE)
    SCAN_EVERY_MIN = s.getfloat("scan_every_min", fallback=SCAN_EVERY_MIN)
    ALERT_COOLDOWN_H = s.getfloat("alert_cooldown_h", fallback=ALERT_COOLDOWN_H)
    PROXY = s.get("proxy", "").strip()
    MT_HOST, MT_PORT, MT_SECRET = parse_mtproxy(s.get("mtproxy_link", ""), s.get("mtproxy_host", ""),
                                                s.get("mtproxy_port", ""), s.get("mtproxy_secret", ""))
    API_ID = int(s.get("api_id", "").strip() or 0)
    API_HASH = s.get("api_hash", "").strip()
    SCAN_ALL = s.getboolean("scan_all", fallback=SCAN_ALL)
    ml = s.get("meme_list", "").strip()
    if ml:
        MEME_LIST = {x.strip().upper() for x in ml.split(",") if x.strip()}
    print(f"Capital: {CAPITAL:g}$ | Risk: {RISK_PCT:g}% | Leverage: {LEVERAGE:g}x Isolated")


# ----------------------------- ارسال پیام -----------------------------
def telegram_ready():
    return bool(TELEGRAM_TOKEN and CHAT_ID)


def mtproto_ready():
    return bool(MT_HOST and MT_PORT and MT_SECRET and API_ID and API_HASH)


def send_mtproto(msg):
    """ارسال به تلگرام از طریق پروکسی MTProto (با Telethon)"""
    import asyncio
    from telethon import TelegramClient, events
    from telethon.network import (ConnectionTcpMTProxyIntermediate,
                                  ConnectionTcpMTProxyRandomizedIntermediate)
    secret = MT_SECRET
    if secret.startswith("ee"):
        raise RuntimeError("FakeTLS secret (starts with 'ee') is not supported; use 'dd' or plain secret.")
    if secret.startswith("dd") and len(secret) == 34:
        conn, secret = ConnectionTcpMTProxyRandomizedIntermediate, secret[2:]
    else:
        conn = ConnectionTcpMTProxyIntermediate

    async def run():
        client = TelegramClient(os.path.join(BASE_DIR, "hunter_bot"), API_ID, API_HASH,
                                connection=conn, proxy=(MT_HOST, MT_PORT, secret))
        await client.start(bot_token=TELEGRAM_TOKEN)
        try:
            target = int(CHAT_ID) if CHAT_ID.lstrip("-").isdigit() else CHAT_ID
            try:
                await client.send_message(target, msg)
            except ValueError:
                print("Open your bot in Telegram and send /start (waiting 90 seconds)...")
                got = asyncio.Event()

                @client.on(events.NewMessage(incoming=True))
                async def _h(ev):
                    got.set()

                await asyncio.wait_for(got.wait(), 90)
                await client.send_message(target, msg)
        finally:
            await client.disconnect()

    asyncio.run(run())


def local_notify(msg):
    """نوتیفیکیشن اندروید (Termux:API) یا ویندوز (plyer)"""
    lines = msg.strip().split("\n")
    title, body = lines[0][:80], ("\n".join(lines[1:]) or lines[0])
    if IS_TERMUX:
        try:
            subprocess.run(["termux-notification", "--title", title, "--content", body[:1500],
                            "--id", str(int(time.time()) % 100000), "--priority", "high",
                            "--vibrate", "300,200,300"], timeout=10)
        except Exception as e:
            print("termux-notification failed (install the Termux:API app + 'pkg install termux-api'):", e)
    elif IS_WIN:
        try:
            from plyer import notification
            notification.notify(title=title[:63], message=body[:250], app_name="Short Hunter", timeout=15)
        except Exception as e:
            print("Windows notify error:", e)


def proxies():
    return {"http": PROXY, "https": PROXY} if PROXY else None


def send(msg, console=None):
    print(console or msg, "\n" + "-" * 40)
    if not telegram_ready():
        local_notify(msg)
        return
    try:
        if mtproto_ready():
            send_mtproto(msg)
        else:
            r = SESSION.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                             data={"chat_id": CHAT_ID, "text": msg}, timeout=15, proxies=proxies())
            if not r.ok:
                raise RuntimeError(r.text[:200])
    except Exception as e:
        print("Telegram error:", type(e).__name__, str(e)[:150])
        local_notify(msg)


# ----------------------------- API نسخه ۳ LBank -----------------------------
def api(path, body):
    headers = {"Content-Type": "application/json", "ex-timestamp": str(time.time_ns()),
               "ex-client-type": "API"}
    r = SESSION.post(HOST + path, data=json.dumps(body, separators=(",", ":")),
                     headers=headers, timeout=25, proxies=proxies())
    r.raise_for_status()
    j = r.json()
    if j.get("code") != 200:
        raise RuntimeError(f"LBank API error {j.get('code')}: {j.get('message')}")
    return j["data"]


def fnum(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def get_tickers():
    return api("/api/v3/market/tickers-full", {"category": "linear"}).get("list") or []


def get_klines(category, symbol, interval, limit=150):
    data = api("/api/v3/market/kline", {"category": category, "symbol": symbol,
                                        "interval": interval, "limit": limit})
    rows = sorted(data.get("list") or [], key=lambda r: int(r["timestamp"]))
    if len(rows) < 3:
        return None
    rows = rows[:-1]   # کندل در حال تشکیل حذف می‌شود
    return {"o": [float(r["open"]) for r in rows], "h": [float(r["high"]) for r in rows],
            "l": [float(r["low"]) for r in rows], "c": [float(r["close"]) for r in rows],
            "v": [float(r.get("qty") or 0) for r in rows]}


def spot_candidates(fsym):
    """نماد فیوچرز (مثل 1000PEPEUSDT) ← نمادهای اسپات (pepe_usdt) و ضریب قیمت"""
    base = fsym[:-4] if fsym.endswith("USDT") else fsym
    out = [(base.lower() + "_usdt", 1.0)]
    m = re.match(r"^(\d+)(.+)$", base)
    if m:
        out.append((m.group(2).lower() + "_usdt", float(m.group(1))))
    return out


def candles(fsym, tf, ref_price):
    """کندل‌ها از اسپات (دارای حجم واقعی)؛ اگر نبود از قیمت مارک فیوچرز (بدون حجم)"""
    for cand, mult in spot_candidates(fsym):
        try:
            d = get_klines("spot", cand, tf)
        except Exception:
            d = None
        time.sleep(0.12)
        if d and len(d["c"]) >= 100:
            if mult != 1.0:
                for k in "ohlc":
                    d[k] = [x * mult for x in d[k]]
                d["v"] = [x / mult for x in d["v"]]
            if ref_price and abs(d["c"][-1] / ref_price - 1) > 0.30:
                continue   # احتمالاً توکن دیگری با همین نام
            if sum(d["v"]) > 0:
                return d, True
    try:
        d = get_klines("linear", fsym, tf)
        time.sleep(0.12)
        if d and len(d["c"]) >= 100:
            return d, False
    except Exception:
        pass
    return None, False


# ----------------------------- اندیکاتورها -----------------------------
def ema(vals, n):
    k, e, out = 2.0 / (n + 1), None, []
    for x in vals:
        e = x if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


def rma(vals, n):
    a, e, out = 1.0 / n, None, []
    for x in vals:
        e = x if e is None else a * x + (1 - a) * e
        out.append(e)
    return out


def rsi(c, n=14):
    g, ls = [0.0], [0.0]
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        g.append(max(d, 0.0))
        ls.append(max(-d, 0.0))
    up, dn = rma(g, n), rma(ls, n)
    return [100 - 100 / (1 + u / (d if d else 1e-12)) for u, d in zip(up, dn)]


def macd_hist(c):
    m = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
    return [x - y for x, y in zip(m, ema(m, 9))]


def mean(x):
    return sum(x) / len(x) if x else 0.0


def tf_checks(d, has_vol):
    o, h, l, c, v = d["o"], d["h"], d["l"], d["c"], d["v"]
    r, hist, e20 = rsi(c), macd_hist(c), ema(c, 20)
    out = {
        "rsi_turn": max(r[-20:]) > 70 and r[-1] < 60 and r[-1] < r[-3],
        "ema_break": c[-1] < e20[-1] and max(c[-6:]) > min(e20[-6:]),
        "macd_down": hist[-1] < 0 and hist[-1] < hist[-2],
        "lower_high": max(h[-8:]) < max(h[-20:-8]),
        "support": min(l[-25:-3]),
        "sell_vol": False, "buy_vol_drop": False,
    }
    if has_vol:
        red = [v[i] for i in range(len(c)) if c[i] < o[i]]
        green = [v[i] for i in range(len(c)) if c[i] >= o[i]]
        out["sell_vol"] = sum(red[-10:]) > 1.5 * sum(green[-10:])
        if len(green) >= 6:
            out["buy_vol_drop"] = mean(green[-3:]) < 0.7 * mean(green[-15:-3])
    return out


# ----------------------------- ارزیابی هر ارز -----------------------------
def evaluate(t, prev):
    sym = t["s"]
    last, hi, lo = fnum(t.get("c")), fnum(t.get("h")), fnum(t.get("l"))
    pump = (hi / lo - 1) * 100
    h1, v1 = candles(sym, "1h", last)
    m15, v15 = candles(sym, "15m", last)
    if not h1 or not m15:
        return None
    has_vol = v1 and v15
    a, b = tf_checks(h1, has_vol), tf_checks(m15, has_vol)
    score, why = 0, []
    avail = 100 if has_vol else 82   # بدون حجم واقعی، معیارهای حجم حذف و امتیاز نرمال می‌شود

    def add(cond, pts, text):
        nonlocal score
        if cond:
            score += pts
            why.append(text)

    add(pump >= 150, 20, f"پامپ شدید {pump:.0f}٪ در ۲۴ ساعت")
    add(PUMP_24H_MIN <= pump < 150, 15, f"پامپ {pump:.0f}٪ در ۲۴ ساعت")
    if has_vol:
        v = h1["v"]
        add(sum(v[-24:]) > 3 * sum(v[-96:-24]) / 3, 5, "حجم غیرعادی")
    add(a["rsi_turn"], 10, "RSI یک‌ساعته از بالای ۷۰ برگشت")
    add(b["rsi_turn"], 5, "RSI پانزده‌دقیقه از بالای ۷۰ برگشت")
    add(a["ema_break"], 7, "شکست EMA20 در ۱ساعته")
    add(b["ema_break"], 5, "شکست EMA20 در ۱۵دقیقه")
    add(a["macd_down"], 5, "MACD یک‌ساعته نزولی")
    add(b["macd_down"], 3, "MACD پانزده‌دقیقه نزولی")
    add(a["sell_vol"] or b["sell_vol"], 8, "افزایش حجم فروش")
    add(a["buy_vol_drop"], 5, "کاهش حجم خرید")
    add(a["lower_high"], 7, "سقف پایین‌تر (Lower High)")
    close = last or m15["c"][-1]
    support = a["support"]
    add(close < support, 10, "شکست حمایت ۱ساعته")

    # فاندینگ و Open Interest (از خود تیکر فیوچرز)
    fr = fnum(t.get("f"))
    if fr is not None:
        add(fr > 0.0003, 5, f"فاندینگ مثبت {fr:.3%} (لانگ‌های شلوغ)")
        if fr < -0.001:
            score -= 10
            why.append(f"⚠️ فاندینگ خیلی منفی {fr:.3%}: خطر شورت‌اسکوئیز")
    oi, p = fnum(t.get("oi")), prev.get(sym)
    if oi and p and p[0] > 0:
        chg = (oi / p[0] - 1) * 100
        add(chg >= 3 and last is not None and last < p[1], 5, f"OI {chg:+.1f}٪ همزمان با افت قیمت")

    score = max(0, min(100, round(score * 100 / avail)))
    status = "احتمال ریزش" if score >= 75 else "در حال ضعف" if score >= 50 else "هنوز صعودی"
    status_en = "Likely to dump" if score >= 75 else "Weakening" if score >= 50 else "Still bullish"

    plan = None
    if close < support:
        hi15 = max(m15["h"][-4:])
        rejected = hi15 >= support * 0.995 and m15["c"][-1] < m15["o"][-1]
        entry = close if rejected else support
        sl = (hi15 if rejected else max(max(h1["h"][-3:]), support)) * 1.005
        dist = (sl - entry) / entry
        if dist > 0:
            risk_usd = CAPITAL * RISK_PCT / 100
            notional = risk_usd / dist
            plan = {"state": "✅ پولبک تأیید شد - آماده ورود" if rejected else f"⏳ منتظر پولبک به {support:.8g}",
                    "state_en": "PULLBACK CONFIRMED - ready to enter" if rejected else f"Waiting for pullback to {support:.8g}",
                    "entry": entry, "sl": sl, "dist": dist,
                    "tp1": entry * (1 - 2 * dist), "tp2": entry * (1 - 3 * dist),
                    "risk": risk_usd, "notional": notional, "margin": notional / LEVERAGE}
    return {"sym": sym, "score": score, "status": status, "status_en": status_en, "why": why,
            "price": close, "pump": pump, "plan": plan, "novol": not has_vol}


def alert(r):
    p = r["plan"]
    msg = (f"🔻 فرصت شورت | {r['sym']}\n"
           f"امتیاز: {r['score']}/100 ({r['status']})\n"
           f"قیمت: {r['price']:.8g} | پامپ ۲۴ساعته: {r['pump']:.0f}٪\n")
    con = (f"SHORT SIGNAL | {r['sym']} | score {r['score']}/100 ({r['status_en']})\n"
           f"price {r['price']:.8g} | 24h pump {r['pump']:.0f}%")
    if p:
        msg += (f"\n{p['state']}\nورود: {p['entry']:.8g}\nحد ضرر: {p['sl']:.8g} (+{p['dist']:.1%})\n"
                f"TP1 (RR 1:2): {p['tp1']:.8g}\nTP2 (RR 1:3): {p['tp2']:.8g}\n"
                f"ریسک: {p['risk']:.2f}$ | حجم: {p['notional']:.0f}$ | مارجین {LEVERAGE:g}x Isolated: {p['margin']:.0f}$\n"
                f"ورود پله‌ای: ۵۰٪ الان، ۵۰٪ روی تست دوباره مقاومت\n")
        con += (f"\n{p['state_en']}\nentry {p['entry']:.8g} | SL {p['sl']:.8g} (+{p['dist']:.1%})"
                f"\nTP1 {p['tp1']:.8g} | TP2 {p['tp2']:.8g}"
                f"\nrisk {p['risk']:.2f}$ | position {p['notional']:.0f}$ | margin {p['margin']:.0f}$")
        if p["margin"] > CAPITAL:
            msg += "⚠️ مارجین لازم از سرمایه بیشتر است؛ حد ضرر خیلی نزدیک است.\n"
    if r["novol"]:
        msg += "ℹ️ حجم واقعی در دسترس نبود؛ امتیاز بدون معیارهای حجم محاسبه شد.\n"
    msg += "\n" + "\n".join("• " + x for x in r["why"])
    send(msg, con)


def in_meme_list(sym):
    base = sym[:-4]
    return base.upper() in MEME_LIST or re.sub(r"^\d+", "", base).upper() in MEME_LIST


def scan(state):
    tickers = get_tickers()
    cands = []
    for t in tickers:
        sym = t.get("s") or ""
        if not sym.endswith("USDT") or not (SCAN_ALL or in_meme_list(sym)):
            continue
        hi, lo, turn = fnum(t.get("h")), fnum(t.get("l")), fnum(t.get("u"))
        if not hi or not lo or turn is None or turn < MIN_QUOTE_VOL:
            continue
        if (hi / lo - 1) * 100 >= PUMP_24H_MIN:
            cands.append(t)
    print(f"Futures contracts: {len(tickers)} | pumped >= {PUMP_24H_MIN:g}%: {len(cands)}")

    results = []
    for t in cands:
        try:
            r = evaluate(t, state["oi"])
        except Exception as e:
            print(t.get("s"), "error:", type(e).__name__, str(e)[:100])
            r = None
        if r:
            results.append(r)
    state["oi"] = {t["s"]: (fnum(t.get("oi")), fnum(t.get("c"))) for t in tickers
                   if t.get("s") and fnum(t.get("oi")) and fnum(t.get("c"))}

    if not results:
        print("No pumped meme coin found right now.")
        return
    results.sort(key=lambda x: x["score"], reverse=True)
    top = results[:TABLE_TOP]
    console_table = "Short ranking (score /100):\n" + "\n".join(
        f"{i}. {r['sym'][:-4]} | {r['status_en']} | {r['score']} | pump {r['pump']:.0f}%"
        for i, r in enumerate(top, 1))
    if results[0]["score"] >= TABLE_MIN_SCORE:
        table = "📊 رتبه‌بندی فرصت‌های شورت\n" + "\n".join(
            f"{i}. {r['sym'][:-4]} | {r['status']} | {r['score']}" for i, r in enumerate(top, 1))
        send(table, console_table)
    else:
        print(console_table + f"\n(no notification: best score < {TABLE_MIN_SCORE})\n" + "-" * 40)
    for r in results:
        if r["score"] >= ALERT_SCORE and time.time() - last_alert.get(r["sym"], 0) > ALERT_COOLDOWN_H * 3600:
            alert(r)
            last_alert[r["sym"]] = time.time()


def main():
    load_settings()
    if IS_TERMUX:
        try:
            subprocess.run(["termux-wake-lock"], timeout=5)
        except Exception:
            pass
    print("Alerts via:", ("Telegram (MTProto proxy)" if mtproto_ready() else "Telegram") if telegram_ready()
          else ("Android notification (Termux:API)" if IS_TERMUX else "desktop notification"))
    if PROXY:
        print("Using proxy:", PROXY)
    state = {"oi": {}}
    while True:
        print(time.strftime("%H:%M:%S"), "Scanning...")
        try:
            scan(state)
        except requests.exceptions.RequestException as e:
            print(f"Cannot reach LBank ({type(e).__name__}).\n"
                  "  -> Turn on your VPN, or set 'proxy' in settings.ini. Will retry in 1 minute.")
            time.sleep(60)
            continue
        except Exception as e:
            print("Scan error:", type(e).__name__, str(e)[:200])
        time.sleep(SCAN_EVERY_MIN * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("\nError:", e)
    if IS_WIN and sys.stdin and sys.stdin.isatty():
        input("\nPress Enter to close...")
