Set WshShell = CreateObject("WScript.Shell")
' Run Nadeem Master Live System (WhatsApp Live Mode) hidden in the background
WshShell.Run "python run_live.py 1", 0, False
