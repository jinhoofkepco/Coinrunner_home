### Task 4: `forge cut` CLI 통합

**Files:**
- Modify: `forge/forge.py`
- Test: `forge/test_forge.py`

**Interfaces:**
- Consumes: `cut_sheet`, `parse_*`, `INCOMING/FRAMES`.
- Produces: `cmd_cut(args)` — 입력(`--input` 또는 INCOMING 최신 png) → `work/frames/<fid>.png` + `work/frames/manifest.json`. manifest 스키마: `{"anims": [["idle",4],["run",8],["jump",4]], "frameSize": {"w": int, "h": int}, "source": "<파일명>"}` — Task 5의 pack이 이 스키마를 읽는다.

- [ ] **Step 1: 실패 테스트 작성**

`forge/test_forge.py`에 추가:
```python
import json

import forge as forge_mod
from forge import cmd_cut


def test_cmd_cut_writes_frames_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")
    monkeypatch.setattr(forge_mod, "FRAMES", tmp_path / "frames")
    forge_mod.INCOMING.mkdir(parents=True)
    from forge import make_demo_sheet
    make_demo_sheet(cell=64).save(forge_mod.INCOMING / "sprite_demo.png")

    class Args:
        input = None
        grid = "4x4"
        anims = "idle:4,run:8,jump:4"
        size = None
        tolerance = 24

    assert cmd_cut(Args()) == 0
    files = sorted(p.name for p in forge_mod.FRAMES.glob("*.png"))
    assert len(files) == 16 and "idle_0.png" in files and "jump_3.png" in files
    manifest = json.loads((forge_mod.FRAMES / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["anims"] == [["idle", 4], ["run", 8], ["jump", 4]]
    assert manifest["frameSize"] == {"w": 64, "h": 64}
    assert manifest["source"] == "sprite_demo.png"
```

- [ ] **Step 2: 실패 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -k cmd_cut -v`
Expected: FAIL (ImportError: cmd_cut)

- [ ] **Step 3: 구현**

`forge/forge.py`에 추가:
```python
import json
import shutil


def _pick_input(explicit):
    if explicit:
        path = Path(explicit)
        if not path.exists():
            sys.exit(f"[cut] 입력 파일 없음: {path}")
        return path
    candidates = sorted(INCOMING.glob("*.png"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        sys.exit("[cut] work/incoming/ 에 png가 없습니다. forge pull 또는 forge demo 먼저.")
    return candidates[-1]


def cmd_cut(args):
    src = _pick_input(args.input)
    cols, rows = parse_grid(args.grid)
    anims = parse_anims(args.anims)
    print(f"[cut] 입력: {src.name} ({cols}x{rows}, {args.anims})")
    img = Image.open(src)
    frames, (fw, fh), warnings = cut_sheet(
        img, cols, rows, anims, size=args.size, tolerance=args.tolerance)
    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    FRAMES.mkdir(parents=True)
    for fid, frame in frames:
        frame.save(FRAMES / f"{fid}.png")
    manifest = {"anims": [[n, c] for n, c in anims],
                "frameSize": {"w": fw, "h": fh},
                "source": src.name}
    (FRAMES / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for w in warnings:
        print(f"[cut] 경고: {w}")
    print(f"[cut] 완료: {len(frames)}프레임 → {FRAMES}")
    return 0
```

`main()`에서 cut 서브파서에 인자 추가 및 핸들러 연결 — `sub.add_parser("cut", ...)` 부분을:
```python
    p_cut = sub.add_parser("cut", help="배경 제거 + 슬라이스 + 정규화")
    p_cut.add_argument("--input", default=None, help="입력 png (기본: incoming 최신)")
    p_cut.add_argument("--grid", default=DEFAULT_GRID)
    p_cut.add_argument("--anims", default=DEFAULT_ANIMS)
    p_cut.add_argument("--size", type=int, default=None, help="프레임 한 변 px (기본: 셀 원본)")
    p_cut.add_argument("--tolerance", type=int, default=24)
```
그리고 `handlers = {"demo": cmd_demo}` → `handlers = {"demo": cmd_demo, "cut": cmd_cut}`.

- [ ] **Step 4: 테스트 + 실물 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v && cd .. && python forge/forge.py cut --size 128`
Expected: 13 passed. cut 실행 시 `[cut] 완료: 16프레임 → ...work\frames` (demo 시트 1024px는 BFS로 수 초 소요 정상)

---

