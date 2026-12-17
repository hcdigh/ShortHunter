[app]
title = Short Hunter
package.name = shorthunter
package.domain = org.shorthunter
source.dir = .
source.include_exts = py,ini
version = 1.0
requirements = python3,kivy==2.3.0,requests,plyer
orientation = portrait
fullscreen = 0

# Background scanner service
services = hunter:service.py:foreground

android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS,WAKE_LOCK
android.api = 33
android.minapi = 24
android.ndk = 25b
android.build_tools_version = 35.0.0
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
