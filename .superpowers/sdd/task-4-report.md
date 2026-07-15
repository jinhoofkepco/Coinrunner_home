# Task 4 보고서 — `forge cut` CLI 통합

## 상태

- 완료: `cut_sheet` 코어를 `forge cut` CLI, 프레임 파일, Task 5용 manifest 계약에 연결했다.
- 수정 범위: `forge/forge.py`, `forge/test_forge.py`, 이 보고서뿐이다.
- Git 커밋은 만들지 않았다. 작업 디렉터리는 Git 저장소가 아니다.

## 구현 내용

### CLI와 입력 선택

- `cut` 서브커맨드에 `--input`, `--grid`, `--anims`, `--size`, `--tolerance`를 추가하고 `cmd_cut`에 연결했다.
- `--input`이 있으면 해당 경로를 우선 사용한다.
- `--input`이 없으면 `INCOMING/*.png` 중 수정 시간이 가장 최신인 파일을 사용한다.
- 입력 파일 없음, 잘못된 grid/anims 등 `ValueError`는 `main()`이 `parser.error()`로 변환한다.

### 사용자 입력 오류와 종료 의미

- `--size`는 1 이상의 정수만, `--tolerance`는 0..255 정수만 허용한다.
- 타입 오류와 범위 오류 모두 traceback 없이 argparse 오류 메시지와 exit 2로 끝난다.
- `parse_fps`는 공유 파서를 재사용하되 오류 문구의 옵션명을 `--fps`로 바꾼다.
- 결정: `main()`은 정상/미구현 명령에 각각 정수 0/1을 반환한다. argparse 구문 오류와 handler의 사용자 값 `ValueError`는 표준 argparse 의미인 `SystemExit(2)`가 된다. 파일로 직접 실행할 때만 `sys.exit(main())`가 최종 프로세스 코드를 만든다.
- Task 5 호환성: `cmd_cut(args)` 자체는 `sys.exit`를 호출하지 않고 성공 시 0을 반환하며 실패 예외를 호출자에게 전달하므로 `cmd_all`이 직접 조합할 수 있다.

### frames와 manifest 교체

- 모든 PNG와 `manifest.json`을 `FRAMES`와 같은 부모의 임시 staging 디렉터리에 먼저 완성한다.
- staging 기록이 모두 성공한 뒤 기존 `FRAMES`를 임시 backup 이름으로 옮기고 staging을 `FRAMES`로 승격한다.
- 승격 실패 시 backup을 원래 `FRAMES`로 되돌린다.
- 따라서 cut 또는 출력 기록 실패 전에는 기존 프레임/manifest를 건드리지 않으며, 성공 시 디렉터리 전체가 교체되어 stale PNG가 남지 않는다.
- manifest는 `anims`, `frameSize`, `source`를 정확히 기록한다.

## TDD 증거

### 첫 RED/GREEN — 브리프 계약

1. 브리프의 `test_cmd_cut_writes_frames_and_manifest`를 먼저 추가했다.
2. RED 명령: `python -m pytest test_forge.py -k cmd_cut -v`
   - 결과: collection error 1건, `ImportError: cannot import name 'cmd_cut' from 'forge'`.
3. 최소 입력 선택/기록 구현 후 같은 명령을 재실행했다.
   - 결과: `1 passed, 35 deselected`.

### 보정 요구 RED/GREEN

1. 옵션 검증, `parse_fps` 문구, 입력 경로, 기존 출력 보존, stale 제거 테스트를 추가했다.
2. RED 명령: `python -m pytest test_forge.py -k "parse_fps_error or cut_cli or explicit_input or latest_incoming or processing_failure or output_failure or stale_png" -v`
   - 결과: 8 failed, 4 passed.
   - 예상 실패: `parse_fps`가 `--anims`를 표시한 1건, cut 옵션이 미등록이라 기대 메시지와 달랐던 6건, 출력 저장 실패 전에 기존 FRAMES를 삭제한 1건.
   - 기존 최소 구현으로 이미 통과한 4건: 명시 입력, latest incoming, 코어 처리 실패 보존, 성공 시 stale 제거.
3. argparse validator, `parse_fps` 문구 변환, staging 교체를 구현했다.
4. GREEN 명령: 관련 13개 테스트 선택 실행.
   - 결과: `13 passed, 35 deselected`.
5. 명시 입력/latest 테스트를 `main([...])` 경유로 강화했다.
   - 결과: `2 passed, 46 deselected`.

## 최종 검증

- `cd forge && python -m pytest test_forge.py -v`
  - 결과: `48 passed in 0.84s` (기존 35개 포함, 신규 parametrized case 13개).
- `python -m py_compile forge\forge.py forge\test_forge.py`
  - 결과: exit 0, 출력 없음.

## 셀프 리뷰

