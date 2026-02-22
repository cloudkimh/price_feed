#!/usr/bin/env python3
"""Gate.io WebSocket Price Feed"""
import json
import time
import logging
import threading
from typing import List, Optional, Dict, Any

import websocket

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from .base import PriceFeedAdapter
from models import PriceTick

logger = logging.getLogger(__name__)


class GateIOWSAdapter(PriceFeedAdapter):
  """Gate.io Futures WebSocket 어댑터"""

  WS_URL = "wss://fx-ws.gateio.ws/v4/ws/usdt"

  def __init__(self, symbols: List[str]):
    super().__init__(symbols, exchange_name="gateio")
    self.ws: Optional[websocket.WebSocketApp] = None
    self.ws_thread: Optional[threading.Thread] = None
    self._connected = False
    self._running = True
    self._reconnect_delay = 1.0
    self._max_reconnect_delay = 30.0
    self._reconnect_count = 0

  @staticmethod
  def _convert_symbol(symbol: str) -> str:
    """BTCUSDT → BTC_USDT"""
    s = symbol.upper().replace("-", "").replace("_", "")
    if s.endswith("USDT"):
      base = s[:-4]
      return f"{base}_USDT"
    return s

  @staticmethod
  def _restore_symbol(contract: str) -> str:
    """BTC_USDT → BTCUSDT"""
    return contract.replace("_", "").upper()

  # ------------------------------------------------------------------
  # WebSocket 콜백
  # ------------------------------------------------------------------

  def _on_message(self, ws, message):
    try:
      if isinstance(message, bytes):
        message = message.decode("utf-8")
      self._process_message(message)
    except Exception as e:
      logger.error(f"메시지 처리 오류: {e}", exc_info=True)

  def _process_message(self, message: str):
    try:
      data = json.loads(message)
    except json.JSONDecodeError:
      return

    # 디버깅: 초기 메시지 로깅
    if not hasattr(self, '_msg_count'):
      self._msg_count = 0
    if self._msg_count < 20:
      logger.info(f"[gateio] 수신 메시지 [{self._msg_count}]: {message[:300]}")
      self._msg_count += 1

    channel = data.get("channel", "")

    # ping → pong
    if channel == "futures.ping":
      pong = {"time": int(time.time()), "channel": "futures.pong"}
      if self.ws:
        self.ws.send(json.dumps(pong))
      return

    # 구독 확인
    event = data.get("event", "")
    if event == "subscribe":
      logger.debug(f"구독 확인: {data}")
      return

    # 티커 업데이트
    if channel == "futures.tickers" and event == "update":
      result = data.get("result", [])
      if isinstance(result, list):
        for item in result:
          self._parse_ticker(item)
      elif isinstance(result, dict):
        self._parse_ticker(result)

  def _parse_ticker(self, item: Dict[str, Any]):
    contract = item.get("contract", "")
    if not contract:
      return

    symbol = self._restore_symbol(contract)

    price_str = item.get("last")
    if price_str is None:
      return
    try:
      price = float(price_str)
    except (ValueError, TypeError):
      return
    if price <= 0:
      return

    ts = int(time.time() * 1000)

    tick = PriceTick(symbol=symbol, price=price, ts=ts, exchange=self.exchange_name)
    if self.on_price_update:
      self.on_price_update(tick)

  def _on_error(self, ws, error):
    logger.error(f"Gate.io WebSocket 오류: {error}")
    self._connected = False

  def _on_close(self, ws, close_status_code, close_msg):
    logger.warning(f"Gate.io WebSocket 종료: {close_status_code}, {close_msg}")
    self._connected = False
    if self._running and self._reconnect_count < 100:
      self._reconnect_count += 1
      self._reconnect()

  def _on_open(self, ws):
    logger.info("Gate.io WebSocket 연결 성공")
    self._connected = True
    self._reconnect_delay = 1.0
    self._reconnect_count = 0
    self.subscribe(self.symbols)

  # ------------------------------------------------------------------
  # 연결 / 구독
  # ------------------------------------------------------------------

  def connect(self) -> bool:
    if self._connected:
      return True
    try:
      logger.info(f"Gate.io WebSocket 연결 시도: {self.WS_URL}")
      if self.ws:
        try:
          self.ws.close()
        except Exception:
          pass

      self.ws = websocket.WebSocketApp(
        self.WS_URL,
        on_message=self._on_message,
        on_error=self._on_error,
        on_close=self._on_close,
        on_open=self._on_open,
      )

      if not (self.ws_thread and self.ws_thread.is_alive()):
        self.ws_thread = threading.Thread(target=self._run_forever, daemon=True)
        self.ws_thread.start()

      for _ in range(50):
        if self._connected:
          return True
        time.sleep(0.1)
      return False
    except Exception as e:
      logger.error(f"Gate.io WebSocket 연결 오류: {e}", exc_info=True)
      return False

  def _run_forever(self):
    try:
      self.ws.run_forever(ping_interval=5)
    except Exception as e:
      logger.error(f"Gate.io WebSocket 실행 오류: {e}", exc_info=True)
      self._connected = False

  def subscribe(self, symbols: List[str]) -> bool:
    if not self._connected or not self.ws:
      return False
    try:
      contracts = [self._convert_symbol(s) for s in symbols]
      msg = {
        "time": int(time.time()),
        "channel": "futures.tickers",
        "event": "subscribe",
        "payload": contracts,
      }
      self.ws.send(json.dumps(msg))
      logger.info(f"Gate.io 구독 요청: {', '.join(contracts)}")
      return True
    except Exception as e:
      logger.error(f"Gate.io 구독 오류: {e}", exc_info=True)
      return False

  def disconnect(self):
    self._running = False
    if self.ws:
      self.ws.close()
    self._connected = False

  def is_connected(self) -> bool:
    return self._connected

  def _reconnect(self):
    def _reconnect_thread():
      while self._running and not self._connected:
        delay = min(self._reconnect_delay, self._max_reconnect_delay)
        logger.info(f"Gate.io {delay:.1f}초 후 재연결 시도... (#{self._reconnect_count})")
        time.sleep(delay)
        if not self._running:
          break
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
        try:
          if self.connect():
            break
        except Exception as e:
          logger.error(f"Gate.io 재연결 실패: {e}")

    threading.Thread(target=_reconnect_thread, daemon=True).start()
