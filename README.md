# Price Feed 시스템

BingX WebSocket 기반 실시간 가격 피드 시스템입니다. 가격 데이터를 Redis에 저장하여 여러 봇이 공유할 수 있도록 합니다.

## 목적

- **문제**: 자동매매 봇들이 REST API로 가격을 조회하면서 rate limit 발생
- **해결**: WebSocket으로 가격만 수집하여 Redis에 저장, 봇들은 Redis에서 읽기

## 기능

- ✅ BingX WebSocket 연결 및 실시간 가격 수신
- ✅ Redis에 최신 가격 저장 (flush interval 적용)
- ✅ Stale 가격 감지 (10초 이상 업데이트 없으면 경고)
- ✅ 자동 재연결 (지수 백오프)
- ✅ 환경변수 기반 설정
- ✅ Dry run 모드 지원

## 설치

```bash
# 의존성 설치
pip install -r requirements.txt
```

## 환경변수 설정

`.env` 파일 생성 (`.env.example` 참고):

```bash
# Redis 설정
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_KEY_PREFIX=price

# 거래소 설정
EXCHANGE=bingx

# 구독 심볼 (쉼표로 구분)
SYMBOLS=BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT

# 성능 설정
FLUSH_INTERVAL_MS=200  # Redis flush 간격 (밀리초)
STALE_SEC=10           # Stale 감지 시간 (초)

# 로그 설정
LOG_LEVEL=INFO

# Dry run 모드 (Redis 없이 테스트)
# DRY_RUN=1
```

또는 `.env.example` 파일을 복사:
```bash
cp .env.example .env
```

## 실행 방법

```bash
# 방법 1: 모듈로 실행
python -m price_feed.main

# 방법 2: 직접 실행
python price_feed/main.py
```

## Redis Key 형식

```
{REDIS_KEY_PREFIX}:{EXCHANGE}:{SYMBOL}:last
```

예시:
- `price:bingx:BTCUSDT:last`
- `price:bingx:ETHUSDT:last`

## Redis Value 형식

JSON 문자열:
```json
{"price":94612.3,"ts":1700000000000}
```

- `price`: 가격 (float)
- `ts`: 타임스탬프 (epoch milliseconds)

## 검증 방법

### 1. Redis에서 가격 확인

```bash
# Redis CLI로 확인
redis-cli GET price:bingx:BTCUSDT:last

# 출력 예시:
# {"price":94612.3,"ts":1700000000000}
```

### 2. Dry Run 모드

```bash
# .env에 DRY_RUN=1 설정 후 실행
# Redis 없이 콘솔에만 출력
DRY_RUN=1 python -m price_feed.main
```

## 로그 예시

### 정상 동작
```
2024-01-01 12:00:00 [INFO] Price Feed 설정
2024-01-01 12:00:01 [INFO] Redis 연결 성공: localhost:6379/0
2024-01-01 12:00:02 [INFO] WebSocket 연결 성공
2024-01-01 12:00:03 [INFO] 구독 요청: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT
2024-01-01 12:00:30 [INFO] 💓 수신 정상 | BTCUSDT: 94612.30 @ 12:00:30 | ETHUSDT: 2450.50 @ 12:00:30
```

### Stale 감지
```
2024-01-01 12:00:15 [WARNING] ⚠️ Stale 가격 감지: BTCUSDT - 마지막 업데이트 12.5초 전
```

### 재연결
```
2024-01-01 12:00:20 [WARNING] WebSocket 연결 종료: 1006, None
2024-01-01 12:00:21 [INFO] 1.0초 후 재연결 시도... (시도 1)
2024-01-01 12:00:22 [INFO] WebSocket 연결 성공
```

## 폴더 구조

```
price_feed/
├── main.py              # 엔트리포인트
├── config.py            # 환경변수 로드
├── models.py            # 데이터 모델
├── redis_store.py       # Redis 저장 로직
├── exchanges/
│   ├── __init__.py
│   ├── base.py          # PriceFeedAdapter 인터페이스
│   └── bingx_ws.py      # BingX WebSocket 구현
├── requirements.txt
└── README.md
```

## 확장 가능성

- 향후 Bitget 등 다른 거래소도 `exchanges/` 폴더에 추가 가능
- 봇 코드는 나중에 `get_ticker()`를 Redis provider로 교체 예정

## 주의사항

- Redis가 없으면 서비스가 시작되지 않습니다 (DRY_RUN 모드 제외)
- WebSocket 연결이 끊기면 자동으로 재연결합니다
- 가격 업데이트는 메모리에 즉시 반영되고, Redis에는 flush interval마다 저장됩니다

