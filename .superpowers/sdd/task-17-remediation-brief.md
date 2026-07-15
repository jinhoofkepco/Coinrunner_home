# Task 17 Remediation Brief — 최종 리뷰 Important 수정

## Objective

최종 독립 리뷰에서 재현된 세 가지 fail-open/배경 의미 변경 문제와 사양 리뷰의 진단·수동 fallback 불일치를 TDD로 해결한다. 수정 후에만 실제 AI 자산을 promote한다.

## Files

- Modify: `forge/forge.py`
- Modify: `forge/test_forge.py`
- Modify: `docs/PIPELINE.md`
- Do not modify: `game/*`, Android WebView 로직, approved assets
- Create/Update: `.superpowers/sdd/task-17-remediation-report.md`

## RED 1 — intra-frame blank를 gutter로 오인

100×40 transparent RGBA에 y=8..31 범위로 다음 전경을 둔다.

- x=5..29 red: 첫 프레임 main body
- x=46..53 red: 첫 프레임 detached accessory
- x=63..94 blue: 둘째 프레임 body

실제 셀 사이 가터는 x=54..62이고, x=30..45는 같은 첫 프레임 내부 공백이다. 현재는 넓이 점수로 seam=38을 골라 두 번째 셀에 red+blue를 조용히 섞는다.

공개 `slice_grid(sheet, 2, 1)` 테스트는 다음 중 하나만 허용한다.

- 의미상 실제 가터를 선택해 첫 cell RGB={red}, 둘째={blue}; 또는
- 후보가 둘이라 `ValueError`(메시지에 `모호`)로 fail-closed.

v0.1 수정은 안전성을 위해 명목 경계 탐색창에 둘 이상의 내부 가터 후보가 있으면 자동 점수 선택을 하지 않고 `모호` 오류로 중단한다. exact divisible seam이 이미 완전히 비어 `_clear_exact_boundaries`가 확정하는 기존 경로는 유지한다.

## RED 2 — dominant component가 아닌 equal blobs

100×100 transparent RGBA 셀에 서로 떨어진 5×5 blob 10개를 만든다. 현재 각 25px component가 occupied/10 threshold를 만족해 승인된다. 공개 `slice_grid(..., 1, 1)`은 1×1 픽셀 보존 계약 때문에 검증을 건너뛰므로, 2×1 시트의 한 셀을 정상 body, 다른 셀을 10 equal blobs로 구성해 `ValueError`를 기대한다.

검증 기준:

- 전체 component size를 계산한다.
- largest는 절대 최소(기존 area noise floor) 이상이면서 occupied의 엄격한 과반이어야 한다.
- second-largest가 largest의 절반보다 크면 dominant가 모호하므로 실패한다.
- 작은 detached accessory는 삭제하지 않고 검증에서만 허용한다.

## RED 3 — corner color grouping이 foreground를 지움

12×10 RGB:

- 기본 A=(100,100,100)
- x=10 black barrier
- x=11 B=(110,100,100)
- 중앙 x=3..6/y=3..6 C=(120,100,100)
- tolerance=10

C는 A seed 허용오차 밖이고 B seed와 barrier로 연결되지 않으므로 alpha=255로 보존되어야 한다. 현재 A/B를 한 그룹으로 묶은 palette union이 C를 제거한다.

구현은 corner color palette를 합쳐 tolerance 의미를 넓히지 않는다. 대신 각 corner seed를 순서대로 처리하되, 앞선 flood-fill로 이미 alpha=0이 된 corner는 건너뛰어 실제 1254의 연결된 유사 흰 배경은 한 번만 순회한다. 아직 불투명한 corner는 그 seed 고유 RGB로 독립 flood-fill한다.

## Diagnostics contract

기존 반환값을 깨지 않도록 optional diagnostics dict를 추가한다.

- `slice_grid(..., diagnostics=None)`
- `cut_sheet(..., diagnostics=None)`

`cut_sheet` diagnostics는 최소 다음 JSON-serializable 값을 가진다.

- `mode`: `single|exact|adaptive|legacy-exact`
- `sourceSize`: `{w,h}`
- `grid`: `{cols,rows}`
- `xBounds`, `yBounds`
- `cellWidths`, `cellHeights`
- `frameSize`: `{w,h}`
- `commonScale`: number

`cmd_cut()`은 diagnostics를 `frames/manifest.json`의 `cut` 필드에 저장하고 다음 형태로 출력한다.

```text
[cut] 분할: adaptive x=[...] y=[...] scale=0.408293
```

기존 `slice_grid`/`cut_sheet` 호출과 manifest 소비는 호환되어야 한다. 테스트는 실제 fixture 없이 작은 합성 시트로 dict/manifest/stdout을 검증한다.

## Manual fallback docs

`docs/PIPELINE.md`의 현재 실행 불가능한 “보정값 기록 후 cut 재실행” 표현을 고친다.

- v0.1 자동 경로가 실패하면 첫 선택은 개선 프롬프트로 재생성.
- 수동 fallback은 Aseprite/GIMP 등 외부 편집기에서 원본 복제본을 열고, 투명 동일 크기 4×4 canvas에 각 frame을 재배치해 모든 root를 같은 셀 좌표에 맞춘다. 편집기의 guide는 저장 이미지에 렌더하지 않는다.
- 보정 PNG를 `forge/work/incoming/sprite_manual_<timestamp>.png`로 저장하고 `all --input ...`을 다시 실행한다.
- v0.1 CLI에는 bounds/root override가 없음을 명시하고 optional marker/manual editor는 v0.2로 남긴다.

## Verification

RED를 각각 관찰한 뒤 구현한다.

```powershell
python -m pytest forge/test_forge.py -q -k "intra_frame or equal_blobs or corner_palette or diagnostics"
python -m pytest forge/test_forge.py -q
python -m py_compile forge/forge.py
python app\scaffold_contract_test.py
app\gradlew.bat -p app :app:assembleDebug --offline
```

실제 두 원본을 모두 쓰기 없는 helper 또는 `cut`으로 확인한다.

- `forge/work/incoming/sprite_20260715_063838.png`
- `forge/work/incoming/sprite_chrome_20260715_073156.png`

둘 다 16 cell이어야 하고 Chrome 원본은 예상 X `[0,315,624,926,1254]`, Y `[0,323,621,906,1254]`, scale 약 `0.408293`을 진단에 남겨야 한다.

## Constraints

- 파일 수정은 `apply_patch`만 사용한다.
- 외부 런타임 의존성을 추가하지 않는다.
- ambiguous input을 점수로 억지 승인하지 않는다.
- `promote`는 root의 시각/브라우저 재검증 뒤 별도 수행한다.
