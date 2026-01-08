#!/bin/bash
# 로그 정리 cron 작업 설정 스크립트

cd "$(dirname "$0")"

SCRIPT_DIR=$(pwd)
CLEANUP_SCRIPT="$SCRIPT_DIR/cleanup_logs.sh"
CRON_JOB="0 2 * * * cd $SCRIPT_DIR && $CLEANUP_SCRIPT >> logs/cleanup.log 2>&1"

echo "로그 정리 cron 작업 설정"
echo "=========================="
echo ""
echo "스크립트 경로: $CLEANUP_SCRIPT"
echo "실행 시간: 매일 새벽 2시"
echo ""
echo "추가할 cron 작업:"
echo "$CRON_JOB"
echo ""

# 현재 cron 작업 확인
if crontab -l 2>/dev/null | grep -q "$CLEANUP_SCRIPT"; then
  echo "⚠️ 이미 cron 작업이 등록되어 있습니다."
  echo ""
  echo "현재 cron 작업:"
  crontab -l 2>/dev/null | grep "$CLEANUP_SCRIPT"
  echo ""
  read -p "기존 작업을 제거하고 새로 추가하시겠습니까? (y/N): " answer
  if [ "$answer" != "y" ] && [ "$answer" != "Y" ]; then
    echo "취소되었습니다."
    exit 0
  fi
  # 기존 작업 제거
  crontab -l 2>/dev/null | grep -v "$CLEANUP_SCRIPT" | crontab -
fi

# cron 작업 추가
(crontab -l 2>/dev/null; echo "$CRON_JOB") | crontab -

if [ $? -eq 0 ]; then
  echo "✅ cron 작업이 추가되었습니다."
  echo ""
  echo "현재 등록된 cron 작업:"
  crontab -l | grep "$CLEANUP_SCRIPT"
  echo ""
  echo "cron 작업 확인: crontab -l"
  echo "cron 작업 제거: crontab -e (또는 remove_cron.sh 실행)"
else
  echo "❌ cron 작업 추가 실패"
  exit 1
fi

