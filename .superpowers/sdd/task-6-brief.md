### Task 6: 웹 러너 1 — 아틀라스 로더 + 에러 오버레이 + idle 재생

**Files:**
- Create: `game/index.html`
- Create: `game/main.js`

**Interfaces:**
- Consumes: `assets/approved/hero/atlas.json` (Task 5 산출).
- Produces: `loadAtlas(url) -> Promise<{data, image, frameMap}>`, `Animator` 클래스(`set(name)`, `tick()`, `frame()`), `showError(msg)` — Task 7이 이 구조 위에 게임 루프를 얹는다. index.html의 DOM 계약: `#game`(canvas 800×450), `#error-overlay`, `#feel-panel`.

- [ ] **Step 1: index.html 작성**

`game/index.html`:
```html
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>GameForge 러너 v0.1</title>
<style>
  body { margin:0; background:#1a1c2c; display:flex; flex-direction:column;
         align-items:center; font-family:sans-serif; color:#eee; }
  h1 { font-size:16px; margin:12px 0 8px; }
  #wrap { position:relative; }
  canvas { background:#7ec0ee; image-rendering:pixelated; }
  #error-overlay { display:none; position:absolute; inset:0; background:rgba(20,0,0,.88);
    color:#ff9a9a; padding:24px; white-space:pre-wrap; font:14px/1.6 monospace; }
  #feel-panel { margin:10px 0; display:flex; gap:14px; font-size:13px; }
  #feel-panel label { user-select:none; cursor:pointer; }
</style>
</head>
<body>
<h1>GameForge 러너 v0.1 — 스페이스/탭·클릭 = 점프</h1>
<div id="wrap">
  <canvas id="game" width="800" height="450"></canvas>
  <div id="error-overlay"></div>
</div>
<div id="feel-panel"></div>
<script type="module" src="main.js"></script>
</body>
</html>
```

- [ ] **Step 2: main.js (로더 + idle 씬) 작성**

`game/main.js`:
```javascript
// GameForge 러너 v0.1 — 아틀라스 규격(PIPELINE.md §3)만 읽는다. 생성 수단과 무관.
const ATLAS_URL = "../assets/approved/hero/atlas.json";

const canvas = document.getElementById("game");
const ctx = canvas.getContext("2d");
ctx.imageSmoothingEnabled = false;

export function showError(msg) {
  const el = document.getElementById("error-overlay");
  el.textContent = "아틀라스 로드 실패\n\n" + msg +
    "\n\n확인: GameForge 루트에서 `python -m http.server 8000` 실행 후 " +
    "http://localhost:8000/game/ 로 접속했는지, forge promote를 했는지.";
  el.style.display = "block";
}

export async function loadAtlas(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} — ${url}`);
  const data = await res.json();
  for (const key of ["meta", "frames", "animations"])
    if (!(key in data)) throw new Error(`atlas.json에 "${key}" 필드 없음`);
  if (!data.meta.image || !data.meta.frameSize)
    throw new Error("meta.image / meta.frameSize 없음");
  const frameMap = new Map(data.frames.map(f => [f.id, f]));
  for (const [name, anim] of Object.entries(data.animations))
    for (const fid of anim.frames)
      if (!frameMap.has(fid)) throw new Error(`애니메이션 ${name}이 없는 프레임 ${fid} 참조`);
  const base = url.slice(0, url.lastIndexOf("/") + 1);
  const image = await new Promise((ok, bad) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = () => bad(new Error("시트 이미지 로드 실패: " + data.meta.image));
    img.src = base + data.meta.image;
  });
  return { data, image, frameMap };
}

export class Animator {
  constructor(atlas) { this.atlas = atlas; this.name = null; this.t = 0; }
  set(name, restart = false) {
    if (this.name === name && !restart) return;
    this.name = name; this.t = 0;
  }
  tick() { this.t += 1; }
  frame() {
    const anim = this.atlas.data.animations[this.name];
    const step = 60 / anim.fps;                       // 프레임 단위(60fps 고정)
    let i = Math.floor(this.t / step);
    i = anim.loop ? i % anim.frames.length
                  : Math.min(i, anim.frames.length - 1);
    return this.atlas.frameMap.get(anim.frames[i]);
  }
}

export function drawFrame(atlas, f, x, feetY, sx = 1, sy = 1) {
  const w = f.rect.w * sx, h = f.rect.h * sy;
  ctx.drawImage(atlas.image, f.rect.x, f.rect.y, f.rect.w, f.rect.h,
                x - w * f.pivot.x, feetY - h * f.pivot.y, w, h);
}

// ---- 부트: 이번 태스크는 idle 재생까지 ----
async function boot() {
  let atlas;
  try { atlas = await loadAtlas(ATLAS_URL); }
  catch (e) { showError(e.message); return; }
  const anim = new Animator(atlas);
  anim.set("idle");
  const groundY = 384;
  function loop() {
    anim.tick();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#3e8948";
    ctx.fillRect(0, groundY, canvas.width, canvas.height - groundY);
    drawFrame(atlas, anim.frame(), 160, groundY);
    requestAnimationFrame(loop);
  }
  loop();
}
boot();
```

- [ ] **Step 3: 브라우저 검증 — 정상 경로**

Run(백그라운드): `cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python -m http.server 8000`
브라우저에서 `http://localhost:8000/game/` 접속.
Expected: 하늘색 캔버스 + 초록 바닥 위에서 데모 캐릭터가 idle 애니메이션(숨쉬기 bob)으로 재생. 콘솔 에러 없음.

- [ ] **Step 4: 브라우저 검증 — 에러 경로**

`main.js`의 `ATLAS_URL`을 임시로 `"../assets/approved/none/atlas.json"`으로 바꿨다가 새로고침.
Expected: 붉은 오버레이에 `HTTP 404` 메시지. 확인 후 **원상 복구**.

---

