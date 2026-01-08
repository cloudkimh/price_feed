#!/usr/bin/env python3
"""Price Feed 메인 엔트리포인트"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import time
import signal
import logging
import threading
from typing import Dict, Optional
from datetime import datetime

from config import Config
from models import PriceTick
from redis_store import RedisStore
from exchanges.bingx_ws import BingXWSAdapter

# 로깅 설정
logging.basicConfig(
  level=getattr(logging, Config.LOG_LEVEL),
  format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
  datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class PriceFeedService:
  """Price Feed 서비스"""
  
  def __init__(self):
    """서비스 초기화"""
    self.running = True
    self.redis_store = RedisStore()
    self.adapter: Optional[BingXWSAdapter] = None
    self._last_update_time: Dict[str, float] = {}  # 심볼별 마지막 업데이트 시간
    self._stale_check_thread: Optional[threading.Thread] = None
    
    # 시그널 핸들러
    signal.signal(signal.SIGINT, self._handle_signal)
    signal.signal(signal.SIGTERM, self._handle_signal)
  
  def _handle_signal(self, signum, frame):
    """종료 신호 처리"""
    logger.info("종료 신호 수신, 안전 종료 중...")
    self.running = False
  
  def _on_price_update(self, tick: PriceTick):
    """가격 업데이트 콜백
    
    Args:
      tick: 가격 틱 데이터
    """
    # 메모리 캐시 업데이트
    self.redis_store.update_price(tick)
    
    # 마지막 업데이트 시간 기록
    self._last_update_time[tick.symbol] = time.time()
  
  def _stale_check_loop(self):
    """Stale 가격 감지 루프"""
    while self.running:
      try:
        time.sleep(Config.STALE_SEC)
        
        current_time = time.time()
        stale_symbols = []
        
        for symbol in Config.SYMBOLS:
          last_update = self._last_update_time.get(symbol)
          if last_update is None:
            continue
          
          elapsed = current_time - last_update
          if elapsed > Config.STALE_SEC:
            stale_symbols.append((symbol, elapsed))
        
        if stale_symbols:
          for symbol, elapsed in stale_symbols:
            logger.warning(f"⚠️ Stale 가격 감지: {symbol} - 마지막 업데이트 {elapsed:.1f}초 전")
      
      except Exception as e:
        logger.error(f"Stale 체크 오류: {e}", exc_info=True)
  
  def _heartbeat_loop(self):
    """Heartbeat 로그"""
    while self.running:
      try:
        time.sleep(Config.HEARTBEAT_INTERVAL_SEC)
        
        if not self.running:
          break
        
        # 최신 가격 정보 수집
        prices = self.redis_store.get_all_prices()
        
        if prices:
          status_lines = []
          for symbol in Config.SYMBOLS:
            tick = prices.get(symbol)
            if tick:
              dt = datetime.fromtimestamp(tick.ts / 1000)
              status_lines.append(f"{symbol}: {tick.price:.4f} @ {dt.strftime('%H:%M:%S')}")
          
          if status_lines:
            logger.info(f"💓 수신 정상 | {' | '.join(status_lines)}")
        else:
          logger.info("💓 수신 대기 중...")
      
      except Exception as e:
        logger.error(f"Heartbeat 오류: {e}", exc_info=True)
  
  def start(self):
    """서비스 시작"""
    logger.info("Price Feed 서비스 시작")
    
    # 설정 출력
    Config.print_config()
    
    # Redis 저장소 시작
    try:
      self.redis_store.start()
    except Exception as e:
      logger.error(f"Redis 초기화 실패: {e}")
      if not Config.DRY_RUN:
        logger.error("Redis 연결이 필요합니다. DRY_RUN=1로 설정하거나 Redis를 시작하세요.")
        sys.exit(1)
    
    # 거래소 어댑터 생성
    if Config.EXCHANGE == "bingx":
      self.adapter = BingXWSAdapter(Config.SYMBOLS)
    else:
      logger.error(f"지원하지 않는 거래소: {Config.EXCHANGE}")
      sys.exit(1)
    
    # 가격 업데이트 콜백 설정
    self.adapter.set_price_callback(self._on_price_update)
    
    # WebSocket 연결
    if not self.adapter.connect():
      logger.error("WebSocket 연결 실패")
      sys.exit(1)
    
    # Stale 체크 스레드 시작
    self._stale_check_thread = threading.Thread(target=self._stale_check_loop, daemon=True)
    self._stale_check_thread.start()
    
    # Heartbeat 스레드 시작
    heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
    heartbeat_thread.start()
    
    logger.info("✅ Price Feed 서비스 실행 중...")
    
    # 메인 루프
    try:
      while self.running:
        # 연결 상태 확인
        if not self.adapter.is_connected():
          logger.warning("WebSocket 연결 끊김, 재연결 대기 중...")
        
        time.sleep(1)
    
    except KeyboardInterrupt:
      logger.info("키보드 인터럽트 수신")
    finally:
      self.stop()
  
  def stop(self):
    """서비스 종료"""
    logger.info("Price Feed 서비스 종료 중...")
    self.running = False
    
    if self.adapter:
      self.adapter.disconnect()
    
    self.redis_store.stop()
    logger.info("✅ 종료 완료")


def main():
  """메인 함수"""
  service = PriceFeedService()
  service.start()


if __name__ == "__main__":
  main()

