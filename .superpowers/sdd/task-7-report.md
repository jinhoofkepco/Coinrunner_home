# Task 7 구현 보고서 — 러너 코어

## 변경 파일

- `game/main.js`
  - Task 6의 strict `validateAtlas/loadAtlas/Animator/drawFrame/showError` 동작을 유지했다.
  - `RUN_SPEED=3.6`, `GRAVITY=0.55`, `JUMP_VY=-10`, `MAX_FALL=12`의 60fps 프레임 단위 물리를 추가했다.
  - seed `20260714` LCG와 `50..110px` gap, `180..400px` platform을 사용해 reset마다 같은 맵을 재생성한다.
  - 첫 입력은 idle 대기에서 달리기만 시작하며 이후 입력이 점프를 예약한다. 지상/공중에 따라 run/jump, reset 뒤 idle로 전환한다.
  - 낙하 시 거리 점수를 best에 반영하고 player/map/input 상태를 초기화한다.
  - `1000/60ms` accumulator와 100ms frame clamp로 고정 update, 가변 render 루프를 구현했다.
  - 입력은 Space, Tab, canvas pointer만 받는다. 해당 key의 repeat은 무시하되 `preventDefault()`는 유지하며 ArrowUp은 처리하지 않는다.
  - `player`, `startJump()`, `land()`, `jumpOff()`, 중력 적용 줄을 Task 8 연결점으로 명료하게 유지했다. Task 8 feel 기능 자체는 추가하지 않았다.
  - update/render/RAF 및 입력 handler 예외는 `failBoot()`를 통해 overlay와 `error` 상태로 끝나며 다음 RAF를 예약하지 않는다.
  - `window.__gameForge.runtime`에 frozen constants와 player/platform snapshots, score/best/started/jumpQueued 및 hook counters를 진단용으로 노출한다.
- `game/index.html`
  - 이미 최종 입력 문구 `스페이스/탭·클릭 = 점프`와 필요한 DOM 계약을 갖춰 변경하지 않았다.

## TDD acceptance probe

PIPELINE §6.6 때문에 영구 JS unit-test 파일은 만들지 않고, 승인 atlas를 사용하는 Node 인라인 mock-browser probe를 RED/GREEN으로 실행했다.

- RED: Task 6 코드에서 `AssertionError: runtime diagnostics missing`, exit 1을 확인했다.
- GREEN: 같은 browser-like 환경에서 다음을 실제 event/RAF callback으로 구동해 exit 0을 확인했다.
  - ArrowUp 무시, repeated Tab 차단+preventDefault, Space 첫 시작, Tab 점프, canvas pointer press/release
  - 첫 update의 `x=83.6`, 점프 직후 `vy=-9.45`, idle/run/jump 전환
  - 발판 gap/width 범위, 낙하 reset, best 유지, reset 뒤 동일한 첫 4개 발판
  - 강제 render 예외 뒤 `status=error`, overlay 표시, RAF queue 0

## 추가 정적/동적 검증

- `node --check game/main.js` — exit 0.
- 승인 atlas에 대한 기존 `validateAtlas`와 Animator 10-tick probe — `idle_1`, exit 0.
- source contract 검색 — exact constants, `startJump/land/jumpOff`, accumulator while-loop, `failBoot` 확인; `ArrowUp absent`.

## 컨트롤러 실제 브라우저 acceptance (2026-07-14)

- `http://127.0.0.1:8000/game/`에서 idle 화면과 거리 0/최고 0/시작 안내를 확인했다.
- canvas pointer 첫 입력 뒤 run과 거리 증가, 바로 다음 pointer 입력 뒤 공중 jump 프레임을 screenshot으로 확인했다.
- 실제 keyboard 입력으로 Space를 눌러 시작하고 Tab을 눌러 점프했으며, Tab 포커스 이동 없이 공중 프레임이 렌더됐다.
- 무입력으로 구멍에 추락시킨 뒤 거리 0, 최고 72, idle 시작 안내로 reset되는 것을 확인했다.
- 위 경로 전체에서 error overlay는 `display: none`이었다.
- 장시간 플레이 및 5개 feel 효과의 시각 비교는 Task 8 최종 브라우저 acceptance에서 함께 수행한다.
