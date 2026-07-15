### Task 3: 슬라이스·트림·정규화 (`cut`의 코어)

**Files:**
- Modify: `forge/forge.py`
- Test: `forge/test_forge.py`

**Interfaces:**
- Produces:
  - `slice_grid(img, cols, rows) -> (list[Image], (cell_w, cell_h))` — 행 우선.
  - `map_anims(anims: list[tuple[str,int]], n_cells: int) -> list[str]` — `["idle_0",...,"jump_3"]`. 합계 불일치 시 `ValueError`.
  - `trim(img) -> (Image|None, bbox|None)` — **알파 채널 기준** bbox (`img.getchannel("A").getbbox()`; RGBA 전체 getbbox를 쓰면 투명-흰 픽셀이 잡히는 버그).
  - `normalize_frame(content, canvas_size) -> Image` — 투명 캔버스에 바닥-중앙 정렬 paste.
  - `alpha_ratio(img) -> float` — 알파≥8 픽셀 비율.
  - `cut_sheet(img, cols, rows, anims, size=None, tolerance=24) -> (list[(fid, Image)], (fw, fh), warnings: list[str])` — 배경 제거→슬라이스→(스케일)→트림→정규화→검사 전체.

- [ ] **Step 1: 실패 테스트 작성**

`forge/test_forge.py`에 추가:
```python
from forge import (
    slice_grid, map_anims, trim, normalize_frame, alpha_ratio, cut_sheet,
)


def _cell_sheet():
    """2×2 시트, 셀 20×20, 각 셀에 고유색 4×4 점(위치 제각각)."""
    img = Image.new("RGBA", (40, 40), (255, 255, 255, 255))
    marks = [((2, 3), (255, 0, 0, 255)), ((25, 5), (0, 255, 0, 255)),
             ((5, 30), (0, 0, 255, 255)), ((28, 33), (255, 0, 255, 255))]
    for (x, y), color in marks:
        for dx in range(4):
            for dy in range(4):
                img.putpixel((x + dx, y + dy), color)
    return img


def test_slice_grid_row_major():
    cells, (cw, ch) = slice_grid(_cell_sheet(), 2, 2)
    assert (cw, ch) == (20, 20) and len(cells) == 4
    assert cells[0].getpixel((2, 3)) == (255, 0, 0, 255)      # 좌상
    assert cells[1].getpixel((5, 5)) == (0, 255, 0, 255)      # 우상 (x-20)
    assert cells[2].getpixel((5, 10)) == (0, 0, 255, 255)     # 좌하 (y-20)


def test_map_anims_ids_and_mismatch():
    ids = map_anims([("idle", 2), ("run", 2)], 4)
    assert ids == ["idle_0", "idle_1", "run_0", "run_1"]
    with pytest.raises(ValueError):
        map_anims([("idle", 3)], 4)


def test_trim_uses_alpha_not_rgb():
    img = Image.new("RGBA", (20, 20), (255, 255, 255, 0))     # 투명하지만 RGB는 흰색
    for x in range(4, 9):
        for y in range(10, 16):
            img.putpixel((x, y), (10, 10, 10, 255))
    content, bbox = trim(img)
    assert bbox == (4, 10, 9, 16)
    assert content.size == (5, 6)


def test_normalize_bottom_center():
    content = Image.new("RGBA", (6, 10), (200, 0, 0, 255))
    frame = normalize_frame(content, (32, 32))
    assert frame.size == (32, 32)
    assert frame.getpixel((13, 31))[3] == 255    # 바닥줄 y=31에 내용 존재
    assert frame.getpixel((13, 22))[3] == 255    # 상단 시작 y=32-10=22
    assert frame.getpixel((13, 21))[3] == 0      # 그 위 y=21은 빈칸
    assert frame.getpixel((12, 31))[3] == 0      # 좌측 여백 x=(32-6)//2=13 → 12는 빈칸
    assert frame.getpixel((0, 0))[3] == 0


def test_alpha_ratio_half():
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    for x in range(5):
        for y in range(10):
            img.putpixel((x, y), (5, 5, 5, 255))
    assert alpha_ratio(img) == pytest.approx(0.5)


def test_cut_sheet_end_to_end_scale_preserved():
    """서로 크기가 다른 두 도형이 정규화 후에도 상대 크기를 유지해야 함(떨림 방지의 핵심)."""
    img = Image.new("RGB", (40, 20), (255, 255, 255))
    for x in range(5, 10):                       # 셀0: 5×5
        for y in range(5, 10):
            img.putpixel((x, y), (200, 0, 0))
    for x in range(22, 32):                      # 셀1: 10×10
        for y in range(5, 15):
            img.putpixel((x, y), (0, 0, 200))
    frames, (fw, fh), warnings = cut_sheet(img, 2, 1, [("idle", 2)])
    assert (fw, fh) == (20, 20)
    assert [fid for fid, _ in frames] == ["idle_0", "idle_1"]
    h0 = trim(frames[0][1])[1]
    h1 = trim(frames[1][1])[1]
    assert (h0[3] - h0[1]) == 5 and (h1[3] - h1[1]) == 10   # 상대 크기 보존
    assert h0[3] == 20 and h1[3] == 20                       # 둘 다 바닥 정렬
```

- [ ] **Step 2: 실패 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: 기존 6 passed + 신규 6 FAIL (ImportError)

- [ ] **Step 3: 구현**

`forge/forge.py`에 추가:
```python
def slice_grid(img, cols, rows):
    w, h = img.size
    cw, ch = w // cols, h // rows
    cells = [img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
             for r in range(rows) for c in range(cols)]
    return cells, (cw, ch)


def map_anims(anims, n_cells):
    total = sum(n for _, n in anims)
    if total != n_cells:
        raise ValueError(f"프레임 수 불일치: --anims 합계 {total} != 그리드 셀 {n_cells}")
    return [f"{name}_{i}" for name, n in anims for i in range(n)]


def trim(img):
    bbox = img.getchannel("A").getbbox()
    if bbox is None:
        return None, None
    return img.crop(bbox), bbox


def normalize_frame(content, canvas_size):
    canvas = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    if content is not None:
        cw, ch = canvas_size
        tw, th = content.size
        canvas.paste(content, ((cw - tw) // 2, ch - th))
    return canvas


def alpha_ratio(img):
    hist = img.getchannel("A").histogram()
    return sum(hist[8:]) / (img.width * img.height)


def cut_sheet(img, cols, rows, anims, size=None, tolerance=24):
    rgba = remove_background(img, tolerance)
    cells, (cw, ch) = slice_grid(rgba, cols, rows)
    ids = map_anims(anims, len(cells))
    target = (size, size) if size else (cw, ch)
    frames, warnings = [], []
    for fid, cell in zip(ids, cells):
        if target != (cw, ch):
            cell = cell.resize(target, Image.NEAREST)   # 셀 전체를 같은 배율로 → 상대 크기 보존
        content, _ = trim(cell)
        frame = normalize_frame(content, target)
        ratio = alpha_ratio(frame)
        if ratio < 0.02:
            warnings.append(f"{fid}: 프레임이 거의 비어 있음 (알파 {ratio:.1%})")
        elif ratio > 0.90:
            warnings.append(f"{fid}: 배경 제거 실패 의심 (알파 {ratio:.1%})")
        frames.append((fid, frame))
    return frames, target, warnings
```

- [ ] **Step 4: 테스트 통과 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: 12 passed

---

