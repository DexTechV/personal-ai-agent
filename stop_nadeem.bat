@echo off
echo Stopping Project Nadeem background processes...
taskkill /F /IM node.exe /FI "WINDOWTITLE eq *bridge*" 2>nul
taskkill /F /IM python.exe /FI "WINDOWTITLE eq *run_live*" 2>nul
taskkill /F /IM node.exe 2>nul
echo Project Nadeem stopped.
pause
