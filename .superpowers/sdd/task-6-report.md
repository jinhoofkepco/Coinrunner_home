# Task 6 구현 보고서 — 웹 러너 atlas loader + error overlay + idle

## 생산 파일과 인터페이스

- `game/index.html`
  - `#game` 800×450 canvas, `#error-overlay`, `#feel-panel` DOM 계약을 제공한다.
  - 바닐라 ES module `main.js`만 로드하며 외부 라이브러리나 빌드 단계가 없다.
- `game/main.js`
  - `validateAtlas(data)`: PIPELINE §3 v0.1 스키마를 검증하고 구체적인 `Error`를 던진다.
  - `loadAtlas(url) -> Promise<{data,image,frameMap}>`: 같은 origin의 http/https atlas만 fetch하고, 검증 뒤 이미지의 `naturalWidth/naturalHeight`와 `meta.size`를 대조한다.
  - `Animator`: `set(name, restart)`, `tick()`, `frame()`을 제공하고 60fps 프레임 단위로 재생한다. unset/empty/unknown 상태는 명시적 오류다.
  - `drawFrame(...)`, `showError(msg)`를 export한다.
  - 기본 atlas는 `../assets/approved/hero/atlas.json`; `?atlas=<relative-url>`은 테스트용 override다. scheme URL, data/javascript, protocol-relative/cross-origin URL은 거부한다.
  - `window.__gameForge`에 `status`(`loading|ready|error`), `atlas`, `animator`, `atlasUrl`, `error` 진단 상태를 노출한다.
  - boot 및 requestAnimationFrame callback 예외는 `error` 상태와 overlay로 종료하고 다음 frame을 예약하지 않는다.

## 검증 계약

`validateAtlas`는 다음을 렌더 전에 차단한다.

- 최상위/meta 및 각 v0.1 구조의 키, object/array/string/boolean 타입
- 안전한 image basename, 양의 안전 정수 size/frameSize/fps, 비어 있지 않은 generator
- frame id 형식·중복, rect 정수/양수·frameSize 일치·시트 범위, pivot 유한 숫자 0..1
- 필수 idle/run/jump와 4/8/4 counts, 0부터 연속된 animation별 frame id
- 없는 frame 참조 및 animation 내/간 중복 참조, 비어 있는 animation

## 수행한 정적 검증

- `node --check game/main.js` — exit 0.
- Node ES module 인라인 probe — 승인 atlas가 `validateAtlas` 통과; unset Animator 오류; idle 10 tick 후 `idle_1`; `../hero.png` basename 거부. exit 0.
- Pillow 대조 — 승인 `hero.png` 실제 크기와 `meta.size`가 모두 `1024x384`; exit 0.
- DOM/API 정적 검색 — canvas/overlay/feel-panel 및 `validateAtlas/loadAtlas/Animator/__gameForge/naturalWidth/requestAnimationFrame` 존재 확인.
- PIPELINE §6.6에 따라 JS 유닛테스트 파일은 추가하지 않았다.

## 컨트롤러가 실제 브라우저에서 확인할 항목

1. GameForge 루트에서 로컬 서버를 열고 `http://localhost:8000/game/` 접속: idle이 재생되고 console error가 없으며 `window.__gameForge.status === "ready"`인지 확인한다.
2. `http://localhost:8000/game/?atlas=../assets/approved/none/atlas.json` 접속: 붉은 overlay에 `HTTP 404`, `window.__gameForge.status === "error"`, animation loop 종료를 확인한다.
3. `?atlas=data:text/plain,bad`와 `?atlas=https://example.com/atlas.json`이 fetch 전에 상대/same-origin 정책 오류 overlay로 끝나는지 확인한다.

## 남은 우려

- Task 6의 임시 `requestAnimationFrame` 루프는 refresh rate에 따라 속도가 달라질 수 있다. Task 7에서 고정 60 fps accumulator로 교체한다.

## 컨트롤러 브라우저 acceptance (2026-07-14)

- 저장소 루트를 `http://127.0.0.1:8000`으로 제공하고 in-app Browser에서 `/game/`을 열었다.
- 정상 경로: 800x450 canvas에 승인된 합성 hero와 지면이 실제로 렌더됐고 `#error-overlay`는 `display: none`이었다.
- 누락 atlas 경로: `?atlas=../assets/approved/none/atlas.json`에서 해석된 URL, `HTTP 404`, 복구 안내가 포함된 alert overlay가 실제로 표시됐다.
- 안전하지 않은 override 경로: `?atlas=https%3A%2F%2Fexample.com%2Fatlas.json`은 fetch 전에 거부됐고 안전한 상대 URL 오류 overlay가 표시됐다.
- `/game/`으로 복귀한 뒤 overlay는 다시 `display: none`이었고 idle 장면이 렌더됐다.
