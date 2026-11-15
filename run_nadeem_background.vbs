Set WshShell = CreateObject("WScript.Shell")
' Ensure no zombie node sessions are running before starting
WshShell.Run "cmd /c taskkill /F /IM node.exe >nul 2>&1", 0, True
' Start Nadeem silently in the background
WshShell.Run "python run_live.py 1", 0, False
