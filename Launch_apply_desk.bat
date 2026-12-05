@echo off
set "DESK=%~dp0assets\apply_desk"
wt -w 0 new-tab --title "Apply desk" -d "%DESK%" powershell -NoExit -Command "claude"
