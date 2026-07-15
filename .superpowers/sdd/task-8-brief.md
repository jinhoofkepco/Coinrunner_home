### Task 8: 웹 러너 3 — 필 블럭 5종 + 디버그 토글 패널

**Files:**
- Create: `game/feel/variableJump.js`
- Create: `game/feel/coyote.js`
- Create: `game/feel/jumpBuffer.js`
- Create: `game/feel/squashStretch.js`
- Create: `game/feel/parallax.js`
- Modify: `game/main.js`

**Interfaces:**
- Consumes: Task 7의 훅 지점.
- Produces: PIPELINE.md §4의 블럭 사전 구현. 각 파일 1블럭, 파라미터 기본값은 §4 표와 동일. `window.feelToggles = {variableJump, coyote, jumpBuffer, squashStretch, parallax}` (모두 기본 true, `#feel-panel` 체크박스와 양방향).

- [ ] **Step 1: 필 블럭 5개 파일 작성**

`game/feel/variableJump.js`:
```javascript
// 가변 점프: 누르는 시간이 점프 높이가 된다 — 버튼이 아날로그처럼 느껴지는 트릭.
// 상승 중 버튼을 떼면 중력을 releaseMul배로 — 짧게 톡=경쾌한 소점프, 꾹=시원한 대점프.
export function createVariableJump({ holdMul = 1.0, releaseMul = 3.0 } = {}) {
  return {
    gravityMul(holding, vy) {
      return vy < 0 && !holding ? releaseMul : holdMul;
    },
  };
}
```

`game/feel/coyote.js`:
```javascript
// Coyote Time: 발판 끝에서 떨어진 뒤에도 frames 프레임 동안 점프를 받아준다.
// "분명 눌렀는데"라는 억울함 제거 — 플레이어는 자신이 늦은 걸 모른다. (마리오, 셀레스트)
export function createCoyote({ frames = 6 } = {}) {
  return {
    t: 0,
    tick(grounded) { this.t = grounded ? frames : Math.max(0, this.t - 1); },
    canJump() { return this.t > 0; },
    consume() { this.t = 0; },           // 점프 직후 이중 점프 방지
  };
}
```

`game/feel/jumpBuffer.js`:
```javascript
// Jump Buffering: 착지 직전 입력을 frames 프레임 기억했다가 착지 순간 실행.
// 연속 점프가 리듬을 탄다.
export function createJumpBuffer({ frames = 6 } = {}) {
  return {
    t: 0,
    press() { this.t = frames; },
    tick() { this.t = Math.max(0, this.t - 1); },
    consume() { if (this.t > 0) { this.t = 0; return true; } return false; },
  };
}
```

`game/feel/squashStretch.js`:
```javascript
// Squash & Stretch: 도약 시 세로로 늘고(0.8,1.2) 착지 시 가로로 눌린다(1.25,0.75).
// 프레임 추가 없이 코드만으로 생동감을 만드는 고전 기법.
export function createSquashStretch({ jump = [0.8, 1.2], land = [1.25, 0.75],
                                      recoverFrames = 8 } = {}) {
  return {
    from: [1, 1], t: 0, recoverFrames,
    onJump() { this.from = jump; this.t = recoverFrames; },
    onLand() { this.from = land; this.t = recoverFrames; },
    tick() { this.t = Math.max(0, this.t - 1); },
    scale() {
      const k = this.t / this.recoverFrames;      // 1→0으로 복원
      return [1 + (this.from[0] - 1) * k, 1 + (this.from[1] - 1) * k];
    },
  };
}
```

`game/feel/parallax.js`:
```javascript
// Parallax: 배경 레이어가 서로 다른 속도로 흐르면 평면이 공간이 된다.
// 배경은 코드 생성 도형 — 에셋 파이프라인 범위 밖(PIPELINE.md §6.4).
export function createParallax({ layers = [
  { speed: 0.2, color: "#9ad1f5", height: 130, period: 340, bump: 90 },
  { speed: 0.5, color: "#5e9e6c", height: 90, period: 220, bump: 60 },
] } = {}) {
  return {
    draw(ctx, cameraX, w, groundY) {
      for (const L of layers) {
        ctx.fillStyle = L.color;
        const shift = (cameraX * L.speed) % L.period;
        for (let x = -L.period; x < w + L.period; x += L.period) {
          const bx = x - shift;
          ctx.beginPath();                       // 둔덕(반원 스카이라인)
          ctx.moveTo(bx, groundY);
          ctx.quadraticCurveTo(bx + L.period / 2, groundY - L.height - L.bump,
                               bx + L.period, groundY);
          ctx.fill();
        }
      }
    },
  };
}
```

