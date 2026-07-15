# Task 8 구현 보고서 — 필 블럭 5종과 디버그 토글

## 변경 파일

- `game/feel/variableJump.js`
  - 홀드 중력 ×1.0, 상승 중 릴리즈 중력 ×3.0을 구현했다.
- `game/feel/coyote.js`
  - 발판 이탈 뒤 첫 평가부터 정확히 6번의 update 점프 기회를 제공하며 점프/리셋에서 소비한다.
- `game/feel/jumpBuffer.js`
  - press가 발생한 update를 포함해 정확히 6번의 update 기회를 유지하고, 착지 또는 점프 시작 시 소비한다.
- `game/feel/squashStretch.js`
  - 도약 `(0.8, 1.2)`, 착지 `(1.25, 0.75)`, 8-update 선형 복원을 구현했다.
- `game/feel/parallax.js`
  - 코드 도형 3레이어와 속도 `0.2 / 0.5 / 1.0`을 구현했다.
- `game/main.js`
  - 다섯 모듈을 60fps 고정 update, Space/Tab/pointer 입력, 점프/착지/발판 이탈/reset 훅에 통합했다.
  - buffer의 6번째 기회에 착지해도 같은 update에서 `buffer-land` 점프가 실행된다.
  - `window.feelToggles`와 `#feel-panel` 체크박스를 양방향 동기화했다. 프로그램 변경은 체크박스에 즉시 반영되고 UI 변경은 객체에 반영되며, non-boolean 값은 `TypeError`로 거부한다.
  - coyote/buffer/squash 토글 전환과 추락 reset에서 타이머·변형·queued input을 비워 stale 상태가 다시 살아나지 않는다.
  - parallax off는 명시적인 단색 `#7ec0ee` 하늘을 렌더한다.
  - `window.__gameForge.runtime.feel`에 toggle/checkbox snapshot, 현재 중력 배율, coyote/buffer 잔여 기회, squash scale, parallax layer 수·속도, 경계 이벤트 카운터를 노출했다.

## TDD 기록

- 최초 RED: 5개 feel 모듈 계약 probe가 `game/feel/variableJump.js` 부재로 `ERR_MODULE_NOT_FOUND`, exit 1을 냈다.
- Task 7 회귀 RED: 점프가 같은 프레임 중력보다 뒤에서 시작해 기존 held-jump `vy=-9.45` 계약을 깨는 순서 assertion이 exit 1을 냈다.
- GREEN 모듈 경계 probe:
  - variable jump `1/3`, coyote 정확히 `6/6`, jump buffer 정확히 `6/6`, squash 8회 복원, parallax 3레이어를 확인했다.
- GREEN mock-browser 통합 probe:
  - Space/Tab/pointer 유지, Task 7 held-jump `vy=-9.45`, 기본 toggle 5개 true를 확인했다.
  - 코드→checkbox 및 checkbox→객체 동기화, invalid 값 거부를 확인했다.
  - buffer/coyote/squash off/on 사이 stale 상태 제거, jump 시작 consume, parallax off 단색 sky/on 3레이어, runtime diagnostics를 확인했다.

PIPELINE §6.6에 따라 영구 JS unit-test 파일은 만들지 않고 위 probe를 Node 인라인으로 실행했다.

## 실제 브라우저 확인

- `http://127.0.0.1:8000/game/`에서 오류 overlay 없이 5개 checkbox가 모두 checked로 렌더됐다.
- 초기 화면에서 서로 다른 색과 깊이를 가진 코드 도형 3레이어가 실제로 보였다.
- parallax를 끄면 도형이 사라지고 단색 하늘이 남았으며, 다시 켜면 3레이어가 복귀했다.
- 나머지 네 블럭의 정확한 프레임 경계와 stale-state 방지는 위 결정론적 mock-browser probe로 검증했다.

## 최종 검증

- `node --check`: `game/main.js`와 `game/feel/*.js` 총 6/6 성공.
- `python -m pytest -q`: `109 passed in 4.79s`.
- source contract: Space/Tab, `window.feelToggles`, parallax diagnostics, `buffer-land` 경로 확인.
- 컨트롤러가 실제 Browser에서 Space/Tab을 1.2초 간격으로 자동 조작하며 누적 60초 soak를 수행했다. 두 30초 구간 모두 checkbox 5개가 true로 유지됐고 error overlay는 `display: none`이었으며, 중간 reset 이후에도 3-layer 렌더와 입력이 계속 동작했다.

## 남은 우려

- 러너가 읽는 현재 hero는 합성 placeholder이므로 실제 AI 캐릭터의 미세한 squash/stretch 체감과 시각 품질은 최종 실물 생성·30초 검수에서 사람 피드백을 받는다.
