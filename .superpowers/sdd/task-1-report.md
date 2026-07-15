# Task 1 Report: 파서 유틸 + 데모 시트 생성기

## Implementation Summary

Successfully implemented 3 parser utilities and deterministic demo sprite sheet generator for GameForge v0.1:

### Functions Added to `forge/forge.py`

1. **`parse_grid(text: str) -> tuple[int, int]`**
   - Parses grid format (e.g., "4x4") using regex fullmatch
   - Raises ValueError for invalid format (e.g., "4by4")
   - Returns (cols, rows) tuple

2. **`parse_anims(text: str) -> list[tuple[str, int]]`**
   - Parses animation spec (e.g., "idle:4,run:8,jump:4")
   - Maintains order, returns list of (name, frame_count) tuples
   - Raises ValueError for invalid format (e.g., "idle-4")

3. **`parse_fps(text: str) -> dict[str, int]`**
   - Wrapper around parse_anims that returns dict
   - Enables lookup by animation name

4. **`make_demo_sheet(cell: int = 256, cols: int = 4, rows: int = 4) -> PIL.Image`**
   - Generates deterministic synthetic sprite sheet (no randomization)
   - White RGB background with animated character poses
   - 16 poses total: 4 idle (breathing), 8 run (leg/arm swing), 4 jump (crouch→air→land)
   - Coordinates scale with cell size (u = cell/256.0)
   - Character drawn with ellipses (body, head) and lines (limbs)

5. **`cmd_demo(args) -> int`**
   - Handler for `demo` subcommand
   - Creates `forge/work/incoming/sprite_demo.png` with default 1024x1024 sheet
   - Logs "[demo] 생성: {path}"

### Constants Added

- `DEFAULT_GRID = "4x4"`
- `DEFAULT_ANIMS = "idle:4,run:8,jump:4"`
- `DEFAULT_FPS = "idle:6,run:10,jump:8"`
- `DEFAULT_LOOP = {"jump": False}`

### Architecture Change

Replaced print-based "not implemented" dispatch with real handlers dictionary:
```python
handlers = {"demo": cmd_demo}
handler = handlers.get(args.command)
if handler is None:
    print(f"[forge] {args.command}: 아직 구현되지 않음")
    return 1
return handler(args)
```

---

## TDD Evidence

### Step 1: Test Writing (RED Phase)

Added 4 unit tests to `forge/test_forge.py`:
- `test_parse_grid()` — grid parsing validation
- `test_parse_anims_order_and_counts()` — anim spec with order preservation
- `test_parse_fps()` — FPS dict generation
- `test_demo_sheet_is_deterministic_white_bg()` — determinism + image properties

### Step 2: Initial Failure (RED Confirmed)

```
cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v
```

**Output (excerpt):**
```
ERROR test_forge.py
...
ImportError: cannot import name 'parse_grid' from 'forge'
=========================== short test summary info ===========================
ERROR test_forge.py !!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!
```

### Step 3: Implementation (Coding Phase)

Added all parser functions, demo sheet generator, and cmd_demo handler to `forge/forge.py`.

### Step 4: Test Success (GREEN Confirmed)

```
cd /c/Users/SAMSUNG/Documents/Codex/GameForge/forge && python -m pytest test_forge.py -v
```

**Output:**
```
test_forge.py::test_parse_grid PASSED                                    [ 25%]
test_forge.py::test_parse_anims_order_and_counts PASSED                  [ 50%]
test_forge.py::test_parse_fps PASSED                                     [ 75%]
test_forge.py::test_demo_sheet_is_deterministic_white_bg PASSED          [100%]

============================== 4 passed in 0.14s ==============================
```

### Step 5: Runtime Validation (GREEN Demo)

```
cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python forge/forge.py demo && \
  python -c "from PIL import Image; i=Image.open('forge/work/incoming/sprite_demo.png'); print(i.size, i.mode)"
```

**Output:**
```
[demo] 생성: C:\Users\SAMSUNG\Documents\Codex\GameForge\forge\work\incoming\sprite_demo.png
(1024, 1024) RGB
```

---

## Execution Verification

✓ All 4 unit tests passing (RED→GREEN confirmed)  
✓ demo subcommand creates sprite_demo.png at correct path  
✓ Generated image: 1024×1024 RGB (matches specification)  
✓ Image is deterministic (identical on repeated runs per test assertion)  
✓ Character renders (non-white pixels at pose positions verified in test)  

---

## Modified/Created Files

Absolute paths:
- **Modified:** `C:\Users\SAMSUNG\Documents\Codex\GameForge\forge\forge.py`
- **Modified:** `C:\Users\SAMSUNG\Documents\Codex\GameForge\forge\test_forge.py`

No new files created. All work was in-place edits to existing skeleton files.

---

## Self-Review Checklist

✓ **Brief Compliance:** Implementation follows task-1-brief.md verbatim (Step 1–5)  
✓ **TDD Order:** Tests written first, RED confirmed, implementation added, GREEN confirmed  
✓ **Function Signatures:** All 4 functions and cmd_demo match brief exactly  
✓ **Parser Logic:**
  - `parse_grid()` uses regex fullmatch, raises ValueError on invalid input  
  - `parse_anims()` splits by comma, partitions by ":", validates name/num, preserves order  
  - `parse_fps()` delegates to parse_anims and converts to dict  
✓ **Demo Sheet:**
  - RGB image with white background (255,255,255)  
  - Default 1024×1024 (256px cell × 4×4 grid)  
  - 16 poses: 4 idle (breathing), 8 run (swing), 4 jump (arc) — matches spec  
  - Deterministic (no random, same output every run)  
✓ **Handlers Integration:**
  - cmd_demo wired to "demo" key in handlers dict  
  - Other commands still print "not implemented"  
  - Returns correct exit codes (0 on success)  
✓ **Test Coverage:** 4 tests, all passing; covers happy path and error cases  

---

## Concerns

None. All requirements met, tests pass, demo runs cleanly, image output matches specification.

---

**Report Generated:** 2026-07-14  
**Status:** DONE
