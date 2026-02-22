#!/bin/bash
# Price Feed 실행 스크립트 (nohup)

cd "$(dirname "$0")"

# 로그 디렉토리 생성
mkdir -p logs

# 가상환경 확인 및 Python 경로 설정
# nohup에서는 source activate 대신 직접 Python 경로 사용 (더 안정적)
PYTHON_CMD="python"

if [ -f "venv/bin/python" ]; then
  PYTHON_CMD="venv/bin/python"
  echo "✅ 가상환경 사용: venv/bin/python"
elif [ -f "env/bin/python" ]; then
  PYTHON_CMD="env/bin/python"
  echo "✅ 가상환경 사용: env/bin/python"
elif [ -f ".venv/bin/python" ]; then
  PYTHON_CMD=".venv/bin/python"
  echo "✅ 가상환경 사용: .venv/bin/python"
else
  # 가상환경이 없으면 시스템 Python 사용
  PYTHON_CMD="python"
  echo "⚠️ 가상환경을 찾을 수 없습니다. 시스템 Python을 사용합니다."
  echo "   가상환경이 있다면 venv/, env/, .venv/ 중 하나의 이름으로 만들어주세요."
fi

# 로그 파일 크기 제한 (10MB 초과 시 로테이션)
LOG_FILE="logs/price_feed.log"
if [ -f "$LOG_FILE" ]; then
  LOG_SIZE=$(stat -f%z "$LOG_FILE" 2>/dev/null || stat -c%s "$LOG_FILE" 2>/dev/null || echo "0")
  MAX_LOG_SIZE=$((10 * 1024 * 1024))  # 10MB
  
  if [ "$LOG_SIZE" -gt "$MAX_LOG_SIZE" ]; then
    echo "📦 로그 파일이 10MB를 초과했습니다. 로테이션 중..."
    mv "$LOG_FILE" "${LOG_FILE}.old"
    touch "$LOG_FILE"
  fi
fi

# 거래소 설정 (EXCHANGES 환경변수가 없으면 기본값 사용)
export EXCHANGES="${EXCHANGES:-bingx,gateio}"

# Price Feed 실행
echo "Price Feed 실행 중... (거래소: $EXCHANGES)"
nohup $PYTHON_CMD main.py >> "$LOG_FILE" 2>&1 &
echo $! > logs/price_feed.pid

# 로그 로테이터 시작
if [ -f "log_rotator.sh" ]; then
  bash log_rotator.sh > /dev/null 2>&1
fi

echo ""
echo "✅ Price Feed가 백그라운드에서 실행되었습니다."
echo "   PID: $(cat logs/price_feed.pid)"
echo "   Python: $PYTHON_CMD"
echo "   로그: logs/price_feed.log"
echo ""
echo "실행 상태 확인: ./status_price_feed.sh"
echo "실시간 로그: tail -f logs/price_feed.log"
echo "종료: ./stop_price_feed.sh"

