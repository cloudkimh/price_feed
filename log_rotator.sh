#!/bin/bash
# 로그 파일 자동 로테이션 스크립트 (백그라운드 실행)

cd "$(dirname "$0")"

LOG_FILE="logs/price_feed.log"
MAX_LOG_SIZE=$((10 * 1024 * 1024))  # 10MB
CHECK_INTERVAL=300  # 5분마다 체크
PID_FILE="logs/log_rotator.pid"

# 이미 실행 중이면 종료
if [ -f "$PID_FILE" ]; then
  OLD_PID=$(cat "$PID_FILE")
  if ps -p "$OLD_PID" > /dev/null 2>&1; then
    echo "로그 로테이터가 이미 실행 중입니다. (PID: $OLD_PID)"
    exit 1
  fi
  rm -f "$PID_FILE"
fi

# 백그라운드로 실행
(
  LAST_CLEANUP=0
  CLEANUP_INTERVAL=86400  # 24시간마다 오래된 로그 정리
  
  while true; do
    sleep "$CHECK_INTERVAL"
    
    CURRENT_TIME=$(date +%s)
    
    # 로그 파일 크기 확인 및 로테이션
    if [ -f "$LOG_FILE" ]; then
      # 로그 파일 크기 확인 (macOS와 Linux 호환)
      LOG_SIZE=$(stat -f%z "$LOG_FILE" 2>/dev/null || stat -c%s "$LOG_FILE" 2>/dev/null || echo "0")
      
      if [ "$LOG_SIZE" -gt "$MAX_LOG_SIZE" ]; then
        # 로그 파일 로테이션
        TIMESTAMP=$(date +%Y%m%d_%H%M%S)
        ROTATED_FILE="${LOG_FILE}.${TIMESTAMP}"
        
        # 현재 로그를 타임스탬프 파일로 이동
        mv "$LOG_FILE" "$ROTATED_FILE" 2>/dev/null
        
        # 빈 로그 파일 생성
        touch "$LOG_FILE"
        
        # price_feed 프로세스가 실행 중이면 로그 파일을 다시 열도록 신호 전송 (선택사항)
        if [ -f "logs/price_feed.pid" ]; then
          MAIN_PID=$(cat "logs/price_feed.pid" 2>/dev/null)
          if ps -p "$MAIN_PID" > /dev/null 2>&1; then
            # 프로세스가 실행 중이지만, nohup으로 실행된 프로세스는 파일 디스크립터를 유지하므로
            # 로그는 계속 쌓이지만, 다음 실행 시 새 파일에 쌓이게 됩니다.
            # 완전한 해결을 위해서는 프로세스를 재시작해야 하지만,
            # 여기서는 로테이션만 수행합니다.
            echo "[$(date '+%Y-%m-%d %H:%M:%S')] 로그 로테이션 완료: $ROTATED_FILE ($((LOG_SIZE / 1024 / 1024))MB)"
          fi
        fi
      fi
    fi
    
    # 주기적으로 오래된 로그 파일 정리 (24시간마다)
    if [ $((CURRENT_TIME - LAST_CLEANUP)) -ge "$CLEANUP_INTERVAL" ]; then
      # 오래된 로그 파일 삭제 (7일 이상)
      DELETED_COUNT=$(find logs -name "price_feed.log.*" -type f -mtime +7 -delete -print 2>/dev/null | wc -l | tr -d ' ')
      if [ "$DELETED_COUNT" -gt 0 ]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] 오래된 로그 파일 $DELETED_COUNT개 삭제 완료"
      fi
      LAST_CLEANUP=$CURRENT_TIME
    fi
  done
) &

ROTATOR_PID=$!
echo $ROTATOR_PID > "$PID_FILE"
echo "✅ 로그 로테이터가 시작되었습니다. (PID: $ROTATOR_PID)"
echo "   체크 간격: ${CHECK_INTERVAL}초 (5분)"
echo "   최대 로그 크기: $((MAX_LOG_SIZE / 1024 / 1024))MB"
echo ""
echo "종료하려면: kill $ROTATOR_PID"

