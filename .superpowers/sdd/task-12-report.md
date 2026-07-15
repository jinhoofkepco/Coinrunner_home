# Task 12 Report — 적응형 분할 회귀 테스트 RED

## 변경 범위

- 수정: `forge/test_forge.py`
- production code: 수정하지 않음
- 확인 시점 `forge/forge.py` SHA-256:
  `B4A9149CED31CFA9B93C47C38C0E4F9B24AA5107746C518950257A9DE17BA936`

기존 `test_slice_grid_rejects_nondivisible_image`는 새 계약과 충돌하지 않도록
`test_slice_grid_rejects_nondivisible_image_without_gutters`로 의미를 좁혔다.
완전 불투명 전경이 가로/세로 전체를 이어 실제 가터가 없는 비분할 시트만
계속 `ValueError`여야 한다는 안전 계약이다.

## 추가한 회귀 계약

1. `test_slice_grid_adaptive_nondivisible_gutters_are_row_major`
   - 125×127 RGBA, 4×4, 명목 1/4 경계에서 어긋난 투명 가터를 사용한다.
   - 16개의 고유 색 전경이 행 우선 순서로 각각 한 셀에만 남아야 한다.
2. `test_slice_grid_adaptive_gutter_keeps_last_row_out_of_previous_row`
   - 네 번째 행 전경이 명목 3/4 Y 경계보다 위에서 시작한다.
   - 실제 투명 가터를 기준으로 잘라 세 번째 행 오염이 없고 네 번째 행의
     모든 전경 픽셀이 보존되어야 한다.
3. `test_slice_grid_adaptive_rejects_cell_without_dominant_component`
   - 두 번째 셀이 완전히 비었거나 서로 떨어진 1px 잡음만 가진 두 경우를
     모두 `ValueError`로 거부해야 한다.
4. `test_slice_grid_adaptive_preserves_one_by_one_contract`
   - 1×1은 원본 크기와 픽셀을 그대로 보존해야 한다.
5. `test_cut_sheet_common_scale_is_independent_of_detected_cell_width`
   - 폭이 서로 다른 두 셀에 동일한 20×20 전경을 둔다.
   - `size=128` 결과의 두 전경 bbox 크기가 같아야 한다.

외부 파일이나 네트워크 없이 작은 결정적 Pillow 합성 이미지로만 구성했다.

## RED 검증 1 — 관련 테스트

명령:

```powershell
python -m pytest forge/test_forge.py -q -k "adaptive or gutter or nondivisible or common_scale"
```

결과:

```text
..FFFF.F                                                                 [100%]
5 failed, 3 passed, 103 deselected in 1.37s
```

실패와 원인:

- `test_slice_grid_adaptive_nondivisible_gutters_are_row_major`
  - `ValueError: 이미지 크기 125x127를 그리드 4x4로 정확히 나눌 수 없음`
- `test_slice_grid_adaptive_gutter_keeps_last_row_out_of_previous_row`
  - `ValueError: 이미지 크기 125x127를 그리드 4x4로 정확히 나눌 수 없음`
- `test_slice_grid_adaptive_rejects_cell_without_dominant_component[empty]`
  - `Failed: DID NOT RAISE ValueError`
- `test_slice_grid_adaptive_rejects_cell_without_dominant_component[noise-only]`
  - `Failed: DID NOT RAISE ValueError`
- `test_cut_sheet_common_scale_is_independent_of_detected_cell_width`
  - `ValueError: 이미지 크기 91x40를 그리드 2x1로 정확히 나눌 수 없음`

즉, 실패는 오타나 fixture 오류가 아니라 현재 구현에 적응형 경계 탐색,
셀 유효성 검사, 공통 배율 처리가 없어서 발생했다.

## RED 검증 2 — 전체 테스트

명령:

```powershell
python -m pytest forge/test_forge.py -q
```

결과:

```text
........................................................................ [ 64%]
FFFF.F.................................                                  [100%]
5 failed, 106 passed in 2.97s
```

전체 실패 5개는 위에 열거한 새 회귀 테스트뿐이다. 기존 105개 테스트는 모두
통과했고, 새 1×1 보존 테스트도 현재 구현에서 통과해 총 106개가 통과했다.

## 다음 구현 단계

- Task 13에서 실제 투명 가터 투영, 비균등 경계 crop, 셀 dominant-component
  검증을 구현하면 앞의 적응형/거부 테스트 4개를 GREEN으로 만든다.
- Task 14에서 모든 셀에 동일한 isotropic scale을 적용해 공통 배율 테스트를
  GREEN으로 만든다.