- 브리프 manifest 스키마 `anims/frameSize/source`와 파일 이름 `<fid>.png` 일치 확인.
- 명시 `--input`이 더 최신 incoming보다 우선하는 CLI 테스트 확인.
- 입력 생략 시 latest incoming을 고르는 CLI 테스트 확인.
- size/tolerance 범위와 타입별 exit 2, 옵션별 메시지, traceback 부재 확인.
- `parse_fps` 오류에 `--fps`가 있고 `--anims`가 없는 회귀 테스트 확인.
- cut 코어 실패와 staging 출력 실패 모두 기존 PNG/manifest byte 보존 확인.
- 성공 후 stale PNG가 사라지고 새 PNG/manifest만 남는지 확인.
- 기존 35개 회귀 테스트와 Python 컴파일 확인.

## 우려 및 후속 고려

- Windows에서는 비어 있지 않은 디렉터리를 한 번의 rename으로 덮어쓸 수 없어 기존→backup, staging→FRAMES 두 번의 같은 볼륨 rename을 사용한다. 실패 시 rollback은 되지만 동시 독자는 두 rename 사이의 매우 짧은 순간에 `FRAMES`가 없는 상태를 볼 수 있다. v0.1 CLI는 단일 writer/reader 흐름을 전제로 하며 파일 잠금은 범위 밖이다.
- 성공 후 이전 backup 삭제가 실패하면 새 FRAMES는 유지하고 경고를 출력한다. 이 경우 숨은 backup 디렉터리를 수동 정리해야 할 수 있지만 Task 5가 소비하는 `FRAMES` 계약에는 영향을 주지 않는다.

## Fix Review

### 입력 파일/PNG decode 오류

- 명시 입력은 존재 여부뿐 아니라 일반 파일인지 확인한다. `.png` 이름의 디렉터리는 `[cut] 입력 파일이 아님` 사용자 오류가 된다.
- latest incoming 후보도 일반 파일만 선택한다.
- `Image.open()` 후 즉시 `load()`하고 `copy()`해 lazy decode까지 입력 단계에서 완료한다.
- 이 입력 단계에서 발생한 Pillow `UnidentifiedImageError`와 `OSError`만 `[cut] 입력 PNG를 읽을 수 없음` `ValueError`로 변환한다. `cut_sheet`와 staging 처리 예외는 이 catch 밖에 두어 프로그래밍 오류를 광범위하게 삼키지 않는다.
- `main()`은 기존 계약대로 위 `ValueError`를 argparse `SystemExit(2)`로 바꾸며 traceback을 출력하지 않는다.

### parser 우회 시 코어 불변식

- `cmd_cut()` 진입 시 `size`가 `None` 또는 bool이 아닌 1 이상 정수인지 검증한다.
- `tolerance`가 bool이 아닌 0..255 정수인지 검증한다.
- 따라서 Task 5가 argparse를 거치지 않고 `cmd_cut(args)`를 직접 조합해도 같은 값 계약이 유지된다.

### Fix Review TDD 증거

1. 디렉터리 명시 입력, 손상된 명시 PNG, 손상된 latest incoming, direct size/tolerance, promotion rollback 테스트를 먼저 추가했다.
2. RED 명령:
   - `python -m pytest test_forge.py -k "directory_input or corrupt_explicit or corrupt_latest or direct_rejects or promotion_failure" -v`
   - 결과: `11 failed, 1 passed, 48 deselected`.
   - 실패 11건은 입력 예외 3건, direct size 4건, direct tolerance 4건이었다.
   - promotion rollback 테스트 1건은 기존 복구 코드 때문에 최초부터 통과했다.
3. 일반 파일 확인, Pillow open/load/copy 오류 변환, direct-call validator를 구현했다.
4. GREEN 명령은 위와 동일하며 결과는 `12 passed, 48 deselected`였다.

### rollback 변이 테스트 증거

1. `staging.replace(FRAMES)` 실패 handler의 `backup.replace(FRAMES)` 한 줄만 임시 제거했다.
2. `python -m pytest test_forge.py::test_cmd_cut_promotion_failure_restores_frames_and_cleans_staging -v`를 실행했다.
3. 예상대로 `assert frames.is_dir()`에서 실패했다. 즉, 테스트가 rollback 누락을 검출한다.
4. 다른 변경 없이 복구 줄을 즉시 원복했다.
5. 같은 단일 테스트를 다시 실행해 `1 passed`를 확인했다.
6. 테스트는 promotion rename만 1회 실패시키고, 기존 PNG/manifest byte 보존과 `.frames-staging-*` staging/backup 잔여물 0개를 검증한다.

### Fix Review 전체 검증

- `cd forge && python -m pytest test_forge.py -v`
  - 결과: `60 passed in 1.25s`.
- 이 60개에는 초기 기존 35개, Task 4 최초 보강 13개, Fix Review 신규 case 12개가 모두 포함된다.
- 최종 fresh 검증: `python -m pytest forge\test_forge.py -q`는 `60 passed in 1.06s`, 이어서 `python -m py_compile forge\forge.py forge\test_forge.py`는 exit 0이었다.
