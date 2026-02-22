#!/usr/bin/env python3
"""Redis 저장 로직"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import time
import threading
import logging
from typing import Dict, Optional
from models import PriceTick
from config import Config

logger = logging.getLogger(__name__)


class RedisStore:
  """Redis 저장소 (flush interval 적용)"""
  
  def __init__(self):
    """Redis 저장소 초기화"""
    self.redis_client = None
    self._price_cache: Dict[str, PriceTick] = {}  # 메모리 캐시
    self._lock = threading.Lock()
    self._flush_thread: Optional[threading.Thread] = None
    self._running = False
    self._last_flush_time = time.time()
    
    if not Config.DRY_RUN:
      self._init_redis()
  
  def _init_redis(self, max_retries: int = 5):
    """Redis 클라이언트 초기화 (재시도 포함)
    
    Args:
      max_retries: 최대 재시도 횟수
    """
    import redis
    
    retry_delay = 1.0
    for attempt in range(max_retries):
      try:
        self.redis_client = redis.Redis(
          host=Config.REDIS_HOST,
          port=Config.REDIS_PORT,
          db=Config.REDIS_DB,
          decode_responses=True,
          socket_connect_timeout=5,
          socket_timeout=5
        )
        # 연결 테스트
        self.redis_client.ping()
        logger.info(f"Redis 연결 성공: {Config.REDIS_HOST}:{Config.REDIS_PORT}/{Config.REDIS_DB}")
        return
      except ImportError:
        logger.error("redis 패키지가 설치되지 않았습니다. pip install redis")
        raise
      except Exception as e:
        if attempt < max_retries - 1:
          logger.warning(f"Redis 연결 실패 (시도 {attempt + 1}/{max_retries}): {e}, {retry_delay:.1f}초 후 재시도...")
          time.sleep(retry_delay)
          retry_delay = min(retry_delay * 2, 10.0)  # 최대 10초
        else:
          logger.error(f"Redis 연결 최종 실패: {e}")
          raise
  
  def start(self):
    """Flush 스레드 시작"""
    if Config.DRY_RUN:
      logger.info("Dry run 모드: Redis 저장 비활성화")
      return
    
    self._running = True
    self._flush_thread = threading.Thread(target=self._flush_loop, daemon=True)
    self._flush_thread.start()
    logger.info(f"Redis flush 스레드 시작 (interval: {Config.FLUSH_INTERVAL_MS}ms)")
  
  def stop(self):
    """Flush 스레드 종료 및 마지막 flush"""
    self._running = False
    if self._flush_thread:
      self._flush_thread.join(timeout=2.0)
    
    # 마지막 flush
    self._flush_to_redis()
  
  def update_price(self, tick: PriceTick):
    """가격 업데이트 (메모리 캐시만 갱신)
    
    Args:
      tick: 가격 틱 데이터
    """
    with self._lock:
      self._price_cache[tick.cache_key] = tick
  
  def _flush_loop(self):
    """주기적으로 Redis에 flush"""
    flush_interval = Config.FLUSH_INTERVAL_MS / 1000.0
    
    while self._running:
      try:
        time.sleep(flush_interval)
        self._flush_to_redis()
      except Exception as e:
        logger.error(f"Flush 루프 오류: {e}", exc_info=True)
  
  def _flush_to_redis(self):
    """메모리 캐시를 Redis에 저장"""
    if not self.redis_client:
      return
    
    with self._lock:
      if not self._price_cache:
        return
      
      cache_copy = self._price_cache.copy()
    
    # Redis에 저장 (파이프라인 사용)
    try:
      pipe = self.redis_client.pipeline()
      for cache_key, tick in cache_copy.items():
        key = Config.get_redis_key(tick.exchange, tick.symbol)
        value = tick.to_redis_value()
        pipe.set(key, value)
      
      pipe.execute()
      self._last_flush_time = time.time()
      
    except Exception as e:
      logger.error(f"Redis 저장 실패: {e}", exc_info=True)
      # 재연결 시도 (1회만)
      if self.redis_client:
        try:
          self.redis_client.ping()
        except Exception:
          # 연결 끊김, 재초기화 시도
          try:
            self._init_redis(max_retries=1)
          except Exception:
            pass
  
  def get_latest_price(self, exchange: str, symbol: str) -> Optional[PriceTick]:
    """최신 가격 조회 (메모리 캐시에서)
    
    Args:
      exchange: 거래소 이름
      symbol: 심볼
    
    Returns:
      PriceTick 또는 None
    """
    cache_key = f"{exchange}:{symbol}" if exchange else symbol
    with self._lock:
      return self._price_cache.get(cache_key)
  
  def get_all_prices(self) -> Dict[str, PriceTick]:
    """모든 최신 가격 조회
    
    Returns:
      {symbol: PriceTick} 딕셔너리
    """
    with self._lock:
      return self._price_cache.copy()

