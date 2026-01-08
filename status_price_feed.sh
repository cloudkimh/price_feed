#!/bin/bash
# Price Feed 상태 확인 스크립트

cd "$(dirname "$0")"

PID_FILE="logs/price_feed.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "❌ Price Feed가 실행 중이 아닙니다. (PID 파일 없음)"
  exit 1
fi

PID=$(cat "$PID_FILE")

if [ -z "$PID" ]; then
  echo "❌ PID 파일이 비어있습니다."
  exit 1
fi

# 프로세스 확인
if ps -p "$PID" > /dev/null 2>&1; then
  echo "✅ Price Feed가 실행 중입니다. (PID: $PID)"
  echo ""
  echo "프로세스 정보:"
  ps -p "$PID" -o pid,ppid,user,start,time,command
  echo ""
  echo "최근 로그 (마지막 20줄):"
  echo "---"
  tail -n 20 logs/price_feed.log 2>/dev/null || echo "로그 파일이 없습니다."
else
  echo "❌ PID $PID 프로세스가 실행 중이 아닙니다."
  rm -f "$PID_FILE"
  exit 1
fi

