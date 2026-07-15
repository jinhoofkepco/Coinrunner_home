# Task 10 완료 보고서 — ChatGPT 이미지 생성·PNG 저장 파이프라인

## 구현 결과

Task 9의 단일 `WebView`와 기존 화면 구조를 유지하면서 `MainActivity.java`에 Task 10 미션 파이프라인을 구현했다.

- 미션별 `id`, 난수 `nonce`, 절대 5분 deadline, Java 생성 최종 파일명, phase, source claim, pending DownloadManager/MediaStore 상태를 한 객체에서 관리한다.
- 모든 Handler, JavaScript, bridge, DownloadManager, worker callback은 현재 미션을 확인하며, timeout/실패/성공은 공통 종단 경로에서 callback·staging·pending row를 정리하고 버튼을 다시 활성화한다.
- prompt 주입 결과와 send 결과를 엄격히 parse하고 정확한 `clicked-send-button`만 성공으로 인정한다.
- baseline 이후 최신 assistant turn 하나만 3초마다 확인하고, latest turn과 visible composer의 busy/stop만 판정한다.
- 소스 선택은 최신 turn의 원본 link/control을 우선하고, control 클릭 후 DownloadListener/re-probe를 기다린 뒤에만 preview fallback을 사용한다. 미션당 source claim은 한 번만 허용한다.
- `data:`/`blob:`은 nonce bridge, `http(s):`는 cookie와 User-Agent를 포함한 앱 전용 DownloadManager staging으로 수집한다. HTTP는 enqueue 직후 성공하지 않고 완료 broadcast와 query 성공 뒤에만 decode한다.
- 모든 경로는 32 MiB encoded, 8192 최대 edge, 16 MP 제한을 통과한 뒤, full decode 직전 현재 Java heap 여유가 예상 ARGB bitmap bytes와 decode headroom을 감당하는지 확인하고 실제 PNG로 재인코딩한다.
- 최종 파일은 Java가 만든 정확한 `sprite_YYYYMMDD_HHmmss.png` 이름으로 MediaStore pending row에 쓰고, PNG signature와 bounds를 공개 전후 모두 재검증한 뒤에만 성공한다.
- top-level navigation은 HTTPS의 `chatgpt.com` 하위, `auth.openai.com` 하위, 정확한 `auth0.openai.com`만 허용한다. subresource는 그대로 두고 redirect/page error/render-process 종료는 활성 미션 실패로 수렴한다.
- API 33 이상 DownloadManager receiver는 `RECEIVER_NOT_EXPORTED`로 등록하며 `onDestroy()`에서 receiver, Handler, executor, pending DownloadManager/MediaStore/temp 상태를 정리한다.

## TDD와 계약 검증

구현 전 Task 9 계약 테스트는 6/6 통과했다.

Task 10 계약을 먼저 추가한 RED 실행은 13개 테스트 중 23개 assertion이 예상대로 실패했다. 실패 내용은 아직 존재하지 않던 미션 상태, strict JS flow, bounded PNG gate, DownloadManager completion, navigation 및 terminal cleanup 계약이었다.

구현 후 실행:

```text
cd C:\Users\SAMSUNG\Documents\Codex\GameForge\app
python scaffold_contract_test.py -v

Ran 18 tests in 0.470s
OK
```

추가로 `python -m py_compile scaffold_contract_test.py`도 성공했다.

계약 테스트가 확인하는 핵심 항목은 다음과 같다.

- 단일 secure WebView와 Task 9 manifest/network/backup/toolchain 계약 보존
- 미션 deadline, stale callback guard, terminal button restoration
- strict prompt/send/poll JSON 계약과 latest-turn 범위
- 원본 source 우선순위와 한 번의 source claim
- 32 MiB/8192/16 MP 제한, 동적 heap budget, Bitmap PNG 재인코딩, MediaStore pending/이중 검증
- DownloadManager 완료 broadcast/query 이후에만 HTTP 성공 경로 진행
- exact host allowlist, main-frame navigation 차단, subresource 허용
- page/download/bridge/worker/publish 오류의 `finishFailure` 수렴
- receiver/worker/pending staging lifecycle cleanup

## 오프라인 clean build

실행 명령:

```text
.\gradlew.bat :app:clean :app:assembleDebug --offline --no-daemon --console=plain
```

결과:

```text
BUILD SUCCESSFUL in 1m 39s
33 actionable tasks: 33 executed
```

`compileDebugJavaWithJavac`, dex, package, signing validation과 `assembleDebug`까지 모두 성공했다. 외부 의존성 추가는 없다.

## APK 검증

산출물:

```text
C:\Users\SAMSUNG\Documents\Codex\GameForge\app\app\build\outputs\apk\debug\app-debug.apk
size: 83,983 bytes
SHA-256: CA5693424A0E5431A7B2A90E23C516A0433D6C9D9EDA890AFA1527CF90A9F30B
```

