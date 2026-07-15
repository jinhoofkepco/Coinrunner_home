# Task 5 구현 보고서 — `pack` / `promote` / `pull` / `all`

## 상태

- 완료: Task 5의 12개 TDD 그룹을 모두 RED → GREEN으로 구현했다.
- 편집 파일: `forge/forge.py`, `forge/test_forge.py`, 이 보고서.
- 커밋/Git 명령: 사용하지 않았다.
- 외부 런타임 의존성: 추가하지 않았다(Pillow만 사용).
- 기준선: 편집 전 `60 passed in 1.57s`, `python -m py_compile forge.py` exit 0.
- 구현 후 전체: `103 passed in 2.43s`, `python -m py_compile forge.py` exit 0.

## TDD RED / GREEN 증거

| 그룹 | RED에서 확인한 원인 | GREEN 선택 실행 |
|---|---|---|
| 1. `build_atlas` | `ImportError: cannot import name 'build_atlas'` | 4 passed |
| 2. pull devices | 6건 모두 `_pull_new_sprites` 부재 `AttributeError` | 6 passed |
| 3. pull list/transfer | 3건 모두 임시 `NO_NEW_FILES`가 기대 status와 불일치 | 3 passed |
| 4. pull 신규 결과/CLI | `cmd_pull` 부재 2건 실패; 코어 성공 효과 1건은 통과 | 3 passed |
| 5. all explicit | `cmd_all` 부재 2건 실패 | 2 passed |
| 6. all non-OK | 7 status 모두 pull을 호출하지 않는 임시 경로로 실패 | 7 passed |
| 7. all OK/cut 실패 | OK 후 cut/pack 미호출 2건 실패 | 2 passed |
| 8. pack 성공 | `cmd_pack` 부재 1건 실패 | 1 passed |
| 9. pack 실패/rollback | 입력 오류와 replace 오류가 예외로 누출된 4건 실패 | 4 passed |
| 10. promote | `cmd_promote` 부재 4건 실패 | 4 passed |
| 11. name 경로 이탈 | 일반 argparse 오류여서 요구한 `--name 값 오류` 4건 실패 | 4 passed |
| 12. parser/handler | pull 미연결, all 옵션/handler 미연결 3건 실패 | 3 passed |

각 RED는 해당 그룹 production 구현 전에 실행했다. 테스트 자체의 괄호 오타로 난 최초 SyntaxError는 유효 RED로 세지 않고 고친 뒤 Group 1의 실제 ImportError를 다시 확인했다.

## 구현 계약

### atlas / pack

- `build_atlas`는 PIPELINE §3의 `meta`, `frames`, `animations`만 생성한다.
- frame rect는 행/열 좌표, pivot은 `(0.5, 1.0)`, jump만 `loop=false`, fps는 양의 정수로 검증한다.
- manifest 구조, animation 이름/중복/count, frame 존재/디코드/RGBA 변환/동일 크기를 staging 생성 전에 검증한다.
- PNG, `atlas.json`, 현재 animation별 GIF, `preview.html`을 staging에 완성한 뒤 트리를 교체한다. 성공 시 stale preview/임의 파일이 남지 않는다.
- 입력/출력/replace 실패 시 code 1과 stderr를 사용하고 기존 atlas 트리를 보존한다. 열린 Pillow 파일과 생성 이미지는 교체 전에 닫는다.

### pull

- `PullStatus`와 immutable `PullResult`로 `ADB_UNAVAILABLE`, `DEVICES_FAILED`, `NO_READY_DEVICE`, `MULTIPLE_DEVICES`, `LIST_FAILED`, `NO_NEW_FILES`, `TRANSFER_FAILED`, `OK`를 구분한다.
- ready device가 정확히 하나일 때 이후 모든 명령을 `adb -s SERIAL`로 고정한다.
- `shell ls -1` 결과의 신규 `sprite_*.png`만 정렬해 처리한다.
- 각 파일을 `<name>.png.part`로 받은 뒤 returncode와 파일 존재를 확인하고 최종 이름으로 교체한다. 실패한 `.part`는 정리하고 `OK`는 이번 호출의 완전한 최종 경로만 담는다.
- `cmd_pull`의 0은 새 경로가 하나 이상 있을 때뿐이다. 예상 실패는 status 이름과 detail을 stderr에 쓴다.

