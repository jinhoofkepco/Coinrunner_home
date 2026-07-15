// Jump Buffering: 착지 직전 입력을 6번의 update 기회 동안 기억해 착지 순간 실행한다.
// 입력과 착지 타이밍을 너그럽게 이어 주므로 연속 점프가 끊기지 않고 리듬을 탄다.
export function createJumpBuffer({ frames = 6 } = {}) {
  if (!Number.isSafeInteger(frames) || frames <= 0) {
    throw new TypeError("jumpBuffer frames는 양의 정수여야 함");
  }

  let remaining = 0;
  return Object.freeze({
    params: Object.freeze({ frames }),
    press() {
      remaining = frames;
    },
    hasBufferedJump() {
      return remaining > 0;
    },
    // hasBufferedJump()로 이번 update 기회를 평가한 뒤 호출한다. press 순간을 포함해 정확히 frames회다.
    tick() {
      remaining = Math.max(0, remaining - 1);
    },
    consume() {
      if (remaining <= 0) return false;
      remaining = 0;
      return true;
    },
    reset() {
      remaining = 0;
    },
    get remaining() {
      return remaining;
    },
  });
}
