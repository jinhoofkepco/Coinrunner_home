# Task 13 Report — 가터 투영과 셀 유효성 검사

## 범위

- Production 수정: `forge/forge.py`
- 테스트 수정: 없음 (Task 12가 추가한 RED 테스트를 그대로 사용)
- 공통 scale 로직: 수정하지 않음 (Task 14 범위)

## RED 재현

명령:

```powershell
python -m pytest forge/test_forge.py -q -k "adaptive or gutter or nondivisible"
```

결과:

```text
4 failed, 3 passed, 104 deselected
```

재현된 원인은 다음 두 가지였다.

1. `slice_grid()`가 크기 나머지만 검사하여 125×127처럼 실제 투명 가터가 있는 비분할 시트도 즉시 거부했다.
2. 정확히 나뉘는 입력은 셀의 내용 검증 없이 통과하여 빈 셀과 분리된 1px 잡음만 있는 셀도 승인했다.

## 구현

- `alpha >= 8` 바이트를 한 번 순회해 X/Y 점유 투영을 만든다.
- 각 명목 경계의 ±40% 셀 폭에서 넓은 저점유 연속 구간을 찾고, 그 안의 완전한 0점유 구간 중앙을 seam으로 사용한다.
- 후보가 없거나 비슷한 후보가 둘 이상이거나 seam 양옆에 foreground가 있으면 한국어 `ValueError`로 실패한다.
- 크기가 정확히 나뉘고 기존 명목 seam 자체가 비어 있으면 기존 seam을 우선해 exact-grid resize 계약을 보존한다.
- 명목 seam이 비어 있지 않은 부분 투명 이미지는 단순 비례 분할로 fallback하지 않는다.
- alpha가 완전히 불투명하여 배경/피사체를 구분할 수 없는 기존 exact-grid fixture에 한해서만 레거시 등분을 보존한다.
- 적응형/안전 exact 경로에서는 바깥 네 경계에 foreground가 닿으면 실패한다.
- 모든 셀에 8-연결 dominant component가 있는지 검사한다. 빈 셀과 1px 잡음 묶음은 실패하며 원본 픽셀은 삭제하지 않는다.
- `1×1`은 원본 복사본과 원래 크기를 그대로 반환한다.
- `remove_background()`는 tolerance 안의 corner RGB를 그룹화하고, 그룹마다 하나의 multi-source BFS만 수행한다. 서로 먼 corner 색은 독립 그룹으로 남는다.
- flood-fill은 Pillow `PixelAccess` 반복 대신 RGBA bytearray를 사용한다.

## GREEN 및 회귀 확인

선택 테스트:

```powershell
python -m pytest forge/test_forge.py -q -k "background or adaptive or gutter or slice or component or nondivisible or size_resizes_cells_before_trim"
```

결과:

```text
20 passed, 91 deselected
```

구문 검사:

```powershell
python -m py_compile forge/forge.py
```

결과: exit 0.

전체 테스트:

```powershell
python -m pytest forge/test_forge.py -q
```

결과:

```text
1 failed, 110 passed
```

유일한 실패는 Task 14 소유인 아래 테스트다.

```text
test_cut_sheet_common_scale_is_independent_of_detected_cell_width
expected equal bbox sizes, got (73, 64) and (46, 64)
```

Task 13의 적응형 분할, 안전 거부, component, 배경 제거 및 기존 exact-grid 테스트에는 회귀가 없다.

## 실제 Chrome 이미지 smoke

CLI 실행:

```powershell
python forge/forge.py cut --input forge/work/incoming/sprite_chrome_20260715_073156.png --size 128
```

결과: exit 0, `forge/work/frames`에 `idle_0..3`, `run_0..7`, `jump_0..3` 총 16 PNG 생성. 전체 CLI 경과 시간은 16.026초였다.

최종 쓰기 없는 helper 검증:

```text
source=(1254, 1254)
x_bounds=[0, 315, 624, 926, 1254]
y_bounds=[0, 323, 621, 906, 1254]
cells=16
nominal_size=(313, 313)
elapsed=10.779s
```

별도 계측에서 `remove_background()` 단독 경과 시간은 7.817초였다. 네 corner의 거의 같은 배경색을 네 차례 전체 순회하던 경로가 한 그룹의 한 번 순회로 줄었다.

## Task 14 인계

적응형 crop 결과의 실제 셀 폭/높이는 서로 다르다. 현재 `cut_sheet()`는 각 셀 전체를 동일 target 크기로 따로 resize하므로 같은 크기의 피사체도 셀 폭에 따라 서로 다른 X 배율을 받는다. Task 14는 crop된 셀별 resize가 아니라 모든 프레임 content에 하나의 공통 isotropic scale을 적용해야 한다.
