# Task 11 보고서 — synthetic E2E, 회고, 실물 인계

## 결과 경계

- 자동 가능한 통합 경로는 deterministic synthetic fixture로 검증했다.
- `assets/approved/hero`는 현재 `forge demo`가 만든 **합성 placeholder**다. 실제 폰/ChatGPT 생성물이 아니고, 사람의 30초 미적 검수를 통과했다는 뜻도 아니다.
- 실제 Android 기기 연결·ChatGPT 로그인·AI 생성·live ADB pull·육안 검수는 자동 성공과 분리한 최종 사람 gate로 `docs/NOTES-v0.1.md`에 기록했다.

## Fresh synthetic 파이프라인

저장소 루트에서 다음을 새로 실행했다.

```powershell
python forge/forge.py demo
python forge/forge.py all --input "C:\Users\SAMSUNG\Documents\Codex\GameForge\forge\work\incoming\sprite_demo.png" --name hero --size 128
```

결과:

- `demo`: exit 0, 입력 `1024x1024` RGB, 15,941 bytes, SHA-256 `6BDCE0745185C2053D08E1B61C31300F3AEED468BB8A8956522C785DB21CC783`.
- explicit `all`: exit 0, 이번 `demo`가 만든 절대 경로를 그대로 `--input`에 넘겼다. 로그는 4x4/4-8-4 입력, 16프레임 cut, pack 완료를 보였다.
- strictness: explicit input 계약에 따라 ADB pull을 우회했으며, stale incoming을 사용하지 않았다.

산출물 검증 Python probe는 exit 0이었다.

- 디렉터리 exact files: `atlas.json`, `hero.png`, `preview.html`, `preview_idle.gif`, `preview_run.gif`, `preview_jump.gif`.
- `atlas.json`: exact top-level `meta/frames/animations`, 고유 프레임 16개, 모든 rect/pivot key·범위, 4/8/4 연속 ID, fps 6/10/8, loop true/true/false.
- `hero.png`: `1024x384` RGBA, SHA-256 `D42FE7A0E78605A6DD547198C9EA2026ED39D87AC24DFAF03A930FF5E72063C6`.
- GIF: 모두 `128x128`, idle/run/jump가 각각 4/8/4 frames.
- `preview.html`: sprite sheet와 GIF 3개를 모두 참조.

## Synthetic 승격 계약

fresh work 산출물과 기존 approved synthetic 산출물의 SHA-256이 이미 같음을 먼저 확인한 뒤 다음을 실행했다.

```powershell
python forge/forge.py promote hero
```

결과는 exit 0이었다. `assets/approved/hero`는 `atlas.json` 4,044 bytes와 `hero.png` 7,278 bytes 두 파일만 가졌고, 두 파일 모두 work 산출물과 byte-for-byte 일치했다. 이 작업은 러너 자동 소비를 위한 fixture 배치이며 실물 품질 승인으로 표현하지 않았다.

## 로컬 서버·Browser 소비 증거

이미 controller가 저장소 루트를 로컬 HTTP 서버로 열고 동일한 deterministic approved synthetic hero를 실제 Browser에서 검증했다. 근거는 Task 6·7·8 보고서의 controller acceptance다.

- Task 6: 정상 `/game/` canvas 렌더 + hidden overlay, 누락 atlas `HTTP 404` overlay, unsafe/cross-origin URL의 fetch 전 거부, 정상 경로 복귀.
- Task 7: canvas pointer 시작·점프, Space 시작, Tab 점프, Tab 포커스 방지, 추락 후 score 0/best 72/idle reset, overlay hidden.
- Task 8: feel 토글 5개, parallax off의 단색 하늘, on의 3-layer 복귀, Space/Tab을 반복한 60초 soak 동안 overlay hidden·toggle true·3-layer 유지.

따라서 synthetic 생산물이 `forge` 생산 계약에서 approved atlas 소비 계약까지 자동으로 연결되는 부분은 검증됐다. 실제 AI 캐릭터의 시각 품질은 이 증거의 범위가 아니다.

## 완료 코드 placeholder 제거

소스 검색에서 `forge.py` main의 모든 실제 subcommand가 구현·연결됐음에도 초기 스캐폴드의 `아직 구현되지 않음` fallback이 소스에 남아 있었다. `required=True` subparser와 완전한 handler map 때문에 실행으로는 도달할 수 없는 죽은 코드였다.

- RED: `test_main_has_no_unimplemented_scaffold_fallback` 추가 후 대상 실행이 예상대로 `1 failed`.
- GREEN: dead fallback을 제거하고 parser가 보장하는 key로 handler를 직접 선택한 후 대상 실행이 `1 passed`.
- `app/`과 `game/`은 Task 11에서 수정하지 않았다.

## 생성·수정 파일

- `docs/NOTES-v0.1.md` 생성
- `.superpowers/sdd/task-11-report.md` 생성
- `forge/forge.py` dead scaffold fallback 제거
- `forge/test_forge.py` 회귀 테스트 1개 추가
- synthetic 산출물 갱신: `forge/work/**`, `assets/approved/hero/{atlas.json,hero.png}`

## 남은 실물 gate

`docs/NOTES-v0.1.md`에 v0.2 백로그와 사람 인계 체크리스트를 분리했다. 남은 승인은 Android 실기기/ChatGPT 생성물을 사람이 확인하는 것뿐이며, synthetic 검증 결과로 대체하지 않았다.

## 최종 fresh 검증

- 최종 controller `python -m pytest -q`: `122 passed, 15 subtests passed in 5.67s`, exit 0.
- `python -m py_compile forge/forge.py forge/test_forge.py app/scaffold_contract_test.py`: exit 0.
- documentation contract probe: NOTES의 synthetic 경계·v0.2·ChatGPT 인계 섹션, 실물 체크리스트 8개, Task 11 보고서 필수 경계 문구를 확인하고 exit 0.
- production marker 검색: `app/app/src`, `game`, `forge/forge.py`에 `TODO`, `TBD`, `FIXME`, `아직 구현`, `미구현` 남은 항목 0개.
