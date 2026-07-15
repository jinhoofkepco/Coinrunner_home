// GameForge 러너 v0.1 — 아틀라스 규격(PIPELINE.md §3)만 읽는다. 생성 수단과 무관.
import { createVariableJump } from "./feel/variableJump.js";
import { createCoyote } from "./feel/coyote.js";
import { createJumpBuffer } from "./feel/jumpBuffer.js";
import { createSquashStretch } from "./feel/squashStretch.js";
import { createParallax } from "./feel/parallax.js";

const ATLAS_URL = "../assets/approved/hero/atlas.json";
const STANDARD_ANIMATION_COUNTS = Object.freeze({ idle: 4, run: 8, jump: 4 });
const REQUIRED_TOP_KEYS = Object.freeze(["meta", "frames", "animations"]);
const REQUIRED_META_KEYS = Object.freeze(["image", "size", "frameSize", "generator"]);
const SAFE_IMAGE_BASENAME = /^(?!\.{1,2}$)[A-Za-z0-9][A-Za-z0-9._-]*$/;
const SAFE_ANIMATION_NAME = /^[A-Za-z][A-Za-z0-9_-]*$/;
const SAFE_FRAME_ID = /^[A-Za-z][A-Za-z0-9_-]*_(?:0|[1-9]\d*)$/;

const canvas = typeof document === "undefined" ? null : document.getElementById("game");
const ctx = canvas?.getContext?.("2d") ?? null;
if (ctx) ctx.imageSmoothingEnabled = false;

const bootState = {
  status: "loading",
  atlas: null,
  animator: null,
  runtime: null,
  atlasUrl: null,
  error: null,
};
if (typeof window !== "undefined") window.__gameForge = bootState;

function atlasError(path, detail) {
  throw new Error(`atlas.json ${path}: ${detail}`);
}

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function assertRecord(value, path) {
  if (!isRecord(value)) atlasError(path, "객체여야 함");
}

function assertExactKeys(value, expected, path) {
  assertRecord(value, path);
  const actual = Object.keys(value);
  const missing = expected.filter((key) => !Object.prototype.hasOwnProperty.call(value, key));
  if (missing.length) atlasError(path, `필수 키 없음: ${missing.join(", ")}`);
  const unexpected = actual.filter((key) => !expected.includes(key));
  if (unexpected.length) atlasError(path, `허용되지 않은 키: ${unexpected.join(", ")}`);
}

function assertPositiveInteger(value, path) {
  if (!Number.isSafeInteger(value) || value <= 0) {
    atlasError(path, `양의 정수여야 함 (받은 값: ${String(value)})`);
  }
}

function assertNonNegativeInteger(value, path) {
  if (!Number.isSafeInteger(value) || value < 0) {
    atlasError(path, `0 이상의 정수여야 함 (받은 값: ${String(value)})`);
  }
}

function assertNormalizedNumber(value, path) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1) {
    atlasError(path, `0..1 범위의 유한한 숫자여야 함 (받은 값: ${String(value)})`);
  }
}

/**
 * PIPELINE.md §3의 v0.1 아틀라스 계약을 검증한다.
 * 성공하면 같은 data를 반환하고, 실패하면 위치가 포함된 Error를 던진다.
 */
