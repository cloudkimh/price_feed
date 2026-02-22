#!/usr/bin/env python3
"""환경변수 로드 및 설정"""
import os
from typing import List
from dotenv import load_dotenv


# .env 파일 로드
load_dotenv()


class Config:
  """Price Feed 설정"""
  
  # Redis 설정
  REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
  REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
  REDIS_DB: int = int(os.getenv("REDIS_DB", "0"))
  REDIS_KEY_PREFIX: str = os.getenv("REDIS_KEY_PREFIX", "price")
  
  # 거래소 설정 (EXCHANGES 우선, 없으면 EXCHANGE 사용)
  # 예: EXCHANGES=bingx,gateio  또는  EXCHANGE=bingx
  _exchanges_env: str = os.getenv("EXCHANGES", "")
  _exchange_env: str = os.getenv("EXCHANGE", "bingx")
  EXCHANGES: List[str] = (
    [e.strip().lower() for e in _exchanges_env.split(",") if e.strip()]
    if _exchanges_env
    else [_exchange_env.lower()]
  )
  
  # 심볼 설정
  SYMBOLS_ENV: str = os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT")
  SYMBOLS: List[str] = [s.strip().upper() for s in SYMBOLS_ENV.split(",") if s.strip()]
  
  # 성능 설정
  FLUSH_INTERVAL_MS: int = int(os.getenv("FLUSH_INTERVAL_MS", "200"))
  STALE_SEC: int = int(os.getenv("STALE_SEC", "10"))
  
  # 로그 설정
  LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
  HEARTBEAT_INTERVAL_SEC: int = int(os.getenv("HEARTBEAT_INTERVAL_SEC", "60"))
  
  # Dry run 모드
  DRY_RUN: bool = os.getenv("DRY_RUN", "").lower() in ("1", "true", "yes")
  
  @classmethod
  def get_redis_key(cls, exchange: str, symbol: str) -> str:
    """Redis 키 생성
    
    Args:
      exchange: 거래소 이름 (예: "bingx", "gateio")
      symbol: 심볼 (예: "BTCUSDT")
    
    Returns:
      Redis 키 (예: "price:bingx:BTCUSDT:last")
    """
    return f"{cls.REDIS_KEY_PREFIX}:{exchange.lower()}:{symbol}:last"
  
  @classmethod
  def print_config(cls):
    """현재 설정 출력"""
    print("=" * 50)
    print("Price Feed 설정")
    print("=" * 50)
    print(f"거래소: {', '.join(cls.EXCHANGES)}")
    print(f"구독 심볼: {', '.join(cls.SYMBOLS)}")
    print(f"Redis: {cls.REDIS_HOST}:{cls.REDIS_PORT}/{cls.REDIS_DB}")
    print(f"Redis Key Prefix: {cls.REDIS_KEY_PREFIX}")
    print(f"Flush Interval: {cls.FLUSH_INTERVAL_MS}ms")
    print(f"Stale 감지: {cls.STALE_SEC}초")
    print(f"로그 레벨: {cls.LOG_LEVEL}")
    print(f"Heartbeat 간격: {cls.HEARTBEAT_INTERVAL_SEC}초")
    print(f"Dry Run: {cls.DRY_RUN}")
    print("=" * 50)

