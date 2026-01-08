#!/bin/bash
# Price Feed 종료 스크립트

cd "$(dirname "$0")"

PID_FILE="logs/price_feed.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "❌ PID 파일이 없습니다. Price Feed가 실행 중이지 않을 수 있습니다."
  exit 1
fi

PID=$(cat "$PID_FILE")

if [ -z "$PID" ]; then
  echo "❌ PID 파일이 비어있습니다."
  exit 1
fi

# 프로세스 확인
if ! ps -p "$PID" > /dev/null 2>&1; then
  echo "❌ PID $PID 프로세스가 실행 중이 아닙니다."
  rm -f "$PID_FILE"
  exit 1
fi

echo "Price Feed 종료 중... (PID: $PID)"
kill "$PID"

# 프로세스 종료 대기
for i in {1..10}; do
  if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "✅ Price Feed가 종료되었습니다."
    rm -f "$PID_FILE"
    
    # 로그 로테이터도 종료
    ROTATOR_PID_FILE="logs/log_rotator.pid"
    if [ -f "$ROTATOR_PID_FILE" ]; then
      ROTATOR_PID=$(cat "$ROTATOR_PID_FILE" 2>/dev/null)
      if [ -n "$ROTATOR_PID" ] && ps -p "$ROTATOR_PID" > /dev/null 2>&1; then
        kill "$ROTATOR_PID" 2>/dev/null
        echo "✅ 로그 로테이터도 종료되었습니다. (PID: $ROTATOR_PID)"
      fi
      rm -f "$ROTATOR_PID_FILE"
    fi
    
    exit 0
  fi
  sleep 1
done

# 강제 종료
echo "⚠️ 정상 종료 실패, 강제 종료 중..."
kill -9 "$PID" 2>/dev/null
rm -f "$PID_FILE"

# 로그 로테이터도 종료
ROTATOR_PID_FILE="logs/log_rotator.pid"
if [ -f "$ROTATOR_PID_FILE" ]; then
  ROTATOR_PID=$(cat "$ROTATOR_PID_FILE" 2>/dev/null)
  if [ -n "$ROTATOR_PID" ] && ps -p "$ROTATOR_PID" > /dev/null 2>&1; then
    kill "$ROTATOR_PID" 2>/dev/null
    echo "✅ 로그 로테이터도 종료되었습니다. (PID: $ROTATOR_PID)"
  fi
  rm -f "$ROTATOR_PID_FILE"
fi

echo "✅ Price Feed가 강제 종료되었습니다."

