#!/usr/bin/env python3
"""Price Feed 어댑터 베이스 클래스"""
from abc import ABC, abstractmethod
from typing import List, Callable, Optional


class PriceFeedAdapter(ABC):
  """Price Feed 어댑터 베이스 클래스"""
  
  def __init__(self, symbols: List[str], exchange_name: str = ""):
    """어댑터 초기화
    
    Args:
      symbols: 구독할 심볼 리스트
      exchange_name: 거래소 이름 (Redis 키 구분용)
    """
    self.symbols = symbols
    self.exchange_name = exchange_name
    self.on_price_update: Optional[Callable] = None
  
  @abstractmethod
  def connect(self) -> bool:
    """WebSocket 연결
    
    Returns:
      연결 성공 여부
    """
    pass
  
  @abstractmethod
  def disconnect(self):
    """WebSocket 연결 종료"""
    pass
  
  @abstractmethod
  def subscribe(self, symbols: List[str]) -> bool:
    """심볼 구독
    
    Args:
      symbols: 구독할 심볼 리스트
    
    Returns:
      구독 성공 여부
    """
    pass
  
  @abstractmethod
  def is_connected(self) -> bool:
    """연결 상태 확인
    
    Returns:
      연결 여부
    """
    pass
  
  def set_price_callback(self, callback: Callable):
    """가격 업데이트 콜백 설정
    
    Args:
      callback: 가격 업데이트 시 호출될 함수 (symbol, price, ts) -> None
    """
    self.on_price_update = callback

