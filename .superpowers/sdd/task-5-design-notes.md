# Task 5 구현 설계 노트

## 범위와 불변조건

- `docs/PIPELINE.md`와 `preflight-corrections.md`가 브리프의 오래된 fallback 예시보다 우선한다.
- `all --input PATH`는 adb를 전혀 호출하지 않고 그 경로만 `cut`에 넘긴다.
- 기본 `all`은 **이번 호출에서 성공적으로 pull한 파일**이 있어야 진행한다. 기존 `INCOMING` glob은 fallback으로 쓰지 않는다.
- `all`의 마지막 단계는 `pack`이다. 실제 프리뷰를 사람이 확인한 뒤 별도 `forge promote NAME` 호출만 승격 승인으로 간주한다.
- atlas는 PIPELINE §3의 필드만 만들고, 외부 런타임 의존성은 추가하지 않는다.

## 선택한 경계

정수만 반환하는 `cmd_pull`은 `all`에 신규 경로를 전달하지 못해 stale glob 재선택을 유도한다.
예외만 쓰는 방식도 `NO_NEW_FILES` 같은 예상 가능한 실패 분류와 메시지 검증이 불명확하다.
따라서 상태 객체를 반환하는 코어와 얇은 CLI 래퍼를 분리한다.

```python
class PullStatus(Enum):
    OK = auto()
    ADB_UNAVAILABLE = auto()       # 실행 파일 시작 자체 실패
    DEVICES_FAILED = auto()        # adb devices 비정상 종료
    NO_READY_DEVICE = auto()       # 없음/offline/unauthorized
    MULTIPLE_DEVICES = auto()      # 대상 모호성
    LIST_FAILED = auto()           # 기기 Download 조회 실패
    NO_NEW_FILES = auto()          # 원격 매치 없음 또는 모두 이미 수집됨
    TRANSFER_FAILED = auto()       # adb pull 비정상 종료

@dataclass(frozen=True)
class PullResult:
    status: PullStatus
    paths: tuple[Path, ...] = ()   # 오직 이번 호출에서 완전히 받은 파일
    detail: str = ""
```

- `_pull_new_sprites(run=None) -> PullResult`: `run`이 없을 때만 `subprocess.run`을 조회해 테스트 주입과 monkeypatch를 모두 허용한다.
- `cmd_pull(args) -> int`: 코어 결과를 한 번 출력하고 exit code로 변환한다. `all`은 이 래퍼가 아니라 코어를 호출한다.
- `_validated_asset_name(text) -> str`: `[A-Za-z][A-Za-z0-9_-]*`만 허용해 `pack/promote` 경로 이탈을 막는다.
- `_load_pack_inputs() -> (frames_by_anim, frame_size)`: manifest를 읽고 모든 프레임 존재·RGBA 변환·동일 크기를 확인한 뒤 반환한다.
- `build_atlas(frames_by_anim, frame_size, image_name, fps_map) -> (Image, dict)`: 순수 조립 함수로 유지한다.
- `_replace_tree(staging, destination) -> None`: 같은 parent에서 기존 대상을 backup으로 rename한 뒤 staging을 넣고, 실패 시 backup을 복구하며 성공 후 backup을 지운다.

## pull 데이터 흐름

1. `adb devices` 시작 `OSError`와 nonzero returncode를 각각 분류한다.
2. 출력의 `serial\tstate`를 파싱한다. ready 기기가 정확히 하나가 아니면 중단하고 상태 목록을 detail에 담는다.
3. 이후 명령은 모두 `adb -s SERIAL ...`로 고정해 다른 기기로 바뀌지 않게 한다.
4. `shell ls -1 /sdcard/Download`의 nonzero를 `LIST_FAILED`로 처리하고 stderr를 detail에 담는다.
5. `sprite_*.png`를 정렬하고 로컬에 없는 이름만 신규로 본다. 하나도 없으면 `NO_NEW_FILES`; 성공으로 가장하지 않는다.
6. 각 파일은 같은 디렉터리의 `.part`로 pull하고, returncode 0과 파일 존재를 확인한 뒤 최종 이름으로 replace한다.
7. 한 건이라도 실패하면 `.part`를 삭제하고 `TRANSFER_FAILED`를 반환한다. 부분 성공 파일이 있어도 이번 `all`은 진행하지 않는다.
8. 전부 성공한 경우에만 정렬된 최종 경로들을 `OK`에 담는다. 기본 `all`은 마지막 경로를 정확한 `cut --input`으로 사용한다.

## pack, promote, all

