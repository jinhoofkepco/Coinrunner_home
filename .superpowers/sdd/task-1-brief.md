### Task 1: 파서 유틸 + 데모 시트 생성기 (`forge demo`)

**Files:**
- Modify: `forge/forge.py`
- Test: `forge/test_forge.py`

**Interfaces:**
- Produces: `parse_grid("4x4") -> (cols:int, rows:int)`, `parse_anims("idle:4,run:8,jump:4") -> list[tuple[str,int]]`, `parse_fps("idle:6") -> dict[str,int]`, `make_demo_sheet(cell:int=256, cols:int=4, rows:int=4) -> PIL.Image` (RGB, 흰 배경), `cmd_demo(args)` — `work/incoming/sprite_demo.png` 생성.
- 데모 시트는 결정적(랜덤 없음)이며 셀 구성이 표준 anims(idle:4,run:8,jump:4)와 일치.

- [ ] **Step 1: 파서 실패 테스트 작성**

`forge/test_forge.py`에 추가:
```python
import pytest
from PIL import Image

from forge import (
    parse_grid, parse_anims, parse_fps, make_demo_sheet,
)


def test_parse_grid():
    assert parse_grid("4x4") == (4, 4)
    assert parse_grid("6x2") == (6, 2)
    with pytest.raises(ValueError):
        parse_grid("4by4")


def test_parse_anims_order_and_counts():
    assert parse_anims("idle:4,run:8,jump:4") == [("idle", 4), ("run", 8), ("jump", 4)]
    with pytest.raises(ValueError):
        parse_anims("idle-4")


def test_parse_fps():
    assert parse_fps("idle:6,run:10,jump:8") == {"idle": 6, "run": 10, "jump": 8}


def test_demo_sheet_is_deterministic_white_bg():
    a = make_demo_sheet(cell=64)
    b = make_demo_sheet(cell=64)
    assert a.size == (256, 256)
    assert a.tobytes() == b.tobytes()          # 결정적
    assert a.getpixel((0, 0)) == (255, 255, 255)   # 모서리는 흰 배경
    # 셀 중앙 어딘가에는 비-흰 픽셀(캐릭터)이 있어야 함
    assert a.getpixel((32, 40)) != (255, 255, 255)
```

- [ ] **Step 2: 실패 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: FAIL — `ImportError: cannot import name 'parse_grid'`

- [ ] **Step 3: 구현**

`forge/forge.py`의 `GENERATOR = ...` 아래에 추가:
```python
import re
from PIL import Image, ImageDraw

DEFAULT_GRID = "4x4"
DEFAULT_ANIMS = "idle:4,run:8,jump:4"
DEFAULT_FPS = "idle:6,run:10,jump:8"
DEFAULT_LOOP = {"jump": False}   # 그 외 애니메이션은 loop=True


def parse_grid(text):
    m = re.fullmatch(r"(\d+)x(\d+)", text.strip())
    if not m:
        raise ValueError(f"--grid 형식 오류: {text!r} (예: 4x4)")
    return int(m.group(1)), int(m.group(2))


def parse_anims(text):
    out = []
    for part in text.split(","):
        name, sep, num = part.strip().partition(":")
        if not sep or not name or not num.isdigit():
            raise ValueError(f"--anims 형식 오류: {part!r} (예: idle:4)")
        out.append((name, int(num)))
    return out


def parse_fps(text):
    return dict(parse_anims(text))


def make_demo_sheet(cell=256, cols=4, rows=4):
    """AI 생성물을 흉내낸 결정적 합성 시트: 흰 배경 + 프레임마다 포즈가 다른 캐릭터."""
    img = Image.new("RGB", (cell * cols, cell * rows), (255, 255, 255))
    d = ImageDraw.Draw(img)
    u = cell / 256.0                     # 좌표 스케일 단위
    poses = []
    for i in range(4):                   # idle: 제자리 숨쉬기(몸 높이 미세 변화)
        poses.append({"bob": [0, 4, 8, 4][i], "leg": 10, "arm": 12})
    for i in range(8):                   # run: 다리/팔 스윙
        swing = [34, 22, 0, -22, -34, -22, 0, 22][i]
        poses.append({"bob": 4 if i % 2 else 0, "leg": swing, "arm": -swing})
    for i in range(4):                   # jump: 웅크림→도약→체공→착지
        poses.append([
            {"bob": 26, "leg": 6, "arm": 6},
            {"bob": -18, "leg": 2, "arm": 40},
            {"bob": -26, "leg": 24, "arm": 40},
            {"bob": 16, "leg": 8, "arm": 10},
        ][i])
    for idx, p in enumerate(poses):
        r, c = divmod(idx, cols)
        ox, oy = c * cell, r * cell
        cx = ox + cell / 2
        feet = oy + cell - 40 * u
        bob = p["bob"] * u
        body_top = feet - 130 * u + bob
        d.ellipse([cx - 34 * u, body_top, cx + 34 * u, feet - 34 * u + bob],
                  fill=(70, 110, 220))                                   # 몸통
        d.ellipse([cx - 26 * u, body_top - 50 * u, cx + 26 * u, body_top + 2 * u],
                  fill=(245, 200, 150))                                  # 머리
        leg = p["leg"] * u
        d.line([cx - 12 * u, feet - 36 * u + bob, cx - 12 * u - leg, feet],
               fill=(40, 40, 90), width=max(1, int(10 * u)))             # 왼다리
        d.line([cx + 12 * u, feet - 36 * u + bob, cx + 12 * u + leg, feet],
               fill=(40, 40, 90), width=max(1, int(10 * u)))             # 오른다리
        arm = p["arm"] * u
        d.line([cx, body_top + 24 * u, cx + 30 * u, body_top + 24 * u - arm],
               fill=(40, 40, 90), width=max(1, int(8 * u)))              # 팔
    return img


def cmd_demo(args):
    INCOMING.mkdir(parents=True, exist_ok=True)
    path = INCOMING / "sprite_demo.png"
    make_demo_sheet().save(path)
    print(f"[demo] 생성: {path}")
    return 0
```

`main()`의 디스패치를 실제 연결로 교체 — `args = parser.parse_args(argv)` 아래를:
```python
    args = parser.parse_args(argv)
    handlers = {"demo": cmd_demo}
    handler = handlers.get(args.command)
    if handler is None:
        print(f"[forge] {args.command}: 아직 구현되지 않음")
        return 1
    return handler(args)
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: 4 passed

- [ ] **Step 5: 실물 생성 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python forge/forge.py demo && python -c "from PIL import Image; i=Image.open('forge/work/incoming/sprite_demo.png'); print(i.size, i.mode)"`
Expected: `[demo] 생성: ...sprite_demo.png` 후 `(1024, 1024) RGB`

---

