# GameForge v0.1 Task 3 실행 보고서

## 상태

- Task 3 순수 이미지 코어를 `forge/forge.py`에 구현했다.
- 기존 20개 테스트를 보존하고 브리프/교정사항 12 케이스와 리뷰 보강 3개를 추가해 총 35개를 통과했다.
- Git 명령과 커밋은 수행하지 않았다.

## 요구사항 기준

- `.superpowers/sdd/task-3-brief.md`
- `.superpowers/sdd/preflight-corrections.md` Task 3 및 공통
- `.superpowers/sdd/global-constraints.md`
- `docs/PIPELINE.md` §2.3, §6.6

## 구현

### `forge/forge.py`

- `slice_grid(img, cols, rows)`
  - 행 우선으로 셀을 crop한다.
  - 열/행이 0 이하이면 `ValueError`를 발생시킨다.
  - 이미지 폭/높이가 그리드로 정확히 나누어지지 않으면 `ValueError`를 발생시켜 픽셀이 조용히 버려지는 것을 막는다.
- `map_anims(anims, n_cells)`
  - 강화된 `parse_anims` 출력을 `<anim>_<n>` ID 순서로 펼친다.
  - 합계와 셀 수가 다르면 `ValueError`를 발생시킨다.
- `trim(img)`
  - RGBA 전체가 아닌 `img.getchannel("A").getbbox()`를 사용해 투명-흰 RGB 픽셀이 바운딩 박스에 잡히지 않도록 했다.
  - 완전 투명 프레임은 `(None, None)`을 반환한다.
- `normalize_frame(content, canvas_size)`
  - 투명 RGBA 캔버스에 내용을 바닥-중앙 정렬한다.
- `alpha_ratio(img)`
  - 히스토그램의 알파 8..255 픽셀 비율을 계산한다.
- `cut_sheet(...)`
  - 기존 `remove_background`를 재사용한다.
  - 배경 제거 → 슬라이스 → ID 매핑 → nearest-neighbor 셀 전체 스케일 → 트림 → 바닥-중앙 정규화 → 알파 경고 순으로 처리한다.
  - 셀 전체를 같은 비율로 먼저 스케일해 프레임 간 상대 크기를 보존한다.
  - 알파 비율 `< 0.02`와 `> 0.90` 경고를 생성한다.

### `forge/test_forge.py`

- 브리프의 행 우선 슬라이스, 애니메이션 ID/불일치, 알파 기준 트림, 바닥-중앙 정규화, 50% 알파 비율, end-to-end 상대 크기 보존 테스트를 추가했다.
- 교정사항을 위해 `(0, 1)`, `(1, 0)`, `(-1, 1)`, `(1, -1)` 그리드 케이스와 폭/높이 비가분 이미지 2 케이스가 모두 `ValueError`인지 검증했다.
- 리뷰 보강으로 `size=40` 스케일 분기, 알파 7/8 경계, `<2%` / `>90%` 경고 계약을 직접 검증했다.

## TDD RED → GREEN 증거

### 기준선

Command:

```text
cd C:\Users\SAMSUNG\Documents\Codex\GameForge\forge
python -m pytest test_forge.py -v
```

Output summary:

```text
collected 20 items
============================= 20 passed in 0.17s ==============================
```

### RED

신규 테스트를 먼저 추가하고 `forge.py`는 변경하지 않은 상태에서 실행했다.

Command:

```text
cd C:\Users\SAMSUNG\Documents\Codex\GameForge\forge
python -m pytest test_forge.py -v
```

Output summary (exit code 1):

```text
collected 0 items / 1 error
E   ImportError: cannot import name 'slice_grid' from 'forge'
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
============================== 1 error in 0.77s ===============================
```

브리프가 지정한 `from forge import ...` 형태이므로 모듈 단위 import에서 기능 부재가 즉시 증명되어 기존 테스트 실행 전 수집이 중단되었다. 오타나 환경 오류가 아닌 예상한 RED였다.