export function validateAtlas(data) {
  assertExactKeys(data, REQUIRED_TOP_KEYS, "최상위");
  assertExactKeys(data.meta, REQUIRED_META_KEYS, "meta");

  if (typeof data.meta.image !== "string" || !SAFE_IMAGE_BASENAME.test(data.meta.image)) {
    atlasError("meta.image", "경로 구분자 없는 안전한 basename이어야 함");
  }
  if (typeof data.meta.generator !== "string" || data.meta.generator.trim() === "") {
    atlasError("meta.generator", "비어 있지 않은 문자열이어야 함");
  }

  assertExactKeys(data.meta.size, ["w", "h"], "meta.size");
  assertPositiveInteger(data.meta.size.w, "meta.size.w");
  assertPositiveInteger(data.meta.size.h, "meta.size.h");
  assertExactKeys(data.meta.frameSize, ["w", "h"], "meta.frameSize");
  assertPositiveInteger(data.meta.frameSize.w, "meta.frameSize.w");
  assertPositiveInteger(data.meta.frameSize.h, "meta.frameSize.h");
  if (data.meta.frameSize.w > data.meta.size.w || data.meta.frameSize.h > data.meta.size.h) {
    atlasError("meta.frameSize", "시트 크기 meta.size를 넘을 수 없음");
  }

  if (!Array.isArray(data.frames)) atlasError("frames", "배열이어야 함");
  if (data.frames.length === 0) atlasError("frames", "비어 있을 수 없음");

  const frameMap = new Map();
  data.frames.forEach((frame, index) => {
    const path = `frames[${index}]`;
    assertExactKeys(frame, ["id", "rect", "pivot"], path);
    if (typeof frame.id !== "string" || !SAFE_FRAME_ID.test(frame.id)) {
      atlasError(`${path}.id`, '"<anim>_<n>" 형식이어야 함 (n은 0부터)');
    }
    if (frameMap.has(frame.id)) atlasError(`${path}.id`, `중복 프레임 id "${frame.id}"`);

    assertExactKeys(frame.rect, ["x", "y", "w", "h"], `${path}.rect`);
    assertNonNegativeInteger(frame.rect.x, `${path}.rect.x`);
    assertNonNegativeInteger(frame.rect.y, `${path}.rect.y`);
    assertPositiveInteger(frame.rect.w, `${path}.rect.w`);
    assertPositiveInteger(frame.rect.h, `${path}.rect.h`);
    if (frame.rect.w !== data.meta.frameSize.w || frame.rect.h !== data.meta.frameSize.h) {
      atlasError(
        `${path}.rect`,
        `크기 ${frame.rect.w}x${frame.rect.h}가 meta.frameSize ` +
          `${data.meta.frameSize.w}x${data.meta.frameSize.h}와 다름`,
      );
    }
    if (
      frame.rect.x > data.meta.size.w - frame.rect.w ||
      frame.rect.y > data.meta.size.h - frame.rect.h
    ) {
      atlasError(
        `${path}.rect`,
        `시트 범위 ${data.meta.size.w}x${data.meta.size.h} 밖으로 나감`,
      );
    }

    assertExactKeys(frame.pivot, ["x", "y"], `${path}.pivot`);
    assertNormalizedNumber(frame.pivot.x, `${path}.pivot.x`);
    assertNormalizedNumber(frame.pivot.y, `${path}.pivot.y`);
    frameMap.set(frame.id, frame);
  });

  assertRecord(data.animations, "animations");
  for (const [name, expectedCount] of Object.entries(STANDARD_ANIMATION_COUNTS)) {
    if (!Object.prototype.hasOwnProperty.call(data.animations, name)) {
      atlasError("animations", `필수 애니메이션 "${name}" 없음`);
    }
    const animation = data.animations[name];
    if (!isRecord(animation) || !Array.isArray(animation.frames)) {
      atlasError(`animations.${name}.frames`, "배열이어야 함");
    }
    if (animation.frames.length !== expectedCount) {
      atlasError(
        `animations.${name}.frames`,
        `표준 프레임 수 ${expectedCount}개여야 함 (받은 값: ${animation.frames.length})`,
      );
    }
  }

  const referencedBy = new Map();
  for (const [name, animation] of Object.entries(data.animations)) {
    const path = `animations.${name}`;
    if (!SAFE_ANIMATION_NAME.test(name)) {
      atlasError(path, "애니메이션 이름은 영문자로 시작하는 안전한 이름이어야 함");
    }
    assertExactKeys(animation, ["frames", "fps", "loop"], path);
    if (!Array.isArray(animation.frames)) atlasError(`${path}.frames`, "배열이어야 함");
    if (animation.frames.length === 0) atlasError(`${path}.frames`, "비어 있을 수 없음");
    assertPositiveInteger(animation.fps, `${path}.fps`);
    if (typeof animation.loop !== "boolean") atlasError(`${path}.loop`, "boolean이어야 함");

    for (let index = 0; index < animation.frames.length; index += 1) {
      const frameId = animation.frames[index];
      if (typeof frameId !== "string" || frameId === "") {
        atlasError(`${path}.frames[${index}]`, "비어 있지 않은 프레임 id 문자열이어야 함");
      }
      if (!frameMap.has(frameId)) {
        atlasError(`${path}.frames[${index}]`, `없는 프레임 "${frameId}" 참조`);
      }
      if (referencedBy.has(frameId)) {
        atlasError(
          `${path}.frames[${index}]`,
          `프레임 "${frameId}" 중복 참조 (먼저 참조: ${referencedBy.get(frameId)})`,
        );
      }
      referencedBy.set(frameId, `${path}.frames`);
    }

    const frameIds = new Set(animation.frames);
    for (let index = 0; index < animation.frames.length; index += 1) {
      const expectedId = `${name}_${index}`;
      if (!frameIds.has(expectedId)) {
        atlasError(`${path}.frames`, `0부터 연속된 id "${expectedId}"가 필요함`);
      }
    }
  }

  return data;
}

