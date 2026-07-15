# Task 2 구현 보고서

## 상태

- Task 2 배경 제거 및 사전 감사 하드닝 구현 완료
- Git 작업 및 커밋 없음
- 외부 런타임 의존성 추가 없음(Pillow + Python 표준 라이브러리만 사용)

## 구현

- `remove_background(img, tolerance=24)` 추가
  - 입력을 RGBA 복사본으로 변환하고 네 모서리에서 4방향 BFS 수행
  - 모서리 기준 RGB와의 체비쇼프 거리(`max(|dr|, |dg|, |db|)`)가 tolerance 이내인 연결 픽셀만 알파 0으로 변경
  - 서로 다른 모서리색은 각각 독립 `visited`로 탐색하고, 동일 RGB 모서리는 한 탐색의 시작점으로 묶음
  - 캐릭터 내부처럼 모서리와 연결되지 않은 동일색 영역은 보존
  - tolerance는 bool을 제외한 정수 `0..255`만 허용
- `parse_grid`가 열/행 0을 거부하도록 보완
- `parse_anims`가 ASCII 이름 `[A-Za-z][A-Za-z0-9_-]*`, 1 이상의 값, 고유 이름만 허용하도록 보완
- `parse_fps`가 강화된 `parse_anims` 검증 경로를 재사용하도록 유지
- `make_demo_sheet`가 `cols * rows == 16`만 허용하도록 보완

## TDD 증거

### 기준선

- 명령: `python -m pytest test_forge.py -v`
- 결과: 기존 테스트 `4 passed`

### RED 1 — 파서 및 데모 시트 감사 결함

- 명령: `python -m pytest test_forge.py -k "positive_dimensions or invalid_entries or exactly_sixteen_cells" -v`
- 결과: `9 failed, 4 deselected`
- 핵심 실패:
  - `0x4`, `4x0`이 `ValueError`를 내지 않음
  - `../escape:16`, `idle:0`, `idle:1,idle:2`가 `parse_anims`와 `parse_fps`에서 모두 `ValueError`를 내지 않음
  - 12셀 데모 시트가 `ValueError`를 내지 않음
- 최소 구현 뒤 GREEN: 대상 `9 passed`, 당시 전체 `13 passed`

### RED 2 — 기본 배경 제거 계약

- 명령: `python -m pytest test_forge.py -k background -v`
- 결과: 수집 오류 1건
- 핵심 실패: `ImportError: cannot import name 'remove_background' from 'forge'`
- 최소 구현 뒤 GREEN: 배경 제거 대상 `2 passed`, 당시 전체 `15 passed`

### RED 3 — 서로 다른 모서리 기준색

- 명령: `python -m pytest test_forge.py -k distinct_corner_colors -v`
- 결과: `1 failed, 15 deselected`
- 핵심 실패: 오른쪽 모서리색에 연결된 `(2, 0)`의 알파가 기대값 0이 아니라 255였음. 한 `visited`를 공유해 왼쪽 탐색이 색상 불일치 픽셀을 먼저 방문 처리한 결함을 재현함.
- 독립 색상별 탐색 뒤 GREEN: 대상 `1 passed`; 배경 제거 묶음 `3 passed`

### RED 4 — tolerance 입력 검증

- 명령: `python -m pytest test_forge.py -k invalid_tolerance -v`
- 결과: `4 failed, 16 deselected`
- 핵심 실패: `-1`, `256`, `24.0`, `True`가 모두 `ValueError`를 내지 않음
- 범위/타입 검증 뒤 GREEN: 대상 `4 passed`

## GREEN 전체 검증

- 명령: `python -m pytest test_forge.py -v`
- 결과: `20 passed in 0.18s`
- 기존 4개 테스트와 신규 16개 테스트가 모두 통과함

## 변경 파일

- `forge/forge.py`
- `forge/test_forge.py`
- `.superpowers/sdd/task-2-report.md` (요청된 보고서)

## 셀프 리뷰

- addendum 우선순위로 요구사항을 다시 대조함: 양수 그리드, 안전한 ASCII 이름, 양수 값, 중복 거부, 16셀 불변식, 다중 모서리색 독립 탐색, tolerance 정수 범위를 모두 코드와 회귀 테스트로 확인함.
- 모서리 기준색 비교는 이웃 간 누적 비교가 아니라 명세대로 각 모서리의 고정 기준색과 비교함.
- 같은 RGB 모서리는 중복 전체 탐색 없이 한 큐의 복수 시작점으로 처리함.
- 원본 이미지를 직접 수정하지 않고 RGBA 변환 결과를 반환하며, 연결되지 않은 내부 흰 영역을 보존함.
- 신규 패키지, rembg, Git 작업을 추가하지 않음.

## 우려사항

- 차단 우려는 없음.
- 순수 Python BFS이므로 1024² 입력에서 모서리색이 네 가지로 모두 다르면 최악의 경우 여러 차례 픽셀을 검사할 수 있다. 이는 브리프가 허용한 성능 범위이며, 정확성을 위해 색상별 방문 상태를 분리한 결과다.
