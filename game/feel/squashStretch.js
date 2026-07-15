// Squash & Stretch: 도약 때 세로로 늘고 착지 때 가로로 눌려 프레임 추가 없이 생동감을 준다.
// 도약 (0.8, 1.2), 착지 (1.25, 0.75)에서 시작해 정확히 8 update에 걸쳐 원래 비율로 복원한다.
export function createSquashStretch({
  jump = [0.8, 1.2],
  land = [1.25, 0.75],
  recoverFrames = 8,
} = {}) {
  for (const [label, scale] of [
    ["jump", jump],
    ["land", land],
  ]) {
    if (
      !Array.isArray(scale) ||
      scale.length !== 2 ||
      scale.some((value) => !Number.isFinite(value) || value <= 0)
    ) {
      throw new TypeError(`squashStretch ${label}는 양수 2개짜리 scale이어야 함`);
    }
  }
  if (!Number.isSafeInteger(recoverFrames) || recoverFrames <= 0) {
    throw new TypeError("squashStretch recoverFrames는 양의 정수여야 함");
  }

  const jumpScale = Object.freeze([...jump]);
  const landScale = Object.freeze([...land]);
  let from = [1, 1];
  let remaining = 0;

  return Object.freeze({
    params: Object.freeze({ jump: jumpScale, land: landScale, recoverFrames }),
    onJump() {
      from = jumpScale;
      remaining = recoverFrames;
    },
    onLand() {
      from = landScale;
      remaining = recoverFrames;
    },
    tick() {
      remaining = Math.max(0, remaining - 1);
    },
    scale() {
      const ratio = remaining / recoverFrames;
      return [1 + (from[0] - 1) * ratio, 1 + (from[1] - 1) * ratio];
    },
    reset() {
      from = [1, 1];
      remaining = 0;
    },
    get remaining() {
      return remaining;
    },
  });
}