function pageBaseUrl() {
  if (typeof document !== "undefined" && document.baseURI) return document.baseURI;
  if (typeof location !== "undefined" && location.href) return location.href;
  return "http://localhost/";
}

function pageOrigin() {
  if (typeof location !== "undefined" && /^https?:$/.test(location.protocol)) {
    return location.origin;
  }
  return new URL(pageBaseUrl()).origin;
}

function resolveSameOriginHttpUrl(value, label) {
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(`${label}: 비어 있지 않은 URL 문자열이어야 함`);
  }
  let resolved;
  try {
    resolved = new URL(value, pageBaseUrl());
  } catch {
    throw new Error(`${label}: 올바른 URL이 아님`);
  }
  if (resolved.protocol !== "http:" && resolved.protocol !== "https:") {
    throw new Error(`${label}: http/https URL만 허용됨`);
  }
  if (resolved.origin !== pageOrigin()) {
    throw new Error(`${label}: 현재 origin과 같은 URL만 허용됨`);
  }
  return resolved;
}

function atlasUrlFromQuery() {
  if (typeof location === "undefined") return ATLAS_URL;
  const params = new URLSearchParams(location.search);
  const overrides = params.getAll("atlas");
  if (overrides.length === 0) return ATLAS_URL;
  if (overrides.length > 1) throw new Error("atlas override는 한 번만 지정할 수 있음");

  const raw = overrides[0];
  if (
    raw === "" ||
    raw !== raw.trim() ||
    /[\\\u0000-\u001f\u007f]/.test(raw) ||
    /^[A-Za-z][A-Za-z0-9+.-]*:/.test(raw) ||
    raw.startsWith("//")
  ) {
    throw new Error("atlas override는 안전한 상대 URL이어야 함");
  }
  return resolveSameOriginHttpUrl(raw, "atlas override").href;
}

function errorMessage(error) {
  if (error instanceof Error && error.message) return error.message;
  return String(error);
}

export function showError(msg) {
  const el = typeof document === "undefined" ? null : document.getElementById("error-overlay");
  const detail = errorMessage(msg);
  if (!el) {
    console.error("아틀라스 로드 실패", detail);
    return;
  }
  el.textContent =
    "아틀라스 로드 실패\n\n" +
    detail +
    "\n\n확인: GameForge 루트에서 `python -m http.server 8000` 실행 후 " +
    "http://localhost:8000/game/ 로 접속했는지, forge promote를 했는지.";
  el.style.display = "block";
}

