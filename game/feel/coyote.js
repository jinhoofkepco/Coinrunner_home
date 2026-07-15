// Coyote Time: 발판 끝을 벗어난 직후에도 6번의 update 기회를 주어 늦은 점프를 받아준다.
// "분명 눌렀는데"라는 억울함을 없애 플레이어가 조작을 믿게 만드는 관용 장치다.
export function createCoyote({ frames = 6 } = {}) {
  if (!Number.isSafeInteger(frames) || frames <= 0) {
    throw new TypeError("coyote frames는 양의 정수여야 함");
  }

  let remaining = 0;
  return Object.freeze({
    params: Object.freeze({ frames }),
    arm() {
      remaining = frames;
    },
    canJump() {
      return remaining > 0;
    },
    // canJump()로 이번 기회를 평가한 뒤 호출한다. arm 뒤 첫 평가부터 정확히 frames회다.
    tick() {
      remaining = Math.max(0, remaining - 1);
    },
    consume() {
      remaining = 0;
    },
    reset() {
      remaining = 0;
    },
    get remaining() {
      return remaining;
    },
  });
}
