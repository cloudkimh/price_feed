#!/usr/bin/env python3
"""Price Feed 메인 엔트리포인트 (멀티 거래소 지원)"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import time
import signal
import logging
import threading
from typing import Dict, List, Optional
from datetime import datetime

from config import Config
from models import PriceTick
from redis_store import RedisStore
from exchanges.base import PriceFeedAdapter
from exchanges.bingx_ws import BingXWSAdapter
from exchanges.gateio_ws import GateIOWSAdapter

logging.basicConfig(
  level=getattr(logging, Config.LOG_LEVEL),
  format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
  datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

ADAPTER_MAP = {
  "bingx": BingXWSAdapter,
  "gateio": GateIOWSAdapter,
}


class PriceFeedService:
  """Price Feed 서비스 (멀티 거래소)"""

  def __init__(self):
    self.running = True
    self.redis_store = RedisStore()
    self.adapters: List[PriceFeedAdapter] = []
    self._last_update_time: Dict[str, float] = {}

    signal.signal(signal.SIGINT, self._handle_signal)
    signal.signal(signal.SIGTERM, self._handle_signal)

  def _handle_signal(self, signum, frame):
    logger.info("종료 신호 수신, 안전 종료 중...")
    self.running = False

  def _on_price_update(self, tick: PriceTick):
    self.redis_store.update_price(tick)
    self._last_update_time[tick.cache_key] = time.time()

  def _stale_check_loop(self):
    while self.running:
      try:
        time.sleep(Config.STALE_SEC)
        current_time = time.time()
        for exchange in Config.EXCHANGES:
          for symbol in Config.SYMBOLS:
            cache_key = f"{exchange}:{symbol}"
            last_update = self._last_update_time.get(cache_key)
            if last_update is None:
              continue
            elapsed = current_time - last_update
            if elapsed > Config.STALE_SEC:
              logger.warning(f"⚠️ Stale 감지: [{exchange}] {symbol} - {elapsed:.1f}초 전")
      except Exception as e:
        logger.error(f"Stale 체크 오류: {e}", exc_info=True)

  def _heartbeat_loop(self):
    while self.running:
      try:
        time.sleep(Config.HEARTBEAT_INTERVAL_SEC)
        if not self.running:
          break

        prices = self.redis_store.get_all_prices()
        if not prices:
          logger.info("💓 수신 대기 중...")
          continue

        for exchange in Config.EXCHANGES:
          status_lines = []
          for symbol in Config.SYMBOLS:
            cache_key = f"{exchange}:{symbol}"
            tick = prices.get(cache_key)
            if tick:
              dt = datetime.fromtimestamp(tick.ts / 1000)
              status_lines.append(f"{symbol}: {tick.price:.4f} @ {dt.strftime('%H:%M:%S')}")
          if status_lines:
            logger.info(f"💓 [{exchange}] {' | '.join(status_lines)}")

      except Exception as e:
        logger.error(f"Heartbeat 오류: {e}", exc_info=True)

  def _create_adapter(self, exchange: str) -> Optional[PriceFeedAdapter]:
    adapter_cls = ADAPTER_MAP.get(exchange)
    if adapter_cls is None:
      logger.error(f"지원하지 않는 거래소: {exchange} (지원: {', '.join(ADAPTER_MAP.keys())})")
      return None
    return adapter_cls(Config.SYMBOLS)

  def start(self):
    logger.info("Price Feed 서비스 시작")
    Config.print_config()

    try:
      self.redis_store.start()
    except Exception as e:
      logger.error(f"Redis 초기화 실패: {e}")
      if not Config.DRY_RUN:
        sys.exit(1)

    # 거래소별 어댑터 생성 및 연결
    for exchange in Config.EXCHANGES:
      adapter = self._create_adapter(exchange)
      if adapter is None:
        continue

      adapter.set_price_callback(self._on_price_update)

      if not adapter.connect():
        logger.error(f"[{exchange}] WebSocket 연결 실패")
        continue

      self.adapters.append(adapter)
      logger.info(f"✅ [{exchange}] WebSocket 연결 완료")

    if not self.adapters:
      logger.error("연결된 거래소가 없습니다. 종료합니다.")
      sys.exit(1)

    # 백그라운드 스레드 시작
    threading.Thread(target=self._stale_check_loop, daemon=True).start()
    threading.Thread(target=self._heartbeat_loop, daemon=True).start()

    connected = [a.exchange_name for a in self.adapters]
    logger.info(f"✅ Price Feed 실행 중 - 거래소: {', '.join(connected)}")

    try:
      while self.running:
        for adapter in self.adapters:
          if not adapter.is_connected():
            logger.warning(f"[{adapter.exchange_name}] 연결 끊김, 재연결 대기...")
        time.sleep(1)
    except KeyboardInterrupt:
      logger.info("키보드 인터럽트 수신")
    finally:
      self.stop()

  def stop(self):
    logger.info("Price Feed 서비스 종료 중...")
    self.running = False
    for adapter in self.adapters:
      adapter.disconnect()
    self.redis_store.stop()
    logger.info("✅ 종료 완료")


def main():
  service = PriceFeedService()
  service.start()


if __name__ == "__main__":
  main()