export async function loadAtlas(url) {
  const requestUrl = resolveSameOriginHttpUrl(url, "atlas URL");
  let response;
  try {
    response = await fetch(requestUrl.href);
  } catch (error) {
    throw new Error(`atlas.json 요청 실패 — ${errorMessage(error)}`);
  }
  if (!response.ok) throw new Error(`HTTP ${response.status} — ${requestUrl.href}`);

  const responseUrl = resolveSameOriginHttpUrl(response.url || requestUrl.href, "atlas 응답 URL");
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error(`atlas.json JSON 파싱 실패 — ${errorMessage(error)}`);
  }
  validateAtlas(data);

  const frameMap = new Map(data.frames.map((frame) => [frame.id, frame]));
  const imageUrl = new URL(data.meta.image, responseUrl);
  const image = await new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`시트 이미지 로드 실패: ${data.meta.image}`));
    img.src = imageUrl.href;
  });
  if (image.naturalWidth !== data.meta.size.w || image.naturalHeight !== data.meta.size.h) {
    throw new Error(
      `시트 이미지 크기 ${image.naturalWidth}x${image.naturalHeight}가 ` +
        `meta.size ${data.meta.size.w}x${data.meta.size.h}와 다름`,
    );
  }
  return { data, image, frameMap };
}

export class Animator {
  constructor(atlas) {
    if (!atlas || !atlas.data || !(atlas.frameMap instanceof Map)) {
      throw new Error("Animator: 검증된 atlas와 frameMap이 필요함");
    }
    this.atlas = atlas;
    this.name = null;
    this.t = 0;
  }

  set(name, restart = false) {
    if (typeof name !== "string" || name.trim() === "") {
      throw new Error("Animator.set: 애니메이션 이름이 비어 있음");
    }
    if (!Object.prototype.hasOwnProperty.call(this.atlas.data.animations, name)) {
      throw new Error(`Animator.set: 알 수 없는 애니메이션 "${name}"`);
    }
    const animation = this.atlas.data.animations[name];
    if (!Array.isArray(animation.frames) || animation.frames.length === 0) {
      throw new Error(`Animator.set: 애니메이션 "${name}"의 frames가 비어 있음`);
    }
    if (this.name === name && !restart) return;
    this.name = name;
    this.t = 0;
  }

  current(operation) {
    if (this.name === null) throw new Error(`Animator.${operation}: 애니메이션이 설정되지 않음`);
    const animation = this.atlas.data.animations[this.name];
    if (!animation) throw new Error(`Animator.${operation}: 알 수 없는 애니메이션 "${this.name}"`);
    if (!Array.isArray(animation.frames) || animation.frames.length === 0) {
      throw new Error(`Animator.${operation}: 애니메이션 "${this.name}"의 frames가 비어 있음`);
    }
    return animation;
  }

  tick() {
    this.current("tick");
    this.t += 1;
  }

  frame() {
    const animation = this.current("frame");
    const step = 60 / animation.fps;
    let index = Math.floor(this.t / step);
    index = animation.loop
      ? index % animation.frames.length
      : Math.min(index, animation.frames.length - 1);
    const frameId = animation.frames[index];
    const frame = this.atlas.frameMap.get(frameId);
    if (!frame) throw new Error(`Animator.frame: 프레임 "${frameId}"를 찾을 수 없음`);
    return frame;
  }
}

export function drawFrame(atlas, frame, x, feetY, sx = 1, sy = 1) {
  if (!ctx) throw new Error("2D canvas context를 만들 수 없음");
  if (!frame) throw new Error("그릴 atlas frame이 없음");
  const width = frame.rect.w * sx;
  const height = frame.rect.h * sy;
  ctx.drawImage(
    atlas.image,
    frame.rect.x,
    frame.rect.y,
    frame.rect.w,
    frame.rect.h,
    x - width * frame.pivot.x,
    feetY - height * frame.pivot.y,
    width,
    height,
  );
}

