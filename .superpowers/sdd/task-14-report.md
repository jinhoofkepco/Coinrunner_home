# Task 14 Report — 공통 등방 배율과 분할 진단

## 범위

- `cut_sheet()`의 셀별 128×128 비등방 resize를 제거했다.
- 모든 원본 셀을 먼저 alpha trim한 뒤, 전체 16프레임에 한 번 계산한 동일한 isotropic scale을 적용한다.
- 기존 bottom-center 캔버스, `slice_grid()` 반환 계약, atlas pivot/renderer 계약은 바꾸지 않았다.
- 모호한 내부 가터와 바깥 경계 접촉을 명시적으로 고정하는 회귀 테스트를 추가했다.

## TDD 증거

### RED

```powershell
python -m pytest forge/test_forge.py -q -k "common_scale"
```

결과: `1 failed`. 동일한 원본 20×20 도형이 감지 셀 폭에 따라 각각 `73×64`, `46×64`로 출력되었다.

추가한 isotropic 회귀 테스트도 구현 전 `25×32` 출력으로 실패했다.

```powershell
python -m pytest forge/test_forge.py -q -k "common_scale or ambiguous_gutters or outer_boundary"
```

결과: `2 failed, 2 passed`. 공통 배율 두 테스트는 RED였고, Task 13의 가터 안전 동작을 명시하는 두 테스트는 즉시 GREEN이었다.

### GREEN

```powershell
python -m pytest forge/test_forge.py -q -k "common_scale or scale_preserved or normalize or adaptive"
```

결과: `11 passed, 103 deselected`.

```powershell
python -m pytest forge/test_forge.py -q
python -m py_compile forge/forge.py
```

결과: `114 passed`; `py_compile` 성공. Pillow의 기존 `getdata()` deprecation warning 28개 외 실패/오류 없음.

## 구현

- `_common_content_scale(contents, nominal_cell, target)`를 추가했다.
- `--size N`에서는 `min(N / (source_width / cols), N / (source_height / rows))`를 기본 배율로 사용한다.
- 어느 content라도 target을 넘을 경우 전체 공통 배율만 추가로 줄인다.
- 각 content는 동일 배율로 가로·세로를 함께 계산하고 `Image.Resampling.NEAREST`로 한 번만 resize한다.
- 각 축은 반올림 후 최소 1px이며, 프레임별 독립 축소는 없다.
- `--size`가 없으면 기존 정수 명목 셀 캔버스와 scale 1.0을 기본으로 유지한다.

## 실제 Chrome 원본 검증

입력:

- `forge/work/incoming/sprite_chrome_20260715_073156.png`
- 1254×1254 RGB
- SHA-256 `7C63EC839DC9B2A9E693135AD0B726FD408EE340824C0B5ECADBAF260C35B09D`

실행:

```powershell
python forge/forge.py all --input forge/work/incoming/sprite_chrome_20260715_073156.png --name hero --size 128
```

결과:

- 16프레임 생성 성공
- atlas/contact sheet `forge/work/atlas/hero/hero.png` 생성 성공 (1024×384, SHA-256 `76185E8C94F561810038DBFA7DB23890233DBEBD519FF73485650D8160664D50`)
- `preview_idle.gif` 4프레임, `preview_run.gif` 8프레임, `preview_jump.gif` 4프레임 생성 성공
- `promote`는 실행하지 않았다.

감지 경계:

- X: `[0, 315, 624, 926, 1254]` — 셀 폭 `[315, 309, 302, 328]`
- Y: `[0, 323, 621, 906, 1254]` — 셀 높이 `[323, 298, 285, 348]`
- 공통 scale: `0.408293461` (`128 / (1254 / 4)`와 동일)

출력 alpha bbox 크기:

| animation | bbox 크기 |
|---|---|
| idle 0–3 | `50×79`, `49×79`, `49×79`, `49×79` |
| run 0–7 | `56×81`, `63×80`, `62×78`, `66×77`, `60×80`, `55×82`, `64×74`, `62×78` |
| jump 0–3 | `56×66`, `63×76`, `63×71`, `56×69` |

원본 trimmed bbox 대비 출력 배율은 반올림 오차 범위인 약 `0.405–0.412`에 모두 들어왔다. idle 4장은 원본 포즈가 거의 같아 출력도 `49–50×79`로 일치한다. run/jump의 차이는 원본 포즈 실루엣 변화에서 기인한다.

시각 검사:

- contact sheet에서 프레임 간 오염이나 이웃 셀 조각이 보이지 않는다.
- 16프레임 모두 좌/상/우 캔버스 경계와 떨어져 있다.
- 모든 bbox의 bottom은 128로 같아 기존 bottom-center 렌더 기준을 유지한다.
- run/jump GIF에서 캐릭터 크기가 셀 폭에 따라 튀는 현상 없이 포즈 변화만 보인다.

## 변경 파일

- `forge/forge.py`
- `forge/test_forge.py`
- `.superpowers/sdd/task-14-report.md`
