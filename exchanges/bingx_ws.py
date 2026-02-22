#!/usr/bin/env python3
"""BingX WebSocket Price Feed"""
import json
import time
import logging
import threading
import gzip
import uuid
from typing import List, Optional, Dict, Any
import websocket

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from .base import PriceFeedAdapter
from models import PriceTick

logger = logging.getLogger(__name__)


class BingXWSAdapter(PriceFeedAdapter):
  """BingX WebSocket 어댑터"""
  
  # BingX WebSocket URL (Swap/Perpetual Futures)
  # 정확한 URL: wss://open-api-swap.bingx.com/swap-market
  WS_URL = "wss://open-api-swap.bingx.com/swap-market"
  
  def __init__(self, symbols: List[str]):
    """BingX WebSocket 어댑터 초기화
    
    Args:
      symbols: 구독할 심볼 리스트 (예: ["BTCUSDT", "ETHUSDT"])
    """
    super().__init__(symbols, exchange_name="bingx")
    self.ws: Optional[websocket.WebSocketApp] = None
    self.ws_thread: Optional[threading.Thread] = None
    self._connected = False
    self._running = True
    self._reconnect_delay = 1.0  # 초기 재연결 지연
    self._max_reconnect_delay = 30.0
    self._reconnect_count = 0
    self._last_message_id = None  # 중복 메시지 방지
  
  def _convert_symbol(self, symbol: str) -> str:
    """심볼 변환: BTCUSDT -> BTC-USDT (대문자, 하이픈 포함)
    
    BingX Swap WebSocket은 대문자, 하이픈 포함 형식을 사용합니다.
    예: BTCUSDT -> BTC-USDT
    """
    # 대문자로 변환
    symbol_upper = symbol.upper().replace("-", "")
    
    # USDT가 포함된 경우 하이픈 추가
    if "USDT" in symbol_upper:
      base = symbol_upper.replace("USDT", "")
      return f"{base}-USDT"
    
    return symbol_upper
  
  def _on_data(self, ws, data, *args):
    """WebSocket 원시 데이터 수신 (gzip 압축 해제)
    
    Args:
      ws: WebSocket 인스턴스
      data: 원시 데이터 (bytes)
      *args: 추가 인자 (버전별로 다를 수 있음)
    
    Note: on_data는 바이너리 데이터만 처리하고, 텍스트는 on_message에서 처리합니다.
    """
    try:
      # bytes 데이터만 처리 (텍스트는 on_message에서 처리)
      if isinstance(data, bytes):
        # gzip 압축 확인 (0x1f 0x8b는 gzip 매직 넘버)
        if len(data) >= 2 and data[0] == 0x1f and data[1] == 0x8b:
          try:
            decompressed = gzip.decompress(data)
            message = decompressed.decode('utf-8')
            self._process_message(message)
            return
          except Exception as e:
            logger.warning(f"Gzip 압축 해제 실패: {e}")
            return
        # 압축되지 않은 바이너리는 무시 (텍스트는 on_message에서 처리)
      
    except Exception as e:
      logger.error(f"데이터 처리 오류: {e}", exc_info=True)
  
  def _on_message(self, ws, message):
    """WebSocket 메시지 수신 처리"""
    try:
      # 문자열 메시지 처리
      if isinstance(message, str):
        self._process_message(message)
      elif isinstance(message, bytes):
        # bytes인 경우 gzip 압축 해제 시도
        if len(message) >= 2 and message[0] == 0x1f and message[1] == 0x8b:
          try:
            decompressed = gzip.decompress(message)
            message = decompressed.decode('utf-8')
            self._process_message(message)
          except Exception as e:
            logger.warning(f"Gzip 압축 해제 실패: {e}")
        else:
          try:
            message = message.decode('utf-8')
            self._process_message(message)
          except UnicodeDecodeError as e:
            logger.warning(f"UTF-8 디코딩 실패: {e}")
      
    except Exception as e:
      logger.error(f"메시지 처리 오류: {e}", exc_info=True)
  
  def _process_message(self, message: str):
    """메시지 파싱 및 처리
    
    Args:
      message: JSON 문자열 또는 텍스트
    """
    try:
      # 텍스트 "Ping" 메시지 처리
      if message.strip() == "Ping" or message.strip() == "ping":
        if self.ws:
          self.ws.send("Pong")
          logger.debug("Pong 응답 전송 (텍스트)")
        return
      
      # JSON 파싱
      data = json.loads(message)
      
      # 중복 메시지 방지 (id가 있는 경우)
      msg_id = data.get("id") if isinstance(data, dict) else None
      if msg_id and msg_id == self._last_message_id:
        return  # 중복 메시지 무시
      if msg_id:
        self._last_message_id = msg_id
      
      # 디버깅: 모든 수신 메시지 로그 (처음 50개)
      if not hasattr(self, '_msg_count'):
        self._msg_count = 0
      if self._msg_count < 50:
        logger.info(f"수신 메시지 [{self._msg_count}]: {message[:500]}")
        self._msg_count += 1
      
      # BingX WebSocket 응답 형식 확인
      # ping 메시지 처리 (pong 응답 필요)
      if isinstance(data, dict) and "ping" in data:
        ping_id = data.get("ping", "")
        if ping_id and self.ws:
          pong_msg = json.dumps({"pong": ping_id})
          self.ws.send(pong_msg)
          logger.debug(f"Pong 응답 전송: {pong_msg}")
        return
      
      # 에러 메시지 처리 (code != 0)
      if isinstance(data, dict) and "code" in data and data.get("code") != 0:
        error_msg = data.get("msg", "")
        if "not supported" in error_msg.lower():
          logger.error(f"구독 실패: {error_msg}")
        else:
          logger.warning(f"WebSocket 오류: {error_msg}")
        return
      
      # ticker 스트림 형식:
      # 형식 1: {"stream": "btc-usdt@ticker", "data": {...}}
      # 형식 2: {"e": "ticker", "c": "price", "s": "BTC-USDT", ...}
      # 형식 3: 직접 ticker 데이터
      if isinstance(data, dict):
        # 구독 확인 메시지 (code:0, msg:SUCCESS인 경우만 무시)
        if "code" in data and data.get("code") == 0 and "msg" in data:
          logger.debug(f"구독 확인 메시지: {data}")
          return
        
        # BingX lastPrice 스트림 데이터 형식 확인
        # dataType 필드가 있는 경우 (구독 응답이 아닌 실제 데이터)
        data_type = data.get("dataType", "")
        if data_type and "@lastprice" in data_type.lower():
          # data 필드에 실제 가격 데이터가 있음
          price_data = data.get("data")
          if price_data:
            logger.info(f"lastPrice 데이터 수신: {data_type}, data: {price_data}")
            self._parse_ticker(price_data, data_type)
            return
        
        # stream 필드 확인 (Binance 스타일)
        stream = data.get("stream", "")
        if stream:
          data_payload = data.get("data", data)
          if "@ticker" in stream.lower() or "@lastprice" in stream.lower() or "@markprice" in stream.lower():
            logger.info(f"스트림 데이터 수신: {stream}")
            self._parse_ticker(data_payload, stream)
            return
        
        # event 타입 확인 (BingX 스타일)
        event_type = data.get("e", "").lower()
        if event_type in ["ticker", "24hrTicker", "lastprice", "markprice"]:
          logger.info(f"이벤트 데이터 수신: {event_type}")
          self._parse_ticker(data, stream)
          return
        
        # 직접 lastPrice 데이터인 경우 (가격 필드 확인)
        # code가 없거나 0이 아닌 경우에만 처리 (구독 확인 메시지 제외)
        if "code" not in data or data.get("code") != 0:
          # 가격 필드가 있는지 확인
          has_price_field = any(field in data for field in ["p", "lastPrice", "markPrice", "price", "c", "close", "lastPr"])
          # 심볼 필드가 있는지 확인
          has_symbol_field = any(field in data for field in ["s", "symbol", "stream", "dataType"])
          
          if has_price_field and has_symbol_field:
            logger.info(f"가격 데이터 발견: {data}")
            self._parse_ticker(data, data.get("stream", data.get("dataType", "")))
            return
        
        # 알 수 없는 메시지 형식 로그 (처음 10개만)
        if not hasattr(self, '_unknown_msg_count'):
          self._unknown_msg_count = 0
        if self._unknown_msg_count < 10:
          logger.warning(f"처리되지 않은 메시지: {data}")
          self._unknown_msg_count += 1
      
    except json.JSONDecodeError as e:
      logger.warning(f"JSON 파싱 실패: {e}, 메시지: {message[:100] if message else 'None'}")
    except Exception as e:
      logger.error(f"메시지 처리 오류: {e}", exc_info=True)
  
  def _parse_ticker(self, data: Dict[str, Any], stream: str = ""):
    """티커 데이터 파싱
    
    Args:
      data: 티커 데이터
      stream: 스트림 이름 (심볼 추출용)
    """
    try:
      # 심볼 추출
      symbol = None
      
      # 방법 1: stream/dataType에서 추출 (예: "BTCUSDT@lastPrice" -> "BTCUSDT")
      if stream:
        symbol_part = stream.split("@")[0].upper().replace("-", "")
        if "USDT" not in symbol_part and not symbol_part.endswith("USDT"):
          symbol_part += "USDT"
        symbol = symbol_part
      
      # 방법 2: data에서 직접 추출
      if not symbol:
        symbol_raw = data.get("s") or data.get("symbol", "")
        if symbol_raw:
          symbol = symbol_raw.replace("-", "").upper()
          if "USDT" not in symbol:
            symbol += "USDT"
      
      if not symbol:
        logger.debug(f"심볼을 찾을 수 없음: {data}")
        return
      
      # 가격 추출 (여러 가능한 필드명 시도)
      # ticker 스트림은 보통 "c" (close/last price) 필드에 가격이 있음
      price = None
      for field in ["c", "lastPrice", "p", "markPrice", "price", "close", "lastPr"]:
        if field in data:
          try:
            price = float(data[field])
            if price > 0:
              break
          except (ValueError, TypeError):
            continue
      
      if price is None or price <= 0:
        logger.debug(f"유효하지 않은 가격: {data}")
        return
      
      # 타임스탬프 추출 (milliseconds)
      ts = int(time.time() * 1000)
      for ts_field in ["E", "ts", "time", "T"]:
        if ts_field in data:
          try:
            ts_value = int(data[ts_field])
            # 초 단위인 경우 밀리초로 변환
            if ts_value < 10000000000:  # 10자리 이하면 초 단위
              ts_value *= 1000
            ts = ts_value
            break
          except (ValueError, TypeError):
            continue
      
      # PriceTick 생성 및 콜백 호출
      tick = PriceTick(symbol=symbol, price=price, ts=ts, exchange=self.exchange_name)
      
      if self.on_price_update:
        self.on_price_update(tick)
      
    except Exception as e:
      logger.error(f"티커 파싱 오류: {e}, 데이터: {data}", exc_info=True)
  
  def _on_error(self, ws, error):
    """WebSocket 오류 처리"""
    logger.error(f"WebSocket 오류: {error}")
    self._connected = False
  
  def _on_close(self, ws, close_status_code, close_msg):
    """WebSocket 연결 종료 처리"""
    logger.warning(f"WebSocket 연결 종료: {close_status_code}, {close_msg}")
    self._connected = False
    
    # 자동 재연결
    if self._reconnect_count < 100:  # 무한 재연결 방지
      self._reconnect_count += 1
      self._reconnect()
  
  def _on_open(self, ws):
    """WebSocket 연결 성공 처리"""
    logger.info("WebSocket 연결 성공")
    self._connected = True
    self._reconnect_delay = 1.0  # 재연결 성공 시 지연 초기화
    self._reconnect_count = 0
    
    # 구독
    self.subscribe(self.symbols)
  
  def _reconnect(self):
    """재연결 시도 (backoff 적용) - 별도 스레드에서 실행"""
    def reconnect_thread():
      while self._running and not self._connected:
        delay = min(self._reconnect_delay, self._max_reconnect_delay)
        logger.info(f"{delay:.1f}초 후 재연결 시도... (시도 {self._reconnect_count})")
        time.sleep(delay)
        
        if not self._running:
          break
        
        # 지수 백오프
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
        
        try:
          if self.connect():
            break  # 연결 성공 시 종료
        except Exception as e:
          logger.error(f"재연결 실패: {e}")
    
    # 재연결 스레드 시작
    reconnect_th = threading.Thread(target=reconnect_thread, daemon=True)
    reconnect_th.start()
  
  def connect(self) -> bool:
    """WebSocket 연결"""
    if self._connected:
      return True
    
    try:
      logger.info(f"BingX WebSocket 연결 시도: {self.WS_URL}")
      
      # 기존 연결이 있으면 종료
      if self.ws:
        try:
          self.ws.close()
        except:
          pass
      
      self.ws = websocket.WebSocketApp(
        self.WS_URL,
        on_message=self._on_message,
        on_data=self._on_data,  # 바이너리 데이터 처리 (gzip 압축 해제)
        on_error=self._on_error,
        on_close=self._on_close,
        on_open=self._on_open
      )
      
      # WebSocket 옵션 설정 (압축 해제 비활성화 - 수동 처리)
      # websocket-client가 자동으로 압축 해제하지 않도록 설정
      
      # WebSocket 스레드 시작
      if self.ws_thread and self.ws_thread.is_alive():
        # 기존 스레드가 있으면 대기
        pass
      else:
        self.ws_thread = threading.Thread(target=self._run_forever, daemon=True)
        self.ws_thread.start()
      
      # 연결 대기 (최대 5초)
      for _ in range(50):
        if self._connected:
          return True
        time.sleep(0.1)
      
      return False
      
    except Exception as e:
      logger.error(f"WebSocket 연결 오류: {e}", exc_info=True)
      self._connected = False
      return False
  
  def _run_forever(self):
    """WebSocket 실행 루프"""
    try:
      self.ws.run_forever()
    except Exception as e:
      logger.error(f"WebSocket 실행 오류: {e}", exc_info=True)
      self._connected = False
  
  def subscribe(self, symbols: List[str]) -> bool:
    """심볼 구독
    
    BingX WebSocket 구독 형식 (Swap/Perpetual Futures):
    Last Price Change 구독:
    {
      "id": "unique_id",
      "reqType": "sub",
      "dataType": "BTC-USDT@lastPrice"
    }
    
    참고: https://bingx-api.github.io/docs-v3/#/en/Swap/Websocket%20Market%20Data/Subscribe%20to%20latest%20mark%20price%20changes
    """
    if not self._connected or not self.ws:
      logger.warning("WebSocket이 연결되지 않아 구독할 수 없습니다.")
      return False
    
    try:
      # 각 심볼별로 개별 구독 메시지 전송
      for symbol in symbols:
        converted = self._convert_symbol(symbol)
        # BingX Swap WebSocket 형식: BTCUSDT@lastPrice (대문자, 하이픈 없음)
        data_type = f"{converted}@lastPrice"
        
        # BingX 요구 형식: reqType + dataType (UUID 형식 id 사용)
        subscribe_msg = {
          "id": str(uuid.uuid4()),
          "reqType": "sub",
          "dataType": data_type
        }
        
        message = json.dumps(subscribe_msg)
        self.ws.send(message)
        logger.debug(f"구독 메시지 전송: {message}")
        
        # 짧은 지연 (서버 처리 시간)
        time.sleep(0.1)
      
      logger.info(f"구독 요청 완료: {', '.join(symbols)} (@lastPrice)")
      return True
      
    except Exception as e:
      logger.error(f"구독 오류: {e}", exc_info=True)
      return False
  
  def disconnect(self):
    """WebSocket 연결 종료"""
    self._running = False
    if self.ws:
      self.ws.close()
    self._connected = False
  
  def is_connected(self) -> bool:
    """연결 상태 확인"""
    return self._connected