function failBoot(error) {
  const message = errorMessage(error);
  bootState.status = "error";
  bootState.error = message;
  showError(message);
}

// ---- 러너 코어 ----
const RUN_SPEED = 3.6; // px/프레임 (60fps 기준)
const GRAVITY = 0.55;
const JUMP_VY = -10;
const MAX_FALL = 12;
const GROUND_Y = 384;
const PLAYER_HALF_W = 10;
const PLATFORM_SEED = 20260714;
const FIXED_STEP_MS = 1000 / 60;
const SKY_COLOR = "#7ec0ee";
const FEEL_TOGGLE_KEYS = Object.freeze([
  "variableJump",
  "coyote",
  "jumpBuffer",
  "squashStretch",
  "parallax",
]);

function makeRng(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function makePlatforms() {
  return {
    segs: [{ x: -200, w: 900 }],
    rng: makeRng(PLATFORM_SEED),
    reset() {
      this.segs.length = 1;
      this.segs[0] = { x: -200, w: 900 };
      this.rng = makeRng(PLATFORM_SEED);
    },
    ensure(untilX) {
      let last = this.segs[this.segs.length - 1];
      while (last.x + last.w < untilX) {
        const gap = 50 + this.rng() * 60;
        const width = 180 + this.rng() * 220;
        last = { x: last.x + last.w + gap, w: width };
        this.segs.push(last);
      }
    },
    onGround(x) {
      return this.segs.some(
        (segment) =>
          x >= segment.x - PLAYER_HALF_W && x <= segment.x + segment.w + PLAYER_HALF_W,
      );
    },
  };
}

function createFeelTogglePanel(panel, onChange) {
  if (!panel) throw new Error("#feel-panel을 찾을 수 없음");
  panel.replaceChildren();

  const state = Object.create(null);
  const boxes = Object.create(null);
  const toggles = {};
  for (const key of FEEL_TOGGLE_KEYS) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = true;
    state[key] = true;
    boxes[key] = box;

    Object.defineProperty(toggles, key, {
      enumerable: true,
      configurable: false,
      get() {
        return state[key];
      },
      set(value) {
        if (typeof value !== "boolean") {
          throw new TypeError(`feelToggles.${key}는 boolean이어야 함`);
        }
        const changed = state[key] !== value;
        state[key] = value;
        box.checked = value;
        if (changed) onChange(key, value);
      },
    });

    box.addEventListener("change", () => {
      toggles[key] = box.checked;
    });
    label.append(box, ` ${key}`);
    panel.append(label);
  }
  Object.preventExtensions(toggles);
  window.feelToggles = toggles;
  return { toggles, boxes };
}