Android SDK build-tools 37.0.0으로 확인한 결과:

```text
apksigner: Verifies
APK Signature Scheme v2: true
Number of signers: 1
Signer: C=US, O=Android, CN=Android Debug
certificate SHA-256: 88ad2dd42ef38d9eea5b0ac6923287e97838e743b34b1cbc23bafdf2d8b5f13a

aapt package: com.gameforge.spriteapp
versionCode/versionName: 1 / 0.1.0
minSdk/targetSdk: 29 / 35
launchable activity: com.gameforge.spriteapp.MainActivity
permission: android.permission.INTERNET
```

## 변경 파일

- `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`
- `app/scaffold_contract_test.py`
- `.superpowers/sdd/task-10-report.md`

## 남은 실기기 확인

요청에 따라 이 작업에서는 `adb` 조회나 APK 설치를 수행하지 않았다. 다음 항목은 Android 실기기와 실제 ChatGPT WebView 세션이 있어야 확인할 수 있다.

- 설치 직전 `adb devices -l` 재확인 및 `adb install -r` 성공
- ChatGPT 최초 로그인/OAuth redirect, cookie 유지, 실제 composer prompt 주입과 send 동작
- 실제 생성 응답에서 최신 assistant turn만 선택하고 과거 image/숨은 stop을 무시하는지 확인
- 실제 원본 link, download control/DownloadListener, data, blob, HTTP/WebP/JPEG 경로가 모두 최종 PNG 하나로 저장되는지 확인
- timeout/실패 직후 같은 WebView에서 재시도되고 늦은 이전 callback이 새 미션을 건드리지 않는지 확인
- 폰 `Download/`에서 `sprite_*.png`를 열고 PC의 `forge pull`이 수집하는지 확인

자동 계약, Java 컴파일, clean APK build, APK signature/package metadata 검증은 완료됐다.

## 독립 리뷰 수정 addendum

독립 리뷰에서 발견된 3개 Important와 3개 Minor 항목을 각각 계약으로 고정한 뒤 수정했다.

- 화면 밖 최신 assistant image도 후보가 되도록 poll/preview image의 viewport `visible` 필터를 제거했다. busy/stop, 원본 download link/control, send control의 visibility 필터는 유지했다.
- hard pixel limit를 16 Mi pixel로 낮추고, full Bitmap decode 전에 `Runtime.maxMemory() - (totalMemory() - freeMemory())`와 예상 4 bytes/pixel + 최소 16 MiB headroom을 비교한다. 1024/1536/2048 일반 생성 크기는 hard cap 안에 있다.
- renderer process가 사라지면 활성 미션과 pending 자원을 정리하고 생성 버튼을 영구 비활성화하며 재실행 안내 status/Toast를 표시한다. callback으로 받은 정확한 dead WebView를 parent에서 제거·destroy·null 처리하고 Activity를 종료하므로 죽은 WebView에서 재시도하지 않는다.
- 공개 전후 PNG signature/bounds 검증에 더해 publish 후 MediaStore row의 실제 `DISPLAY_NAME == mission.finalName`과 `MIME_TYPE == image/png`을 query로 확인한다. provider rename이나 MIME 변경은 성공이 아니라 실패로 끝난다.
- send button은 visible/enabled이면서 `data-testid=send-button` 또는 label/title/text에 명확한 send 의미가 있는 control만 클릭한다. 단순 우하단 enabled button fallback은 제거했다.
- `onDestroy()`는 `isFinishing()` 여부와 무관하게 소유한 단일 WebView의 listener/bridge/client를 해제하고 parent에서 제거한 뒤 destroy/null 처리한다. renderer-death 경로에서 이미 null인 경우 중복 destroy하지 않는다.

리뷰 회귀 계약을 추가한 첫 RED 실행은 18개 테스트에서 7개 failure를 기록했다. 6개 결함 중 heap 항목이 기존 32 MP 계약과 새 heap-gate 계약 두 곳에서 실패했기 때문에 failure 수가 하나 더 많았다. 각 수정 뒤 focused test를 통과시켰고, 최종 전체 결과는 18/18 GREEN 및 `py_compile` 성공이다.

리뷰 수정 뒤 다시 실행한 offline clean build는 33/33 task, `BUILD SUCCESSFUL in 1m 39s`였고, 최종 APK는 83,983 bytes와 SHA-256 `CA5693424A0E5431A7B2A90E23C516A0433D6C9D9EDA890AFA1527CF90A9F30B`이다. `apksigner`는 v2 signer 1개로 `Verifies`, `aapt` package/SDK/launcher metadata는 기존 계약과 동일하다. 이 addendum의 artifact identity가 이전 중간 빌드보다 우선한다.
