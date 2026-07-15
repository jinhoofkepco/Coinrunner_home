### Task 7: 웹 러너 2 — 러너 코어 (물리·플랫폼·상태머신·점수)

**Files:**
- Modify: `game/main.js` (부트 구간 전면 교체 — 아래 전체 코드)

**Interfaces:**
- Consumes: Task 6의 `loadAtlas/Animator/drawFrame/showError` (수정 없음).
- Produces: 필 블럭이 끼어들 훅 지점 — `player{x,y,vy,grounded,holding}`, `startJump()`, `update()` 내 중력 적용부, `land()`/`jumpOff` 이벤트. Task 8이 이 지점에 feel 모듈을 연결한다. 물리 상수(프레임 단위): `RUN_SPEED=3.6`, `GRAVITY=0.55`, `JUMP_VY=-10`, `MAX_FALL=12`.

- [ ] **Step 1: main.js의 `// ---- 부트` 이하 전체를 다음으로 교체**

```javascript
// ---- 러너 코어 ----
const RUN_SPEED = 3.6;      // px/프레임 (60fps 기준)
const GRAVITY = 0.55;
const JUMP_VY = -10;
const MAX_FALL = 12;
const GROUND_Y = 384;
const PLAYER_HALF_W = 10;   // 발 판정 AABB 반폭

function makeRng(seed) {                 // 결정적 LCG — 리셋 시 같은 맵
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

function makePlatforms() {
  const rng = makeRng(20260714);
  const segs = [{ x: -200, w: 900 }];    // 시작 안전지대
  return {
    segs, rng,
    ensure(untilX) {
      let last = this.segs[this.segs.length - 1];
      while (last.x + last.w < untilX) {
        const gap = 50 + this.rng() * 60;        // 50~110px 구멍
        const w = 180 + this.rng() * 220;        // 180~400px 발판
        last = { x: last.x + last.w + gap, w };
        this.segs.push(last);
      }
    },
    onGround(x) {
      return this.segs.some(s => x >= s.x - PLAYER_HALF_W && x <= s.x + s.w + PLAYER_HALF_W);
    },
  };
}

async function boot() {
  let atlas;
  try { atlas = await loadAtlas(ATLAS_URL); }
  catch (e) { showError(e.message); return; }

  const anim = new Animator(atlas);
  const platforms = makePlatforms();
  const player = { x: 80, y: GROUND_Y, vy: 0, grounded: true, holding: false };
  let started = false, score = 0, best = 0, cameraX = 0;
  let jumpQueued = false;

  function reset() {
    best = Math.max(best, score);
    score = 0; started = false;
    player.x = 80; player.y = GROUND_Y; player.vy = 0; player.grounded = true;
    platforms.segs.length = 1;
    platforms.segs[0] = { x: -200, w: 900 };
    Object.assign(platforms, { rng: makeRng(20260714) });
  }

  function startJump() {
    player.vy = JUMP_VY;
    player.grounded = false;
  }

  addEventListener("keydown", e => {
    if (e.repeat) return;
    if (e.code === "Space" || e.code === "ArrowUp") { press(); e.preventDefault(); }
  });
  addEventListener("keyup", e => {
    if (e.code === "Space" || e.code === "ArrowUp") player.holding = false;
  });
  canvas.addEventListener("pointerdown", press);
  addEventListener("pointerup", () => { player.holding = false; });
  function press() {
    player.holding = true;
    if (!started) { started = true; return; }
    jumpQueued = true;
  }

  function update() {
    if (started) player.x += RUN_SPEED;
    platforms.ensure(player.x + 2000);
    score = Math.max(score, Math.floor((player.x - 80) / 10));

    if (jumpQueued) {
      jumpQueued = false;
      if (player.grounded) startJump();
    }

    player.vy = Math.min(player.vy + GRAVITY, MAX_FALL);
    const prevY = player.y;
    player.y += player.vy;

    const over = platforms.onGround(player.x);
    if (player.vy >= 0 && prevY <= GROUND_Y && player.y >= GROUND_Y && over) {
      player.y = GROUND_Y; player.vy = 0;
      player.grounded = true;
    } else if (!over || player.y < GROUND_Y) {
      player.grounded = false;
    }
    if (player.y > canvas.height + 120) reset();

    cameraX = player.x - 160;
    anim.set(!started ? "idle" : (player.grounded ? "run" : "jump"));
    anim.tick();
  }

  function render() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#3e8948";
    for (const s of platforms.segs) {
      const sx = s.x - cameraX;
      if (sx + s.w < 0 || sx > canvas.width) continue;
      ctx.fillRect(sx, GROUND_Y, s.w, canvas.height - GROUND_Y);
    }
    drawFrame(atlas, anim.frame(), player.x - cameraX, player.y);
    ctx.fillStyle = "#fff";
    ctx.font = "16px monospace";
    ctx.fillText(`거리 ${score}  최고 ${best}` + (started ? "" : "  — 눌러서 시작"), 16, 28);
  }

  // 60fps 고정 타임스텝(accumulator) — 필 파라미터가 프레임 단위이므로 필수
  let acc = 0, prev = performance.now();
  function loop(now) {
    acc += Math.min(now - prev, 100); prev = now;
    while (acc >= 1000 / 60) { update(); acc -= 1000 / 60; }
    render();
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
}
boot();
```

- [ ] **Step 2: 브라우저 검증**

`http://localhost:8000/game/` 새로고침 후:
- 시작 전 idle → 첫 입력에 달리기 시작, run 애니메이션
- 스페이스로 점프(공중에서 jump 애니메이션, 착지 후 run 복귀)
- 구멍에 떨어지면 리셋되고 `최고` 점수 유지
- 1분 플레이해도 프레임 드랍/콘솔 에러 없음
Expected: 위 4가지 모두 확인

---

