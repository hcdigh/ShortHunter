# -*- coding: utf-8 -*-
"""سرویس پس‌زمینه‌ی اندروید: اسکنر را اجرا می‌کند و سیگنال‌ها را نوتیفیکیشن می‌دهد"""
import os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("ANDROID_PRIVATE", HERE)
LOG = os.path.join(DATA_DIR, "hunter.log")

try:
    if os.path.exists(LOG) and os.path.getsize(LOG) > 300_000:
        os.replace(LOG, LOG + ".old")
except Exception:
    pass
sys.stdout = sys.stderr = open(LOG, "a", buffering=1, encoding="utf-8")
sys.path.insert(0, HERE)

print("\n===== service started", time.strftime("%Y-%m-%d %H:%M:%S"), "=====")

# جلوگیری از خواب CPU
try:
    from jnius import autoclass
    PythonService = autoclass("org.kivy.android.PythonService")
    Context = autoclass("android.content.Context")
    pm = PythonService.mService.getSystemService(Context.POWER_SERVICE)
    wl = pm.newWakeLock(1, "shorthunter:scan")   # PARTIAL_WAKE_LOCK
    wl.acquire()
    print("wake lock acquired")
except Exception as e:
    print("wake lock not available:", e)

import short_hunter_v3 as core

core.IS_TERMUX = False
core.BASE_DIR = DATA_DIR
core.SETTINGS_FILE = os.path.join(DATA_DIR, "settings.ini")


def android_notify(msg):
    lines = msg.strip().split("\n")
    title, body = lines[0][:80], ("\n".join(lines[1:]) or lines[0])
    # اول نوتیفیکیشن بومی اندروید (داخل سرویس مطمئن‌تر است)، اگر نشد plyer
    try:
        from jnius import autoclass, cast
        ctx = autoclass("org.kivy.android.PythonService").mService
        NM = autoclass("android.app.NotificationManager")
        Channel = autoclass("android.app.NotificationChannel")
        Builder = autoclass("android.app.Notification$Builder")
        String = autoclass("java.lang.String")
        cs = lambda s: cast("java.lang.CharSequence", String(s))
        nm = ctx.getSystemService(autoclass("android.content.Context").NOTIFICATION_SERVICE)
        nm.createNotificationChannel(Channel("hunter_alerts", cs("Short signals"), NM.IMPORTANCE_HIGH))
        b = Builder(ctx, "hunter_alerts")
        b.setSmallIcon(ctx.getApplicationInfo().icon)
        b.setContentTitle(cs(title))
        b.setContentText(cs(body.split("\n")[0][:120]))
        b.setStyle(autoclass("android.app.Notification$BigTextStyle")().bigText(cs(body[:1500])))
        b.setAutoCancel(True)
        nm.notify(int(time.time()) % 100000, b.build())
        return
    except Exception as e:
        print("native notification failed, trying plyer:", type(e).__name__, str(e)[:120])
    try:
        from plyer import notification
        notification.notify(title=title, message=body[:500], app_name="Short Hunter", timeout=10)
    except Exception as e:
        print("notification failed:", type(e).__name__, e)


core.local_notify = android_notify

while True:
    try:
        core.main()
    except Exception:
        traceback.print_exc()
    print("restarting scanner in 30 seconds...")
    time.sleep(30)
