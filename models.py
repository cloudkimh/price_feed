#!/usr/bin/env python3
"""Price Feed 데이터 모델"""
from dataclasses import dataclass
from typing import Optional
import json


@dataclass
class PriceTick:
  """가격 틱 데이터"""
  symbol: str
  price: float
  ts: int  # epoch milliseconds
  
  def to_redis_value(self) -> str:
    """Redis 저장용 JSON 문자열로 변환"""
    return json.dumps({
      "price": self.price,
      "ts": self.ts
    }, separators=(',', ':'))
  
  @classmethod
  def from_redis_value(cls, symbol: str, value: str) -> Optional["PriceTick"]:
    """Redis 값에서 PriceTick 생성"""
    try:
      data = json.loads(value)
      return cls(
        symbol=symbol,
        price=float(data["price"]),
        ts=int(data["ts"])
      )
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
      return None

