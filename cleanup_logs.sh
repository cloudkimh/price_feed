#!/bin/bash
# 로그 파일 정리 스크립트

cd "$(dirname "$0")"

LOG_DIR="logs"
MAX_LOG_SIZE=$((10 * 1024 * 1024))  # 10MB
KEEP_DAYS=7  # 7일 이상 된 로그 파일 삭제

if [ ! -d "$LOG_DIR" ]; then
  echo "로그 디렉토리가 없습니다."
  exit 0
fi

echo "로그 파일 정리 중..."

# 현재 로그 파일 크기 확인 및 로테이션
if [ -f "$LOG_DIR/price_feed.log" ]; then
  LOG_SIZE=$(stat -f%z "$LOG_DIR/price_feed.log" 2>/dev/null || stat -c%s "$LOG_DIR/price_feed.log" 2>/dev/null || echo "0")
  
  if [ "$LOG_SIZE" -gt "$MAX_LOG_SIZE" ]; then
    echo "📦 로그 파일 로테이션: price_feed.log (크기: $((LOG_SIZE / 1024 / 1024))MB)"
    mv "$LOG_DIR/price_feed.log" "$LOG_DIR/price_feed.log.$(date +%Y%m%d_%H%M%S)"
    touch "$LOG_DIR/price_feed.log"
  fi
fi

# 오래된 로그 파일 삭제 (7일 이상)
find "$LOG_DIR" -name "price_feed.log.*" -type f -mtime +$KEEP_DAYS -delete 2>/dev/null

# 로그 파일 개수 확인
LOG_COUNT=$(find "$LOG_DIR" -name "price_feed.log*" -type f | wc -l | tr -d ' ')
TOTAL_SIZE=$(du -sh "$LOG_DIR" 2>/dev/null | cut -f1)

echo "✅ 로그 정리 완료"
echo "   로그 파일 개수: $LOG_COUNT"
echo "   총 로그 크기: $TOTAL_SIZE"

