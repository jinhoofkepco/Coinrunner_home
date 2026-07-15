# Task 14 Brief — 전 프레임 공통 배율과 분할 진단

## Objective

Task 13의 적응형 불균등 셀을 `cut_sheet()`가 각기 다른 비율로 늘리지 않게 한다. 모든 프레임에 하나의 isotropic scale을 적용하고, 결과는 기존 128×128 bottom-center 렌더 캔버스에 정규화한다.

## Prerequisite

Task 13 완료 후 시작한다. `test_cut_sheet_common_scale_is_independent_of_detected_cell_width`가 RED인지 재확인하고, 다른 테스트가 GREEN인지 확인한다.

## Files

- Modify: `forge/forge.py`
- Modify test only when adding precise regression coverage: `forge/test_forge.py`
- Create/Update: `.superpowers/sdd/task-14-report.md`

## Required behavior

1. `cut_sheet()`는 셀 이미지를 셀별 target 크기로 먼저 resize하지 않는다.
2. 모든 셀을 원본 해상도에서 trim한 뒤 공통 scale을 한 번 계산한다.
3. 명시적 `--size N`에서는 명목 셀 크기 `(source_width/cols, source_height/rows)`를 N에 맞추는 isotropic scale을 기본으로 한다.
4. 어떤 trimmed content라도 target을 넘으면 전 프레임 scale을 함께 낮춰 모두 들어가게 한다. 프레임별 별도 축소는 금지한다.
5. `--size`가 없을 때 frame canvas는 기존 호환 가능한 정수 명목 셀 크기이며, 모든 프레임에 scale 1.0을 기본으로 한다. 필요하면 전체만 함께 축소한다.
6. resize는 가로/세로 동일 scale, `Image.Resampling.NEAREST`, 최소 1px를 사용한다.
7. 각 scaled content는 `normalize_frame()`로 bottom-center에 배치한다. 이 기준은 렌더 root이며 해부학적 collision anchor가 아니다.
8. 기존 상대 크기 보존 테스트, 빈/배경 경고, 1×1, exact grid, atomic CLI 동작을 유지한다.

## Suggested interface

구현이 명확해진다면 `slice_grid()`가 diagnostics(경계/모드)를 반환하도록 공개 tuple 계약을 깨지 말고 내부 helper를 둔다. 예:

- `_grid_boundaries(img, cols, rows) -> (x_bounds, y_bounds, mode)`
- `_common_content_scale(contents, nominal_cell, target) -> float`

`slice_grid()`의 기존 `(cells, (cw, ch))` 반환은 유지한다. CLI 경계 출력은 선택적으로 `cut_sheet` warnings나 별도 diagnostic helper를 사용하되 테스트/API를 전역 상태에 의존시키지 않는다.

## TDD verification

RED:

```powershell
python -m pytest forge/test_forge.py -q -k "common_scale"
```

GREEN:

```powershell
python -m pytest forge/test_forge.py -q -k "common_scale or scale_preserved or normalize or adaptive"
python -m pytest forge/test_forge.py -q
python -m py_compile forge/forge.py
```

실제 파일:

```powershell
python forge/forge.py all --input forge/work/incoming/sprite_chrome_20260715_073156.png --name hero --size 128
```

Expected: 16 frames + atlas/GIF 생성. 이 태스크에서는 아직 `promote`하지 않는다.

## Self-check

실제 16 결과의 alpha bbox 폭/높이를 출력해 독립 셀 resize로 인한 비정상 배율 차이가 없는지 확인한다. idle 4장은 거의 같은 bbox 크기여야 하고, run/jump 변화는 포즈에서 기인해야 한다. 경계 오염/잘림 여부는 contact sheet로 확인한다.

## Constraints

- Pillow/표준 라이브러리만 사용한다.
- production edits는 `apply_patch`만 사용한다.
- atlas pivot 스키마나 game renderer를 이 태스크에서 변경하지 않는다.
- 실제 결과를 시각 검수하기 전 `promote`하지 않는다.
