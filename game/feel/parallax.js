// Parallax: 먼 곳, 중간, 가까운 곳이 서로 다른 속도로 흐르면 평면 배경이 공간처럼 느껴진다.
// 코드 생성 도형 3레이어는 카메라 속도 ×0.2 / ×0.5 / ×1.0으로 움직인다.
const DEFAULT_LAYERS = Object.freeze([
  Object.freeze({ speed: 0.2, color: "#9ad1f5", height: 150, period: 360, bump: 72 }),
  Object.freeze({ speed: 0.5, color: "#6eb178", height: 105, period: 250, bump: 58 }),
  Object.freeze({ speed: 1.0, color: "#39724e", height: 62, period: 170, bump: 42 }),
]);

export function createParallax({ layers = DEFAULT_LAYERS } = {}) {
  if (!Array.isArray(layers) || layers.length !== 3) {
    throw new TypeError("parallax layers는 정확히 3개여야 함");
  }
  const normalizedLayers = Object.freeze(
    layers.map((layer, index) => {
      if (
        !layer ||
        !Number.isFinite(layer.speed) ||
        layer.speed < 0 ||
        typeof layer.color !== "string" ||
        layer.color === "" ||
        !Number.isFinite(layer.height) ||
        layer.height <= 0 ||
        !Number.isFinite(layer.period) ||
        layer.period <= 0 ||
        !Number.isFinite(layer.bump) ||
        layer.bump < 0
      ) {
        throw new TypeError(`parallax layers[${index}] 파라미터가 올바르지 않음`);
      }
      return Object.freeze({ ...layer });
    }),
  );

  return Object.freeze({
    layers: normalizedLayers,
    draw(ctx, cameraX, width, groundY) {
      for (const layer of normalizedLayers) {
        ctx.fillStyle = layer.color;
        const shift = ((cameraX * layer.speed) % layer.period + layer.period) % layer.period;
        for (let x = -layer.period; x < width + layer.period; x += layer.period) {
          const baseX = x - shift;
          ctx.beginPath();
          ctx.moveTo(baseX, groundY);
          ctx.quadraticCurveTo(
            baseX + layer.period / 2,
            groundY - layer.height - layer.bump,
            baseX + layer.period,
            groundY,
          );
          ctx.closePath();
          ctx.fill();
        }
      }
      return normalizedLayers.length;
    },
  });
}