- `cmd_pack`은 manifest와 모든 이미지, fps, 이름을 먼저 검증한다. `ATLAS` 아래 새 staging에 PNG, `atlas.json`, 현재 animation별 GIF, HTML을 모두 쓴 뒤 `<name>` 트리를 교체한다. 따라서 성공 후 예전 animation GIF나 임의 파일이 남지 않는다.
- pack 작성 실패는 기존 완성본을 건드리지 않고 staging만 지운다. 열린 Pillow 파일은 교체 전에 모두 닫는다.
- `cmd_promote`는 `<name>.png`와 `atlas.json`이 모두 있을 때만 두 파일로 구성된 staging을 만들고 `APPROVED/<name>`을 교체한다. 한 파일이라도 없으면 기존 approved를 변경하지 않는다.
- 승격은 `all`이나 다른 자동 경로에서 호출하지 않는다. 합성 데모 승격 검증은 tmp 경로에서만 수행하며 실물 자산 승격 성공으로 보고하지 않는다.
- `cmd_all`: explicit input이면 pull 없이 복제한 args의 `input`을 그대로 `cmd_cut`에 전달한다. 기본이면 `PullResult.OK`와 비어 있지 않은 `paths`가 모두 충족될 때만 신규 경로를 넣는다.
- `cmd_all`은 `cut` nonzero면 pack을 호출하지 않고, 성공할 때만 pack 결과를 반환한다. args 원본은 변경하지 않는다.

## 종료 의미와 출력

- `0`: 요청 단계가 완전히 성공했다. pull의 0은 최소 한 파일이 이번 호출에서 새로 확정된 경우뿐이다.
- `1`: 예상 가능한 운영 실패다. adb 각 단계 실패, ready 기기 수 오류, 새 파일 없음, pack/promote 입력 누락·I/O 실패가 해당한다.
- `2`: argparse 오류 또는 잘못된 `--name/--fps` 등 사용자 값이다. handler의 `ValueError`는 `main`이 간결히 stderr에 쓰고 2로 바꾼다.
- handler 내부에서 `sys.exit`하지 않고 정수를 반환한다. 성공 정보는 stdout, 실패 원인과 status 이름은 stderr에 쓴다. 예상 밖 프로그래밍 오류는 삼키지 않는다.

## TDD 테스트 목록

1. `build_atlas`의 시트 크기, frame 좌표·pivot, animation fps/loop, meta가 정확히 일치한다.
2. pull: 실행 파일 없음, `devices` nonzero, 없음/offline/unauthorized, 복수 ready를 각각 올바른 status/message로 구분한다.
3. pull: `shell ls` nonzero와 `adb pull` nonzero를 구분하고, 실패 시 최종 파일 및 `.part`가 남지 않는다.
4. pull: 신규 없음은 nonzero이고, 성공 결과는 이번 호출 경로만 담으며 모든 기기 명령에 선택 serial이 들어간다.
5. all explicit: 존재/누락 `--input` 모두 pull mock 호출이 0회다. 존재 시 cut이 동일 경로를 받고 순서는 `cut, pack`; 누락 시 nonzero다.
6. all default: stale incoming이 있어도 모든 non-OK pull status에서 cut/pack 호출이 0회다.
7. all default: OK 결과의 최신 경로만 cut에 전달하고 순서가 `pull, cut, pack`; cut 실패 시 pack은 0회다.
8. pack 성공: 실제 작은 Pillow 프레임으로 정확한 산출물을 만들고 미리 둔 `preview_old.gif`가 사라진다.
9. pack 실패: manifest/프레임 누락·크기 불일치에서 1이며 기존 완성 출력은 보존된다.
10. promote: 둘 중 한 산출물 누락 시 destination 무변경, 성공 시 두 파일만 동일 바이트로 교체한다.
11. `pack/promote`의 경로 이탈 이름은 code 2이고 작업 루트 밖에 아무 파일도 만들지 않는다.
12. parser/handler 연결을 `main([...])`로 확인하고 `all` 성공 경로에서도 promote 호출이 없음을 검증한다.

## Mock 경계와 완료 증거

- pull 테스트만 주입한 fake `run`으로 `CompletedProcess`/`OSError`를 재현한다. 실제 adb는 단위테스트에서 호출하지 않는다.
- orchestration 테스트는 `_pull_new_sprites`, `cmd_cut`, `cmd_pack`만 monkeypatch하고 전달 args와 호출 순서를 기록한다.
- pack/promote는 `tmp_path`로 모듈 경로 상수를 바꾸되 JSON, Pillow, 파일 교체는 실제로 수행한다.
- 완료 조건은 전체 pytest 통과와 별도 CLI smoke `demo -> all --input <demo> -> preview`까지다. 실제 자산은 이 단계에서 promote하지 않고 30초 사람 검수 뒤 별도 실행한다.