### GREEN

최소 구현 후 같은 명령을 재실행했다.

```text
collected 32 items
============================= 32 passed in 0.28s ==============================
```

## Fix Review

독립 코드리뷰는 기능 결함이나 Critical 이슈는 없다고 평가했으나, `size`를 지정한 resize 분기가 기존 end-to-end 테스트에서 직접 보호되지 않는다고 지적했다. 다음을 보강했다.

- `test_cut_sheet_size_resizes_cells_before_trim`: `size=40`, 반환 frame size `(40, 40)`, 5×5 → 10×10, 10×10 → 20×20, 두 도형의 바닥 `y=40`을 검증한다.
- `test_alpha_ratio_includes_alpha_eight_but_not_seven`: 알파 7은 제외하고 8은 포함한다.
- `test_cut_sheet_emits_alpha_ratio_warnings`: `<2%` 빈 프레임과 `>90%` 배경 제거 실패 의심 경고를 모두 검증한다.

### Resize 변이 검증

`cell.resize(...)` 분기를 잠시 `if False and target != (cw, ch)`로 무력화한 후 아래 명령을 실행했다.

```text
cd C:\Users\SAMSUNG\Documents\Codex\GameForge\forge
python -m pytest test_forge.py::test_cut_sheet_size_resizes_cells_before_trim -v
```

Expected failure (exit code 1):

```text
collected 1 item
test_forge.py::test_cut_sheet_size_resizes_cells_before_trim FAILED
E       AssertionError: assert (5, 5) == (10, 10)
============================== 1 failed in 0.36s ==============================
```

이로써 해당 테스트가 resize 로직을 실제로 보호함을 확인했다. 변이를 즉시 원복한 뒤 전체 검증을 다시 수행했다.

## 최종 검증

Command:

```text
cd C:\Users\SAMSUNG\Documents\Codex\GameForge
python -m pytest -v
```

Output summary:

```text
collected 35 items
============================= 35 passed in 0.25s ==============================
```

Command:

```text
python -m py_compile forge/forge.py forge/test_forge.py
```

Output summary:

```text
exit code 0; stdout/stderr 없음
```

## 변경 파일

- `forge/forge.py`
- `forge/test_forge.py`
- `.superpowers/sdd/task-3-report.md`

## 셀프리뷰

- [x] 순수 코어 6개 인터페이스의 이름, 인자, 반환 형태가 브리프와 일치한다.
- [x] `slice_grid`는 행 우선이고 비양수 그리드와 폭/높이 비가분 입력을 명시적으로 거부한다.
- [x] 트림은 RGBA 전체가 아닌 알파 채널만 사용한다.
- [x] 정규화는 프레임별 바닥-중앙 정렬과 상대 크기 보존을 픽셀 좌표로 검증한다.
- [x] `size` resize 분기가 실제 테스트로 보호되며, 분기 무력화 변이에서 예상대로 실패했다.
- [x] 알파 7/8 경계와 두 경고 임계값을 회귀 테스트로 고정했다.
- [x] 기존 `remove_background` 경로와 파서가 만드는 애니메이션 튜플 형식을 재사용한다.
- [x] Pillow 외 런타임 의존성을 추가하지 않았다.
- [x] 지정된 코드/테스트/보고서 외 파일은 수정하지 않았다.
- [x] 커밋 및 기타 Git 작업을 수행하지 않았다.

## 우려 및 후속 범위

- `slice_grid`는 직접 API 호출 시 열/행이 정수인 것을 전제한다. 정상 CLI 경로에서는 강화된 `parse_grid`가 정수를 보장하므로 Task 3 계약에는 문제가 없다.
- `cut` CLI 연결, `--size >= 1`, `--tolerance 0..255` CLI 오류 처리는 예정된 Task 4 범위이며 이번 작업에서 변경하지 않았다.
