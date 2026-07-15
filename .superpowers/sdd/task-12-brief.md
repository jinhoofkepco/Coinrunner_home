# Task 12 Brief — 적응형 분할 회귀 테스트

## Objective

`forge/test_forge.py`에 실제 1254×1254 AI 시트의 실패 특성을 축소 재현하는 테스트를 먼저 추가한다. 이 태스크에서는 production code를 수정하지 않는다. 새 테스트는 RED 상태여야 하며 기존 105개 테스트는 새 테스트를 제외하면 유지되어야 한다.

## Required cases

1. 비분할 크기의 4×4 합성 RGBA 시트에 넓은 투명 가터가 있고, 실제 가터가 명목 1/4 경계와 다를 때 16 셀을 행 우선으로 분리해야 한다.
2. 마지막 행 전경이 명목 Y 경계를 넘어도 실제 빈 가터가 있으면 그 전경이 위 행에 섞이지 않아야 한다.
3. 가로 또는 세로 전체를 전경이 이어 명확한 가터가 없을 때 안전하게 `ValueError`여야 한다.
4. 빈 셀/지배적 요소 부재를 거부해야 한다.
5. 셀 폭이 달라도 같은 크기의 전경은 `cut_sheet(..., size=128)` 결과에서 같은 bbox 크기를 가져야 한다.
6. 기존 exact-grid와 1×1 계약은 보존한다.

## Constraints

- 테스트 helper는 결정적이고 작게 만든다.
- 외부 fixture 파일/네트워크를 쓰지 않는다.
- 현재 구현에서 실패하는 새 테스트와 실패 출력 전체를 보고한다.
- 테스트 때문에 기존 production 동작을 편법으로 맞추지 않는다.
- 파일 수정은 `apply_patch`를 사용한다.

## Verification

```powershell
python -m pytest forge/test_forge.py -q -k "adaptive or gutter or nondivisible or common_scale"
python -m pytest forge/test_forge.py -q
```

첫 명령은 새 테스트가 의도대로 실패해야 한다. 두 번째 명령의 기존 실패가 새 테스트로만 한정되는지 보고한다.

## Deliverable

- Modified: `forge/test_forge.py`
- Create/Update: `.superpowers/sdd/task-12-report.md`
- Production files unchanged.
