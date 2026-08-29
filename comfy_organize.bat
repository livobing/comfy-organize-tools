@echo off
rem ComfyUI output organizer - one-click archive, log appended to organize.log
rem Adjust the two paths below to your Python and script location
rem Python needs Pillow: pip install Pillow
"python" "comfy_organize.py" --execute >> organize.log 2>&1