- [ ] **Step 2: main.js에 필 블럭 통합 — 정확한 편집 4곳**

편집 A — 파일 최상단 `const ATLAS_URL` 위에 import 추가:
```javascript
import { createVariableJump } from "./feel/variableJump.js";
import { createCoyote } from "./feel/coyote.js";
import { createJumpBuffer } from "./feel/jumpBuffer.js";
import { createSquashStretch } from "./feel/squashStretch.js";
import { createParallax } from "./feel/parallax.js";
```
(주의: `main.js`가 `export`를 쓰므로 이미 모듈 — import 문 유효)

편집 B — `boot()` 안 `const player = ...` 아래에 블럭 인스턴스 + 토글 패널:
```javascript
  const vj = createVariableJump();
  const coyote = createCoyote();
  const buffer = createJumpBuffer();
  const squash = createSquashStretch();
  const parallax = createParallax();
  const toggles = window.feelToggles = {
    variableJump: true, coyote: true, jumpBuffer: true,
    squashStretch: true, parallax: true,
  };
  const panel = document.getElementById("feel-panel");
  for (const key of Object.keys(toggles)) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox"; box.checked = true;
    box.onchange = () => { toggles[key] = box.checked; };
    label.append(box, " " + key);
    panel.append(label);
  }
```

편집 C — 입력/점프 로직 교체.
`function press() { ... }` 를:
```javascript
  function press() {
    player.holding = true;
    if (!started) { started = true; return; }
    if (toggles.jumpBuffer) buffer.press();
    else jumpQueued = true;
  }
```
`update()` 안 `if (jumpQueued) { jumpQueued = false; if (player.grounded) startJump(); }` 를:
```javascript
    buffer.tick();
    coyote.tick(player.grounded);
    const wantJump = toggles.jumpBuffer
      ? (player.grounded || (toggles.coyote && coyote.canJump())) && buffer.consume()
      : (jumpQueued && (player.grounded || (toggles.coyote && coyote.canJump())));
    jumpQueued = false;
    if (wantJump) startJump();
```
`function startJump() { ... }` 를:
```javascript
  function startJump() {
    player.vy = JUMP_VY;
    player.grounded = false;
    coyote.consume();
    squash.onJump();
  }
```
`update()`의 중력 줄 `player.vy = Math.min(player.vy + GRAVITY, MAX_FALL);` 을:
```javascript
    const gMul = toggles.variableJump ? vj.gravityMul(player.holding, player.vy) : 1;
    player.vy = Math.min(player.vy + GRAVITY * gMul, MAX_FALL);
```
착지 스냅 블록 `player.y = GROUND_Y; player.vy = 0; player.grounded = true;` 을:
```javascript
      if (!player.grounded) squash.onLand();
      player.y = GROUND_Y; player.vy = 0;
      player.grounded = true;
```
`anim.tick();` 바로 아래에 `squash.tick();` 추가.

편집 D — `render()` 교체.
`ctx.clearRect(...)` 바로 아래에:
```javascript
    if (toggles.parallax) parallax.draw(ctx, cameraX, canvas.width, GROUND_Y);
```
`drawFrame(atlas, anim.frame(), player.x - cameraX, player.y);` 을:
```javascript
    const [ssx, ssy] = toggles.squashStretch ? squash.scale() : [1, 1];
    drawFrame(atlas, anim.frame(), player.x - cameraX, player.y, ssx, ssy);
```

- [ ] **Step 3: 브라우저 검증 — 필 비교 샘플러**

`http://localhost:8000/game/` 새로고침 후 각각 확인:
1. **variableJump**: 스페이스 짧게 톡 → 소점프, 꾹 → 대점프. 끄면 항상 같은 높이.
2. **coyote**: 발판 끝을 살짝 지나서 점프해도 성공. 끄면 즉시 낙하.
3. **jumpBuffer**: 착지 직전에 미리 눌러도 착지 순간 점프. 끄면 무시됨.
4. **squashStretch**: 도약 시 세로 늘어남/착지 시 눌림. 끄면 스케일 고정.
5. **parallax**: 배경 둔덕 2겹이 다른 속도로 흐름. 끄면 하늘색 단색.
Expected: 5가지 모두 토글 on/off 차이가 눈에 보임. 콘솔 에러 없음.

---

