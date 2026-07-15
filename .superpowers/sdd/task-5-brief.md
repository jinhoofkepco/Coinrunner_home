### Task 5: `forge pack` + `promote` + `pull` + `all`

**Files:**
- Modify: `forge/forge.py`
- Test: `forge/test_forge.py`

**Interfaces:**
- Consumes: `FRAMES/manifest.json` (Task 4 스키마), `DEFAULT_LOOP`, `GENERATOR`.
- Produces:
  - `build_atlas(frames_by_anim, frame_size, image_name, fps_map) -> (sheet: Image, atlas: dict)` — atlas dict는 PIPELINE.md §3 스키마 그대로.
  - `cmd_pack(args)` — `work/atlas/<name>/{<name>.png, atlas.json, preview_<anim>.gif, preview.html}`.
  - `cmd_promote(args)` — `assets/approved/<name>/{<name>.png, atlas.json}` (덮어쓰기 허용).
  - `cmd_pull(args)` — adb 미연결 시 exit 메시지, `sprite_*.png` 중 신규만 INCOMING으로.
  - `cmd_all(args)` — pull 실패여도 INCOMING에 png 있으면 경고 후 계속.
  - **웹 러너(Task 6)가 `assets/approved/hero/atlas.json`을 읽는다.**

- [ ] **Step 1: 실패 테스트 작성**

`forge/test_forge.py`에 추가:
```python
from forge import build_atlas


def _tiny_frames():
    red = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    blue = Image.new("RGBA", (8, 8), (0, 0, 255, 255))
    return [("idle", [("idle_0", red), ("idle_1", blue)]),
            ("jump", [("jump_0", red)])]


def test_build_atlas_schema_exact():
    sheet, atlas = build_atlas(_tiny_frames(), (8, 8), "hero.png",
                               {"idle": 6, "jump": 8})
    assert sheet.size == (16, 16)                       # max 2열 × 2행
    assert atlas["meta"] == {"image": "hero.png", "size": {"w": 16, "h": 16},
                             "frameSize": {"w": 8, "h": 8}, "generator": "forge v0.1"}
    assert atlas["frames"][0] == {"id": "idle_0",
                                  "rect": {"x": 0, "y": 0, "w": 8, "h": 8},
                                  "pivot": {"x": 0.5, "y": 1.0}}
    assert atlas["frames"][2]["rect"] == {"x": 0, "y": 8, "w": 8, "h": 8}   # jump는 2행
    assert atlas["animations"]["idle"] == {"frames": ["idle_0", "idle_1"],
                                           "fps": 6, "loop": True}
    assert atlas["animations"]["jump"]["loop"] is False   # DEFAULT_LOOP
    assert atlas["animations"]["jump"]["fps"] == 8
```

- [ ] **Step 2: 실패 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -k build_atlas -v`
Expected: FAIL (ImportError)

- [ ] **Step 3: 구현**

`forge/forge.py`에 추가:
```python
import subprocess


def build_atlas(frames_by_anim, frame_size, image_name, fps_map):
    fw, fh = frame_size
    max_cols = max(len(flist) for _, flist in frames_by_anim)
    sheet = Image.new("RGBA", (max_cols * fw, len(frames_by_anim) * fh), (0, 0, 0, 0))
    frames_json, animations = [], {}
    for row, (name, flist) in enumerate(frames_by_anim):
        for col, (fid, img) in enumerate(flist):
            sheet.paste(img, (col * fw, row * fh))
            frames_json.append({"id": fid,
                                "rect": {"x": col * fw, "y": row * fh, "w": fw, "h": fh},
                                "pivot": {"x": 0.5, "y": 1.0}})
        animations[name] = {"frames": [fid for fid, _ in flist],
                            "fps": fps_map.get(name, 8),
                            "loop": DEFAULT_LOOP.get(name, True)}
    atlas = {"meta": {"image": image_name,
                      "size": {"w": sheet.width, "h": sheet.height},
                      "frameSize": {"w": fw, "h": fh},
                      "generator": GENERATOR},
             "frames": frames_json,
             "animations": animations}
    return sheet, atlas


def _save_gif(flist, fps, path):
    """투명 GIF는 팔레트 처리가 취약하므로 밝은 회색 위에 합성해 검수용으로만 쓴다."""
    rendered = []
    for _, img in flist:
        base = Image.new("RGB", img.size, (235, 235, 235))
        base.paste(img, mask=img.getchannel("A"))
        rendered.append(base)
    rendered[0].save(path, save_all=True, append_images=rendered[1:],
                     duration=max(20, int(1000 / fps)), loop=0)


def _preview_html(name, atlas):
    rows = "".join(
        f"<div class='anim'><h2>{n} — {a['fps']}fps, loop={str(a['loop']).lower()}, "
        f"{len(a['frames'])}프레임</h2><img src='preview_{n}.gif'></div>"
        for n, a in atlas["animations"].items())
    return f"""<!doctype html><meta charset="utf-8"><title>{name} 검수</title>
<style>body{{font-family:sans-serif;background:#f4f4f4;margin:24px}}
.anim{{margin-bottom:16px}} img{{image-rendering:pixelated;border:1px solid #ccc;
min-width:128px;background:#fff}} h2{{font-size:15px;margin:4px 0}}</style>
<h1>{name} — 30초 검수 후 `forge promote {name}`</h1>
<h2>시트 ({atlas['meta']['size']['w']}×{atlas['meta']['size']['h']})</h2>
<img src="{atlas['meta']['image']}">{rows}"""


