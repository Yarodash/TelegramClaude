@echo off
setlocal enabledelayedexpansion
set "msg=%*"
curl -s -X POST http://localhost:3847/api/v1/send_message -H "Content-Type: application/json" -d "{\"text\": \"%msg%\"}"
