// 가변 점프: 누르는 시간이 점프 높이가 되면 버튼 하나가 아날로그 입력처럼 느껴진다.
// 상승 중 홀드는 중력 ×1.0, 릴리즈는 ×3.0으로 만들어 짧게 톡과 길게 꾹을 구분한다.
export function createVariableJump({ holdMul = 1.0, releaseMul = 3.0 } = {}) {
  if (!Number.isFinite(holdMul) || holdMul <= 0) {
    throw new TypeError("variableJump holdMul은 양의 유한한 숫자여야 함");
  }
  if (!Number.isFinite(releaseMul) || releaseMul <= 0) {
    throw new TypeError("variableJump releaseMul은 양의 유한한 숫자여야 함");
  }

  const params = Object.freeze({ holdMul, releaseMul });
  return Object.freeze({
    params,
    gravityMul(holding, vy) {
      return vy < 0 && !holding ? releaseMul : holdMul;
    },
  });
}
