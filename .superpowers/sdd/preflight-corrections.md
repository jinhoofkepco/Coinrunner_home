# GameForge v0.1 사전 감사 교정사항

`docs/PIPELINE.md`를 최상위 규격으로 대조해 확정한 교정사항이다. 관련 Task 브리프와 충돌하면 이 문서가 우선한다. 사용자 중간 승인은 생략하되, 실제 ChatGPT 로그인·AI 생성물 품질 승인처럼 사람이 아니면 수행할 수 없는 단계만 최종 인계한다.

## Task 3

- `slice_grid`는 열/행이 양수인지 확인하고, 이미지 폭·높이가 그리드로 정확히 나누어지지 않으면 픽셀을 조용히 버리지 말고 `ValueError`를 낸다.
- 위 동작을 RED-GREEN 회귀 테스트로 추가한다.

## Task 4

- `--size`는 1 이상, `--tolerance`는 0..255만 허용한다.
- 잘못된 사용자 입력은 traceback 대신 간결한 CLI 오류와 비정상 종료코드로 끝낸다.
- `parse_fps`의 잘못된 입력 메시지는 `--anims`가 아니라 실제 옵션 `--fps`를 지목한다.
- 입력을 완전히 처리한 뒤에만 기존 `FRAMES`를 교체한다.

## Task 5

- `forge all --input <png>`는 pull을 건너뛰고 명시한 파일만 처리한다. `--input`이 없으면 새 pull이 실제로 성공해야 하며 기기 미연결/새 파일 없음에서 오래된 incoming을 자동 재사용하지 않는다.
- `cmd_pull`은 adb 실행 실패, shell ls 실패, pull 실패를 명확히 처리하고 새 파일이 없으면 성공으로 가장하지 않는다.
- `cmd_pack`은 출력 디렉터리를 새로 만들어 이전 애니메이션의 stale preview를 남기지 않는다.
- 검수 전에 실물 에셋을 `promote`하지 않는다. 합성 데모 에셋은 자동 검증용 placeholder로 승격할 수 있으나 `docs/NOTES-v0.1.md`에 합성임을 명시한다.
- build_atlas 외에도 pull/all/pack/promote의 핵심 성공·실패 경로를 테스트한다.

## Task 6

- `loadAtlas`는 PIPELINE §3 전체를 검증한다: `meta.image/size/frameSize/generator`, 모든 frame의 `id/rect/pivot`, 모든 animation의 `frames/fps/loop`, 값 타입·양수 범위·중복 ID·rect 시트 범위·필수 `idle/run/jump`와 참조 무결성.
- malformed atlas는 렌더 루프 예외가 아니라 `showError` 오버레이로 끝나야 한다.
- 정상/오류 경로 모두 로컬 서버의 실제 브라우저에서 검증한다.

## Task 7

- 입력은 PIPELINE §6.4대로 Space와 Tab 및 포인터다. 화면 문구와 실제 키 계약을 일치시킨다.

## Task 8

- parallax는 PIPELINE §4의 3레이어 속도 `0.2 / 0.5 / 1.0`을 실제로 구현한다.
- `window.feelToggles`를 코드에서 바꿔도 체크박스가 갱신되고, 체크박스를 바꿔도 객체가 갱신되는 양방향 계약을 구현한다.
- 다섯 블럭의 on/off 차이를 실제 브라우저에서 확인한다.

## Task 9

- 현재 환경에는 원본 `local.properties`가 없으므로 `C:\Users\SAMSUNG\AppData\Local\Android\Sdk`를 가리키는 새 파일을 만든다. PowerShell에서는 `gradlew.bat`를 사용한다.
- targetSdk 35에서 시스템 바가 UI를 가리지 않도록 플랫폼 WindowInsets를 적용한다(외부 AndroidX 의존성 금지).
- WebView 인스턴스는 한 개만 만들고 미션 중 파괴·재생성·새 채팅을 하지 않는다.

## Task 10

- 원본의 검증된 `DownloadListener` 경로를 포함한다. ChatGPT/OpenAI 로그인에 필요한 신뢰 호스트만 WebView 내부에서 허용하고 그 밖의 navigation은 차단한다.
- send 결과가 성공인지 확인하고 실패하면 즉시 미션을 해제한다.
- 최신 assistant turn 역순 탐색을 유지한다. busy/stop 판정도 visible 요소와 최신 turn을 우선해 오래된 숨은 버튼 때문에 대기하지 않는다.
- 가능하면 원본 다운로드 링크/버튼을 우선하고, 가장 큰 preview 이미지는 fallback으로만 쓴다.
- blob/data/http 입력은 최종적으로 실제 PNG로 디코드·재인코딩해 정확히 `Download/sprite_YYYYMMDD_HHmmss.png`로 저장한다. `.png.webp` 같은 이중 확장자를 만들지 않는다.
- HTTP 경로는 큐 등록이 아니라 실제 다운로드·PNG 저장 성공 후에만 `succeed()`한다.
- `no-src`, unsupported scheme, JS fetch 오류, HTTP/디코드/저장 오류, send 실패 등 모든 종단 오류가 `missionRunning=false`와 명확한 상태 메시지로 끝나 재시도 가능해야 한다.
- 빌드와 APK 설치는 자동화한다. 실제 ChatGPT 로그인·생성 검증만 최종 사람 확인 항목으로 남긴다.

## Task 11

- 합성 데모로 `demo -> all --input -> preview 검증 -> promote -> 로컬 서버 -> 브라우저 플레이`를 독립 실행하고, 서버 기동 명령도 이 Task에서 명시한다.
- `docs/NOTES-v0.1.md`에는 빈 예시/TODO를 남기지 않는다. 자동 검증 결과, 발견·수정한 불편, 실제 폰/AI 생성물 검수 대기 항목을 사실대로 기록한다.
- 실제 폰이 연결되지 않은 상태를 합성 시연 성공과 혼동하지 않는다. 최종 인계에서 사람에게 필요한 로그인·생성·30초 품질 승인·실물 E2E만 구분해 요청한다.

## 공통

- 이 작업 폴더는 Git 저장소가 아니며 사용자 정책상 커밋 금지다.
- 자동화 가능한 검증은 모두 수행하고, 성공 주장은 실행 출력으로 증명한다.
