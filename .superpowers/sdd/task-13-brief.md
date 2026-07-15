# Task 13 Brief — 가터 투영과 셀 유효성 검사

## Objective

Task 12의 새 RED 테스트 중 적응형 분할/안전 거부 테스트를 GREEN으로 만든다. 공통 scale 테스트는 Task 14가 맡으므로 이 태스크에서 무리하게 맞추지 않는다.

## Production changes

- Modify: `forge/forge.py`
- Tests may be refined only when a fixture defect가 입증된 경우에 한한다.
- Create/Update: `.superpowers/sdd/task-13-report.md`

## Required behavior

1. `slice_grid(img, cols, rows)`는 `alpha >= 8` 투영을 사용해 각 명목 경계 주변의 넓은 0/저점유 연속 구간을 찾는다.
2. 비분할 이미지도 실제 X/Y 가터가 명확하면 `[0, internal..., length]` 경계로 모든 픽셀을 한 번씩 crop한다.
3. 단순 비례 분할선은 foreground를 통과할 수 있으므로 fallback으로 자동 승인하지 않는다.
4. 경계 후보가 없거나 모호하면 한국어 `ValueError`로 안전하게 실패한다.
5. 각 셀은 하나 이상의 유효 dominant connected component를 가져야 한다. 완전 빈 셀과 서로 떨어진 1px 잡음만 있는 셀은 실패한다. 같은 셀의 작은 분리 액세서리는 삭제하지 않는다.
6. 검출 경계와 이미지 바깥 경계에 foreground가 직접 접촉하면 잘림 가능성으로 실패한다.
7. `1×1`은 원본 픽셀과 크기를 그대로 보존한다.
8. 기존 exact-grid 테스트/CLI 계약을 깨뜨리지 않는다.

## Performance requirement

`remove_background()`는 실제 1254 PNG의 네 모서리 RGB가 허용오차 안에서 사실상 같은 배경일 때 전체 flood-fill을 네 번 반복하지 않아야 한다. 허용오차 안의 corner seed 색을 한 그룹으로 묶고 한 BFS에서 여러 seed를 처리하되, 서로 멀리 떨어진 corner 색을 독립 처리하는 기존 테스트는 보존한다. 내부의 배경색 섬은 계속 불투명해야 한다.

## TDD verification

먼저 현재 RED 상태를 재확인한다.

```powershell
python -m pytest forge/test_forge.py -q -k "adaptive or gutter or nondivisible"
```

구현 후:

```powershell
python -m pytest forge/test_forge.py -q -k "background or adaptive or gutter or slice or component or nondivisible"
```

Expected: 적응형/안전 거부 테스트 GREEN. `common_scale`은 이 태스크 선택식에서 제외한다.

전체 확인:

```powershell
python -m pytest forge/test_forge.py -q
```

Expected: Task 14의 `test_cut_sheet_common_scale_is_independent_of_detected_cell_width`만 실패하거나, 구현 구조상 자연스럽게 통과하면 그 이유를 보고한다. 다른 회귀 실패는 허용하지 않는다.

실제 파일 스모크(쓰기 없는 helper 호출 또는 임시 폴더 사용):

```powershell
python forge/forge.py cut --input forge/work/incoming/sprite_chrome_20260715_073156.png --size 128
```

1254×1254에서 `정확히 나눌 수 없음` 오류가 사라지고 16개 셀이 검출되어야 한다. Task 14 전이므로 크기 결과는 최종 승인하지 않는다.

## Constraints

- Pillow와 표준 라이브러리만 사용한다.
- production edits는 `apply_patch`만 사용한다.
- 행/열마다 픽셀 객체 접근을 불필요하게 반복하지 않도록 alpha bytes/histogram을 활용한다.
- 오류를 삼키거나 경고만 내고 잘못된 분할을 진행하지 않는다.
- 범위 밖 docs/Java/game 파일을 수정하지 않는다.