### promote / all / CLI

- `promote`는 `<name>.png`와 `atlas.json`이 모두 있을 때 정확히 두 파일로 destination을 staging 교체한다. 누락/복사/replace 실패는 기존 approved 트리를 보존한다.
- asset name은 `[A-Za-z][A-Za-z0-9_-]*`만 허용한다. pack/promote/all에서 경로 계산·cut·pull보다 먼저 검증한다.
- `all --input PATH`는 adb를 호출하지 않고 복제한 args의 동일 경로로 `cut → pack`만 실행한다.
- 기본 all은 이번 `_pull_new_sprites()`가 `OK`이고 `paths`가 비어 있지 않을 때만 마지막 신규 경로로 `cut → pack`을 실행한다. stale incoming fallback은 없다.
- cut nonzero이면 pack을 호출하지 않으며, all은 어느 경로에서도 promote를 호출하지 않는다.
- handler 내부에는 `sys.exit`가 없고 0/1을 반환한다. 사용자 값 `ValueError`와 argparse 오류는 `main`에서 간결한 stderr + exit 2가 된다. 파일 실행부의 `sys.exit(main())`만 남아 있다.

## 합성 smoke

adb 호출 여부를 강하게 검증하려고 PATH에서 adb를 제거하고 Python 실행 파일만 남긴 상태에서 실행했다.

```powershell
python forge/forge.py demo
python forge/forge.py all --input forge/work/incoming/sprite_demo.png --name hero --size 128
```

출력 요약:

```text
[demo] 생성: ...\forge\work\incoming\sprite_demo.png
[cut] 입력: sprite_demo.png (4x4, idle:4,run:8,jump:4)
[cut] 완료: 16프레임 → ...\forge\work\frames
[pack] 완료 → ...\forge\work\atlas\hero
[pack] 검수: ...\forge\work\atlas\hero\preview.html 를 브라우저로 여세요.
exit 0
```

산출물 검증:

```text
atlas.json, hero.png, preview.html,
preview_idle.gif, preview_run.gif, preview_jump.gif
sheet=1024x384; frameSize=128x128; frames=16
fps=6/10/8; loop=True/True/False
assets/approved/hero 존재=False
```

모든 산출물은 nonempty였고 HTML은 세 GIF를 모두 참조했다. smoke에서는 `promote`를 호출하지 않았다.

## 셀프리뷰

- [x] 기존 60개 회귀를 포함한 전체 pytest 통과.
- [x] `py_compile` 통과.
- [x] PIPELINE §3 exact key/rect/pivot/fps/loop 검증.
- [x] adb OSError/returncode/device state/multiple/list/pull 실패 분리.
- [x] 선택 serial 고정, `.part` 정리, 이번 호출 경로만 전달.
- [x] explicit all adb 0회; default all stale fallback 없음.
- [x] pack/promote staging 교체와 replace 실패 rollback 테스트.
- [x] pack 성공 후 stale preview 제거.
- [x] name 경로 이탈 차단 및 all의 promote 미호출.
- [x] 성공 stdout / 예상 실패 stderr / 사용자 값 exit 2.
- [x] 실제 작은 Pillow 파일과 CLI 합성 smoke 사용.

## 남은 우려 / 사람 인계

- 실제 adb 기기 연결·전송은 단위테스트 fake runner로만 검증했다. live device 상태는 이번 합성 smoke 성공과 별개다.
- `preview.html`과 GIF는 생성·구조 검증까지 완료했지만 30초 육안 품질 승인은 사람이 해야 한다.
- 실제 AI 생성 자산은 검수 전이므로 promote하지 않았다. 합성 smoke 자산도 실제 `assets/approved`에는 올리지 않았다.
