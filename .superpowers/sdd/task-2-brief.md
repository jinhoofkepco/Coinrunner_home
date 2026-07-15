### Task 2: 배경 제거 (`remove_background`)

**Files:**
- Modify: `forge/forge.py`
- Test: `forge/test_forge.py`

**Interfaces:**
- Produces: `remove_background(img: PIL.Image, tolerance: int = 24) -> PIL.Image(RGBA)` — 네 모서리에서 flood-fill로 "모서리 색과 tolerance 이내이면서 모서리와 연결된" 픽셀만 알파 0. 캐릭터 내부의 흰색(연결 안 됨)은 보존.

- [ ] **Step 1: 실패 테스트 작성**

`forge/test_forge.py`에 추가:
```python
from forge import remove_background


def _white_with_red_square():
    """40×40 흰 배경 + 중앙 빨간 사각형(내부에 '연결 안 된' 흰 구멍 포함)."""
    img = Image.new("RGB", (40, 40), (255, 255, 255))
    for x in range(10, 30):
        for y in range(10, 30):
            img.putpixel((x, y), (200, 30, 30))
    for x in range(18, 22):
        for y in range(18, 22):
            img.putpixel((x, y), (255, 255, 255))   # 내부 흰 구멍
    return img


def test_remove_background_clears_connected_white_only():
    out = remove_background(_white_with_red_square(), tolerance=24)
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0))[3] == 0          # 모서리 배경: 투명
    assert out.getpixel((39, 39))[3] == 0
    assert out.getpixel((15, 15))[3] == 255      # 캐릭터: 불투명
    assert out.getpixel((19, 19))[3] == 255      # 내부 흰 구멍: 연결 안 됨 → 보존


def test_remove_background_respects_tolerance():
    img = Image.new("RGB", (10, 10), (250, 250, 250))   # 순백이 아닌 배경
    img.putpixel((5, 5), (0, 0, 0))
    out = remove_background(img, tolerance=24)
    assert out.getpixel((0, 0))[3] == 0          # 모서리 색 기준이라 250 배경도 제거
    assert out.getpixel((5, 5))[3] == 255        # 검정은 tolerance 밖 → 보존
```

- [ ] **Step 2: 실패 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -k background -v`
Expected: FAIL — `ImportError: cannot import name 'remove_background'`

- [ ] **Step 3: 구현**

`forge/forge.py`에 추가 (파서들 아래):
```python
from collections import deque


def remove_background(img, tolerance=24):
    """네 모서리에서 flood-fill: 모서리 색과 tolerance(체비쇼프 거리) 이내로 비슷하고
    모서리와 연결된 픽셀만 투명화한다. 1024²에서 수 초 걸릴 수 있음(순수 파이썬 BFS)."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()
    visited = bytearray(w * h)
    queue = deque()
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        r0, g0, b0, _ = px[cx, cy]
        queue.append((cx, cy, r0, g0, b0))
    while queue:
        x, y, r0, g0, b0 = queue.popleft()
        i = y * w + x
        if visited[i]:
            continue
        visited[i] = 1
        r, g, b, a = px[x, y]
        if max(abs(r - r0), abs(g - g0), abs(b - b0)) > tolerance:
            continue
        px[x, y] = (r, g, b, 0)
        if x > 0:
            queue.append((x - 1, y, r0, g0, b0))
        if x < w - 1:
            queue.append((x + 1, y, r0, g0, b0))
        if y > 0:
            queue.append((x, y - 1, r0, g0, b0))
        if y < h - 1:
            queue.append((x, y + 1, r0, g0, b0))
    return rgba
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: 6 passed

---