def cmd_pack(args):
    manifest_path = FRAMES / "manifest.json"
    if not manifest_path.exists():
        sys.exit("[pack] work/frames/manifest.json 없음. forge cut 먼저.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fps_map = parse_fps(args.fps)
    frames_by_anim = []
    for name, count in manifest["anims"]:
        flist = []
        for i in range(count):
            p = FRAMES / f"{name}_{i}.png"
            if not p.exists():
                sys.exit(f"[pack] 프레임 누락: {p.name} — forge cut을 다시 실행하세요.")
            flist.append((f"{name}_{i}", Image.open(p).convert("RGBA")))
        frames_by_anim.append((name, flist))
    fs = manifest["frameSize"]
    out = ATLAS / args.name
    out.mkdir(parents=True, exist_ok=True)
    sheet, atlas = build_atlas(frames_by_anim, (fs["w"], fs["h"]),
                               f"{args.name}.png", fps_map)
    sheet.save(out / f"{args.name}.png")
    (out / "atlas.json").write_text(
        json.dumps(atlas, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, flist in frames_by_anim:
        _save_gif(flist, fps_map.get(name, 8), out / f"preview_{name}.gif")
    (out / "preview.html").write_text(_preview_html(args.name, atlas), encoding="utf-8")
    print(f"[pack] 완료 → {out}\n[pack] 검수: {out / 'preview.html'} 를 브라우저로 여세요.")
    return 0


def cmd_promote(args):
    src = ATLAS / args.name
    if not (src / "atlas.json").exists():
        sys.exit(f"[promote] {src} 에 atlas.json 없음. forge pack 먼저.")
    dst = APPROVED / args.name
    dst.mkdir(parents=True, exist_ok=True)
    for fname in (f"{args.name}.png", "atlas.json"):
        shutil.copy2(src / fname, dst / fname)
    print(f"[promote] 승격: {dst}")
    return 0


def cmd_pull(args):
    res = subprocess.run(["adb", "devices"], capture_output=True, text=True)
    devices = [l for l in res.stdout.splitlines()[1:] if l.strip().endswith("device")]
    if not devices:
        print("[pull] 기기 미연결: USB 연결과 디버깅 허용 후 `adb devices` 확인")
        return 1
    ls = subprocess.run(["adb", "shell", "ls", "/sdcard/Download"],
                        capture_output=True, text=True)
    names = [n.strip() for n in ls.stdout.split()
             if re.fullmatch(r"sprite_.*\.png", n.strip())]
    INCOMING.mkdir(parents=True, exist_ok=True)
    new = [n for n in names if not (INCOMING / n).exists()]
    if not new:
        print(f"[pull] 새 파일 없음 (기기 {len(names)}개 모두 수집됨)")
        return 0
    for n in new:
        subprocess.run(["adb", "pull", f"/sdcard/Download/{n}", str(INCOMING / n)],
                       check=True)
        print(f"[pull] 수집: {n}")
    return 0


def cmd_all(args):
    if cmd_pull(args) != 0:
        if list(INCOMING.glob("*.png")):
            print("[all] 경고: pull 실패했지만 incoming에 기존 파일이 있어 계속합니다.")
        else:
            sys.exit("[all] pull 실패 + incoming 비어 있음. 중단.")
    if cmd_cut(args) != 0:
        return 1
    return cmd_pack(args)
```

`main()` 서브파서를 최종형으로 교체 — `sub.add_parser("pack"...)`/`promote`/`all` 부분:
```python
    p_pack = sub.add_parser("pack", help="시트 재조립 + atlas.json + 프리뷰")
    p_pack.add_argument("--name", default="hero")
    p_pack.add_argument("--fps", default=DEFAULT_FPS)

    p_promote = sub.add_parser("promote", help="검수 통과분을 assets/approved/로 승격")
    p_promote.add_argument("name")

    p_all = sub.add_parser("all", help="pull → cut → pack 연속 실행")
    p_all.add_argument("--name", default="hero")
    p_all.add_argument("--input", default=None)
    p_all.add_argument("--grid", default=DEFAULT_GRID)
    p_all.add_argument("--anims", default=DEFAULT_ANIMS)
    p_all.add_argument("--size", type=int, default=None)
    p_all.add_argument("--tolerance", type=int, default=24)
    p_all.add_argument("--fps", default=DEFAULT_FPS)
```
`handlers` 딕셔너리를:
```python
    handlers = {"demo": cmd_demo, "pull": cmd_pull, "cut": cmd_cut,
                "pack": cmd_pack, "promote": cmd_promote, "all": cmd_all}
```
`promote`는 위치 인자를 쓰므로 `cmd_promote(args)`에서 `args.name` 그대로 동작.

- [ ] **Step 4: 테스트 통과 + 실물 파이프라인 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v`
Expected: 14 passed

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python forge/forge.py cut --size 128 && python forge/forge.py pack --name hero && python forge/forge.py promote hero && ls assets/approved/hero/`
Expected: `atlas.json  hero.png` — **이것이 Task 6~8 게임의 입력 데이터가 된다.**

- [ ] **Step 5: 프리뷰 육안 검수**

`forge/work/atlas/hero/preview.html` 을 브라우저로 열어 idle/run/jump GIF가 재생되고 프레임 떨림이 없는지 확인. (합성 데모 캐릭터라 어색해도 무방 — 바닥 정렬만 확인)

---