async function boot() {
  bootState.status = "loading";
  bootState.atlas = null;
  bootState.animator = null;
  bootState.runtime = null;
  bootState.atlasUrl = null;
  bootState.error = null;
  try {
    if (!canvas || canvas.width !== 800 || canvas.height !== 450) {
      throw new Error("#game canvas(800x450)를 찾을 수 없음");
    }
    if (!ctx) throw new Error("#game의 2D canvas context를 만들 수 없음");

    const atlasUrl = atlasUrlFromQuery();
    bootState.atlasUrl = atlasUrl;
    const atlas = await loadAtlas(atlasUrl);
    bootState.atlas = atlas;
    const animator = new Animator(atlas);
    animator.set("idle");
    bootState.animator = animator;

    const platforms = makePlatforms();
    const player = { x: 80, y: GROUND_Y, vy: 0, grounded: true, holding: false };
    const variableJump = createVariableJump();
    const coyote = createCoyote();
    const jumpBuffer = createJumpBuffer();
    const squashStretch = createSquashStretch();
    const parallax = createParallax();
    let started = false;
    let score = 0;
    let best = 0;
    let cameraX = 0;
    let jumpQueued = false;
    let lastGravityMul = 1;
    let lastSquashScale = [1, 1];
    let lastParallaxLayerCount = 0;
    let coyoteArmedThisUpdate = false;
    let lastHook = "boot";
    const hookCounts = { startJump: 0, land: 0, jumpOff: 0, reset: 0 };
    const feelStats = {
      updateOpportunities: 0,
      bufferPresses: 0,
      bufferExpirations: 0,
      coyoteArms: 0,
      coyoteExpirations: 0,
      toggleChanges: 0,
      lastToggle: null,
      lastJumpSource: null,
    };

    const togglePanel = createFeelTogglePanel(
      document.getElementById("feel-panel"),
      (key, enabled) => {
        feelStats.toggleChanges += 1;
        feelStats.lastToggle = `${key}:${enabled ? "on" : "off"}`;
        // 토글을 다시 켰을 때 예전 타이머/변형이 되살아나지 않도록 상태형 블럭은 양방향 모두 초기화한다.
        if (key === "coyote") coyote.reset();
        if (key === "jumpBuffer") {
          jumpBuffer.reset();
          jumpQueued = false;
        }
        if (key === "squashStretch") {
          squashStretch.reset();
          lastSquashScale = [1, 1];
        }
        if (key === "variableJump" && !enabled) lastGravityMul = 1;
        if (key === "parallax" && !enabled) lastParallaxLayerCount = 0;
      },
    );
    const toggles = togglePanel.toggles;

    function noteHook(name) {
      lastHook = name;
      hookCounts[name] += 1;
    }

    function resetFeelState() {
      coyote.reset();
      jumpBuffer.reset();
      squashStretch.reset();
      jumpQueued = false;
      lastGravityMul = 1;
      lastSquashScale = [1, 1];
      lastParallaxLayerCount = 0;
      coyoteArmedThisUpdate = false;
      feelStats.lastJumpSource = null;
    }

    function reset() {
      best = Math.max(best, score);
      score = 0;
      started = false;
      player.x = 80;
      player.y = GROUND_Y;
      player.vy = 0;
      player.grounded = true;
      player.holding = false;
      platforms.reset();
      resetFeelState();
      noteHook("reset");
    }

    function startJump(source) {
      player.vy = JUMP_VY;
      coyote.consume();
      jumpBuffer.consume();
      if (toggles.squashStretch) squashStretch.onJump();
      feelStats.lastJumpSource = source;
      noteHook("startJump");
      jumpOff(false);
    }

    function land() {
      player.y = GROUND_Y;
      player.vy = 0;
      player.grounded = true;
      coyote.reset();
      if (toggles.squashStretch) squashStretch.onLand();
      noteHook("land");
    }

    function jumpOff(armCoyote = true) {
      if (!player.grounded) return;
      player.grounded = false;
      if (armCoyote && toggles.coyote) {
        coyote.arm();
        coyoteArmedThisUpdate = true;
        feelStats.coyoteArms += 1;
      } else {
        coyote.consume();
      }
      noteHook("jumpOff");
    }

    function press() {
      player.holding = true;
      if (!started) {
        started = true;
        return;
      }
      if (toggles.jumpBuffer) {
        jumpBuffer.press();
        feelStats.bufferPresses += 1;
      } else {
        jumpQueued = true;
      }
    }

    function release() {
      player.holding = false;
    }

    function isJumpKey(event) {
      return event.code === "Space" || event.code === "Tab";
    }

    function guardRuntime(handler) {
      return (event) => {
        if (bootState.status !== "ready") return;
        try {
          handler(event);
        } catch (error) {
          failBoot(error);
        }
      };
    }

    addEventListener(
      "keydown",
      guardRuntime((event) => {
        if (!isJumpKey(event)) return;
        event.preventDefault();
        if (event.repeat) return;
        press();
      }),
    );
    addEventListener(
      "keyup",
      guardRuntime((event) => {
        if (!isJumpKey(event)) return;
        event.preventDefault();
        release();
      }),
    );
    canvas.addEventListener(
      "pointerdown",
      guardRuntime((event) => {
        event.preventDefault();
        press();
      }),
    );
    addEventListener("pointerup", guardRuntime(release));
    addEventListener("pointercancel", guardRuntime(release));
    addEventListener("blur", guardRuntime(release));

    function update() {
      feelStats.updateOpportunities += 1;
      coyoteArmedThisUpdate = false;
      if (toggles.squashStretch) squashStretch.tick();

      if (started) player.x += RUN_SPEED;
      platforms.ensure(player.x + 2000);
      score = Math.max(score, Math.floor((player.x - 80) / 10));

      const coyoteAvailable = toggles.coyote && coyote.canJump();
      const canJump = player.grounded || coyoteAvailable;
      let wantJump = false;
      let jumpSource = null;
      if (toggles.jumpBuffer) {
        wantJump = canJump && jumpBuffer.hasBufferedJump();
        if (wantJump) jumpSource = player.grounded ? "buffer-ground" : "buffer-coyote";
      } else {
        wantJump = canJump && jumpQueued;
        if (wantJump) jumpSource = player.grounded ? "direct-ground" : "direct-coyote";
      }
      jumpQueued = false;
      if (wantJump) startJump(jumpSource);

      lastGravityMul = toggles.variableJump
        ? variableJump.gravityMul(player.holding, player.vy)
        : 1;
      player.vy = Math.min(player.vy + GRAVITY * lastGravityMul, MAX_FALL);
      const previousY = player.y;
      player.y += player.vy;

      const overPlatform = platforms.onGround(player.x);
      const crossedGround =
        player.vy >= 0 && previousY <= GROUND_Y && player.y >= GROUND_Y && overPlatform;
      let landedThisUpdate = false;
      if (crossedGround) {
        if (player.grounded) {
          player.y = GROUND_Y;
          player.vy = 0;
        } else {
          land();
          landedThisUpdate = true;
        }
      } else if (!overPlatform || player.y < GROUND_Y) {
        jumpOff();
      }

      const didReset = player.y > canvas.height + 120;
      if (didReset) {
        reset();
      } else {
        // 착지 충돌도 같은 update 기회 안에서 평가해 6번째 buffer 기회의 착지를 놓치지 않는다.
        if (
          !wantJump &&
          landedThisUpdate &&
          toggles.jumpBuffer &&
          jumpBuffer.hasBufferedJump()
        ) {
          wantJump = true;
          startJump("buffer-land");
        }

        // press가 생긴 update를 1번째 buffer 기회로 포함해 모든 점프 판단 뒤 감소시킨다.
        const bufferBeforeTick = jumpBuffer.remaining;
        if (toggles.jumpBuffer) jumpBuffer.tick();
        if (bufferBeforeTick > 0 && jumpBuffer.remaining === 0 && !wantJump) {
          feelStats.bufferExpirations += 1;
        }
        const coyoteBeforeTick = coyote.remaining;
        // edge-leave는 충돌 단계에서 생기므로 다음 update부터 정확히 6번 평가한다.
        if (toggles.coyote && !coyoteArmedThisUpdate) coyote.tick();
        if (coyoteBeforeTick > 0 && coyote.remaining === 0 && !wantJump) {
          feelStats.coyoteExpirations += 1;
        }
      }

      cameraX = player.x - 160;
      animator.set(!started ? "idle" : player.grounded ? "run" : "jump");
      animator.tick();
    }

    function render() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = SKY_COLOR;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      lastParallaxLayerCount = toggles.parallax
        ? parallax.draw(ctx, cameraX, canvas.width, GROUND_Y)
        : 0;
      ctx.fillStyle = "#3e8948";
      for (const segment of platforms.segs) {
        const screenX = segment.x - cameraX;
        if (screenX + segment.w < 0 || screenX > canvas.width) continue;
        ctx.fillRect(screenX, GROUND_Y, segment.w, canvas.height - GROUND_Y);
      }
      lastSquashScale = toggles.squashStretch ? squashStretch.scale() : [1, 1];
      drawFrame(
        atlas,
        animator.frame(),
        player.x - cameraX,
        player.y,
        lastSquashScale[0],
        lastSquashScale[1],
      );
      ctx.fillStyle = "#fff";
      ctx.font = "16px monospace";
      ctx.fillText(
        `거리 ${score}  최고 ${best}` + (started ? "" : "  — 눌러서 시작"),
        16,
        28,
      );
    }

    function feelSnapshot() {
      const toggleSnapshot = {};
      const checkboxSnapshot = {};
      for (const key of FEEL_TOGGLE_KEYS) {
        toggleSnapshot[key] = toggles[key];
        checkboxSnapshot[key] = togglePanel.boxes[key].checked;
      }
      const layerSpeeds = parallax.layers.map((layer) => layer.speed);
      return Object.freeze({
        toggles: Object.freeze(toggleSnapshot),
        checkboxes: Object.freeze(checkboxSnapshot),
        variableJump: Object.freeze({
          ...variableJump.params,
          activeGravityMul: lastGravityMul,
        }),
        coyote: Object.freeze({
          ...coyote.params,
          remaining: coyote.remaining,
          canJump: toggles.coyote && coyote.canJump(),
        }),
        jumpBuffer: Object.freeze({
          ...jumpBuffer.params,
          remaining: jumpBuffer.remaining,
          hasBufferedJump: toggles.jumpBuffer && jumpBuffer.hasBufferedJump(),
        }),
        squashStretch: Object.freeze({
          jump: squashStretch.params.jump,
          land: squashStretch.params.land,
          recoverFrames: squashStretch.params.recoverFrames,
          remaining: squashStretch.remaining,
          scale: Object.freeze([...lastSquashScale]),
        }),
        parallax: Object.freeze({
          layerSpeeds: Object.freeze(layerSpeeds),
          lastDrawnLayerCount: lastParallaxLayerCount,
        }),
        events: Object.freeze({ ...feelStats }),
      });
    }

    const runtime = Object.freeze({
      constants: Object.freeze({ RUN_SPEED, GRAVITY, JUMP_VY, MAX_FALL }),
      fixedStepMs: FIXED_STEP_MS,
      get started() {
        return started;
      },
      get score() {
        return score;
      },
      get best() {
        return best;
      },
      get cameraX() {
        return cameraX;
      },
      get jumpQueued() {
        return jumpQueued;
      },
      get player() {
        return Object.freeze({ ...player });
      },
      get platforms() {
        return Object.freeze(platforms.segs.map((segment) => Object.freeze({ ...segment })));
      },
      get hooks() {
        return Object.freeze({ ...hookCounts, last: lastHook });
      },
      get feel() {
        return feelSnapshot();
      },
    });
    bootState.runtime = runtime;
    bootState.status = "ready";

    let accumulator = 0;
    let previousTime = performance.now();
    function loop(now) {
      if (bootState.status !== "ready") return;
      try {
        if (!Number.isFinite(now)) throw new Error("animation frame 시간이 유한한 숫자가 아님");
        const elapsed = Math.min(Math.max(now - previousTime, 0), 100);
        previousTime = now;
        accumulator += elapsed;
        while (accumulator >= FIXED_STEP_MS) {
          update();
          accumulator -= FIXED_STEP_MS;
        }
        render();
        requestAnimationFrame(loop);
      } catch (error) {
        failBoot(error);
      }
    }
    requestAnimationFrame(loop);
  } catch (error) {
    failBoot(error);
  }
}

if (typeof window !== "undefined" && typeof document !== "undefined") void boot();
