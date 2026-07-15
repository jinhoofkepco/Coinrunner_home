### Task 0: 스캐폴드와 개발 환경

**Files:**
- Create: `.gitignore`
- Create: `forge/forge.py` (스켈레톤)
- Create: `forge/test_forge.py` (빈 테스트 파일)

**Interfaces:**
- Produces: 서브커맨드 디스패처 `main()`, 경로 상수 `ROOT/WORK/INCOMING/FRAMES/ATLAS/APPROVED` — 이후 모든 forge 태스크가 이 상수를 사용.

- [ ] **Step 1: pytest 설치**

Run: `python -m pip install pytest`
Expected: `Successfully installed ...` (이미 있으면 `Requirement already satisfied`)

- [ ] **Step 2: .gitignore 작성**

`GameForge/.gitignore`:
```gitignore
forge/work/
__pycache__/
.pytest_cache/
app/.gradle/
app/build/
app/app/build/
app/local.properties
```

- [ ] **Step 3: forge.py 스켈레톤 작성**

`forge/forge.py`:
```python
#!/usr/bin/env python3
"""GameForge 에셋 파이프라인 CLI. 스펙: docs/PIPELINE.md"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # GameForge/
WORK = ROOT / "forge" / "work"
INCOMING = WORK / "incoming"
FRAMES = WORK / "frames"
ATLAS = WORK / "atlas"
APPROVED = ROOT / "assets" / "approved"
GENERATOR = "forge v0.1"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="forge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="합성 데모 시트를 work/incoming/에 생성 (폰 없이 개발용)")
    sub.add_parser("pull", help="adb로 기기 Download/sprite_*.png 수집")
    sub.add_parser("cut", help="배경 제거 + 슬라이스 + 정규화")
    sub.add_parser("pack", help="시트 재조립 + atlas.json + 프리뷰")
    sub.add_parser("promote", help="검수 통과분을 assets/approved/로 승격")
    sub.add_parser("all", help="pull → cut → pack 연속 실행")
    args = parser.parse_args(argv)
    print(f"[forge] {args.command}: 아직 구현되지 않음")
    return 1


if __name__ == "__main__":
    sys.exit(main())
```

`forge/test_forge.py`:
```python
"""forge.py cut 로직 유닛테스트 (PIPELINE.md §6.6)."""
```

- [ ] **Step 4: 스켈레톤 실행 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python forge/forge.py demo`
Expected: `[forge] demo: 아직 구현되지 않음` 출력, 종료 코드 1

---

