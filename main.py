# -*- coding: utf-8 -*-
"""Short Hunter - رابط کاربری (Kivy). تنظیمات را ذخیره و سرویس پس‌زمینه را روشن/خاموش می‌کند."""
import os, configparser
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import platform

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("ANDROID_PRIVATE", HERE)
INI = os.path.join(DATA_DIR, "settings.ini")
LOG = os.path.join(DATA_DIR, "hunter.log")
SERVICE_CLASS = "org.shorthunter.shorthunter.ServiceHunter"

FIELDS = [
    ("telegram_token", "Telegram bot token (optional)", ""),
    ("chat_id", "Telegram chat id (optional)", ""),
    ("capital", "Capital ($)", "1000"),
    ("risk_pct", "Risk per trade (%)", "1"),
    ("leverage", "Leverage (x, isolated)", "2"),
    ("pump_24h_min", "Min 24h pump (%)", "50"),
    ("min_quote_vol", "Min 24h volume ($)", "300000"),
    ("alert_score", "Signal score (0-100)", "70"),
    ("table_min_score", "Ranking notification min score", "50"),
    ("scan_every_min", "Scan every (minutes)", "15"),
    ("proxy", "HTTP/SOCKS proxy (optional)", ""),
]


def read_ini():
    cfg = configparser.ConfigParser()
    cfg.read(INI, encoding="utf-8-sig")
    if "settings" not in cfg:
        cfg["settings"] = {}
    return cfg


class HunterApp(App):
    title = "Short Hunter"

    def build(self):
        Window.softinput_mode = "below_target"
        self.running = False
        cfg = read_ini()["settings"]

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        self.status = Label(text="Stopped", size_hint_y=None, height=dp(28), bold=True)
        root.add_widget(self.status)

        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        row.add_widget(Button(text="SAVE & START", on_release=self.start))
        row.add_widget(Button(text="STOP", on_release=self.stop))
        row.add_widget(Button(text="Battery", on_release=self.open_battery, size_hint_x=0.6))
        root.add_widget(row)

        form = GridLayout(cols=1, size_hint_y=None, spacing=dp(2))
        form.bind(minimum_height=form.setter("height"))
        self.inputs = {}
        for key, label, default in FIELDS:
            lb = Label(text=label, size_hint_y=None, height=dp(22), halign="left", font_size="13sp")
            lb.bind(size=lambda i, _: setattr(i, "text_size", i.size))
            ti = TextInput(text=cfg.get(key, default), multiline=False, size_hint_y=None,
                           height=dp(40), write_tab=False)
            self.inputs[key] = ti
            form.add_widget(lb)
            form.add_widget(ti)
        sv = ScrollView(size_hint_y=0.5)
        sv.add_widget(form)
        root.add_widget(sv)

        self.log = Label(text="", size_hint_y=None, halign="left", valign="top", font_size="11sp")
        self.log.bind(width=lambda *_: setattr(self.log, "text_size", (self.log.width, None)))
        self.log.bind(texture_size=lambda *_: setattr(self.log, "height", self.log.texture_size[1]))
        lv = ScrollView(size_hint_y=0.5)
        lv.add_widget(self.log)
        self.logscroll = lv
        root.add_widget(lv)

        Clock.schedule_interval(self.refresh_log, 3)
        return root

    def on_start(self):
        if platform == "android":
            try:
                from android.permissions import request_permissions
                request_permissions(["android.permission.POST_NOTIFICATIONS"])
            except Exception as e:
                print("permission request failed:", e)

    def on_pause(self):
        return True

    def save(self):
        cfg = read_ini()
        for key, ti in self.inputs.items():
            cfg["settings"][key] = ti.text.strip()
        with open(INI, "w", encoding="utf-8") as f:
            cfg.write(f)

    def _service(self):
        from jnius import autoclass
        return autoclass(SERVICE_CLASS), autoclass("org.kivy.android.PythonActivity").mActivity

    def start(self, *_):
        self.save()
        if platform != "android":
            self.status.text = "Android only"
            return
        if self.running:
            self.stop()
            Clock.schedule_once(self.start, 2)
            return
        try:
            svc, act = self._service()
            svc.start(act, "")
            self.running = True
            self.status.text = "Running (background service)"
        except Exception as e:
            self.status.text = "Start failed: " + str(e)[:80]

    def stop(self, *_):
        try:
            svc, act = self._service()
            svc.stop(act)
        except Exception as e:
            self.status.text = "Stop failed: " + str(e)[:80]
            return
        self.running = False
        self.status.text = "Stopped"

    def open_battery(self, *_):
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Settings = autoclass("android.provider.Settings")
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            act.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        except Exception as e:
            self.status.text = "Cannot open settings: " + str(e)[:60]

    def refresh_log(self, *_):
        try:
            with open(LOG, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 5000))
                self.log.text = f.read().decode("utf-8", "replace")
            self.logscroll.scroll_y = 0
        except FileNotFoundError:
            self.log.text = "(no log yet - press SAVE & START)"
        except Exception:
            pass


if __name__ == "__main__":
    HunterApp().run()
