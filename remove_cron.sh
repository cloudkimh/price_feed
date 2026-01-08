#!/bin/bash
# 로그 정리 cron 작업 제거 스크립트

cd "$(dirname "$0")"

SCRIPT_DIR=$(pwd)
CLEANUP_SCRIPT="$SCRIPT_DIR/cleanup_logs.sh"

echo "로그 정리 cron 작업 제거"
echo "=========================="
echo ""

# cron 작업 확인
if ! crontab -l 2>/dev/null | grep -q "$CLEANUP_SCRIPT"; then
  echo "⚠️ 등록된 cron 작업이 없습니다."
  exit 0
fi

echo "제거할 cron 작업:"
crontab -l 2>/dev/null | grep "$CLEANUP_SCRIPT"
echo ""

read -p "정말 제거하시겠습니까? (y/N): " answer
if [ "$answer" != "y" ] && [ "$answer" != "Y" ]; then
  echo "취소되었습니다."
  exit 0
fi

# cron 작업 제거
crontab -l 2>/dev/null | grep -v "$CLEANUP_SCRIPT" | crontab -

if [ $? -eq 0 ]; then
  echo "✅ cron 작업이 제거되었습니다."
  echo ""
  echo "현재 cron 작업 목록:"
  crontab -l 2>/dev/null || echo "(등록된 작업 없음)"
else
  echo "❌ cron 작업 제거 실패"
  exit 1
fi

