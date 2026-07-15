# Task 10 기술 설계 노트

## 범위와 우선순위

- 수정 대상은 구현 시 `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java` 한 파일이다. 이 문서는 생산 코드를 수정하지 않는다.
- `docs/PIPELINE.md`와 `preflight-corrections.md`가 기존 `task-10-brief.md`보다 우선한다.
- WebView는 Task 9에서 만든 인스턴스 **한 개만** 계속 사용한다. 미션 중 `new WebView`, `destroy`, 새 채팅 이동을 하지 않는다.
- 최종 성공 산출물은 실제 PNG 바이트인 `Download/sprite_YYYYMMDD_HHmmss.png` 하나다. 원격 MIME, URL 확장자, `download` 속성의 파일명은 신뢰하지 않는다.
- 외부 라이브러리 없이 Java/Android 표준 API만 사용한다.

## 핵심 구조

`missionRunning`만으로 여러 비동기 콜백을 구분하지 말고, 메인 스레드 소유 `Mission`을 둔다.

```text
Mission { id, nonce, deadlineUptime, finalName, phase,
          sourceClaimed, pendingDownloadId, pendingPublishUri }
Phase = BASELINE | INJECTING | SENDING | POLLING |
        ACQUIRING | DOWNLOADING | TRANSCODING | PUBLISHING
```

- `activeMission == null`과 `missionRunning == false`가 유휴 상태다.
- 모든 콜백은 캡처한 `missionId`가 현재 미션과 같은지 먼저 확인한다. 종료된 미션의 늦은 JS/Handler/DownloadManager 콜백은 무시한다.
- `claimSource(id, kind)`가 최초 소스 하나만 원자적으로 선택한다. 다운로드 버튼 클릭 뒤 `DownloadListener`와 preview fallback이 경합해도 하나만 저장한다.
- 생성 버튼은 시작 시 비활성화하고 `finishSuccess`/`finishFailure`에서 항상 다시 활성화한다.

권장 필드: 메인 `Handler`, 단일 스레드 `ExecutorService`(디코드/PNG 압축/MediaStore 쓰기), `DownloadManager`, 완료 `BroadcastReceiver`, 증가하는 `nextMissionId`, `Mission activeMission`. Bitmap 작업은 UI 스레드에서 하지 않는다.

## 메서드 지도

### 미션과 수명주기

- `startGeneration()` — 유휴/프롬프트/현재 top-level URL 신뢰 여부 검사, 미션·nonce·5분 절대 deadline 생성, baseline 시작.
- `isCurrent(long id)` — 모든 비동기 진입점의 stale callback 차단.
- `scheduleMissionTimeout(long id)` — 폴링뿐 아니라 다운로드/저장 단계까지 포함하는 단일 5분 timeout.
- `finishFailure(long id, String message)` — Handler 콜백, pending DownloadManager 항목, pending MediaStore row를 정리하고 `missionRunning=false`, `activeMission=null`, 버튼 활성화, 명확한 실패 상태 표시.
- `finishSuccess(long id, Uri uri)` — 공개 PNG URI를 다시 열어 검증한 뒤에만 같은 상태 정리와 완료 Toast/`forge pull` 안내.
- `onDestroy()` — timeout/poll 제거, receiver 해제, executor 종료, pending staging 정리. 미션 코드에서 WebView를 교체하거나 재생성하지 않는다.

### 주입·전송·폴링

- `buildBaselineJs()` — 원본의 `lastAssistantNode()` 패턴을 사용해 baseline assistant 노드/개수와 기존 image `currentSrc/src` 집합을 기록한다.
- `buildPromptInjectionJs(String prompt)` — 원본 패턴을 거의 그대로 이식한다.
- `buildSendJs()` — 원본 button 방식. Java 콜백은 결과가 정확히 `clicked-send-button`일 때만 다음 단계로 간다. `no-enabled-send`, null, 예외는 즉시 `finishFailure`한다.
- `pollForImage(long id)` / `buildImagePollJs()` — 3초 간격. `window.__androidWtbTurns`를 캐시하고 마지막 자식부터 역순으로 찾은 **최신 assistant turn 하나만** 조사한다.

`buildImagePollJs()`의 준비 조건은 모두 참이어야 한다.

1. baseline 이후의 최신 assistant turn이다.
2. 그 turn 안에 baseline에 없던 대형 이미지가 있다(예: natural area > 9000, width >= 256).
3. stop/busy가 사라졌다. busy 검색은 최신 turn의 visible control을 먼저 보고, 그다음 visible 전역 composer control만 본다. 숨은 과거 stop 버튼은 무시한다.

JS 결과는 문자열 포함 여부가 아니라 `unwrapJsString` + `JSONObject`로 파싱한다. 파싱 오류도 계속 대기하지 말고 실패로 종료한다.

### 원본 우선 획득

- `probeOriginalSourceJs()` — 최신 assistant turn 내부에서만 다음 순서로 찾는다.
  1. preview를 감싼 visible `<a>` 또는 `[download]`의 `blob:/data:/http(s):` href
  2. download/save/open-image 의미의 visible 링크
  3. href 없는 visible 다운로드 버튼
- 직접 URL이면 Java로 반환하여 `routeSource`로 보낸다. 버튼이면 한 번 클릭하고 `DownloadListener`를 잠시 기다린 뒤 새로 노출된 링크를 한 번 더 조사한다.
- `DownloadListener`가 오지 않고 링크도 생기지 않을 때만 최신 turn의 baseline 밖 가장 큰 preview `currentSrc/src`를 fallback으로 사용한다.
- 어떤 경로든 `no-src`, 빈 URL, 미지원 scheme은 `finishFailure`; 상태만 남긴 채 미션을 붙잡아 두지 않는다.

### DownloadListener와 소스 라우팅

- `configureWebView()`에서 브리지, 제한형 `WebViewClient`, `WebChromeClient`와 함께 반드시 `setDownloadListener(new SpriteDownloadListener())`를 한 번 설정한다.
- `SpriteDownloadListener.onDownloadStart(...)`는 활성 미션에서만 `claimSource` 후 `routeSource`를 호출한다. 미션 밖 임의 다운로드는 저장하지 않고 차단 상태를 표시한다.
- `routeSource(long id, String url, String userAgent, String contentDisposition)`:
  - `blob:` — top frame에서 `fetch -> Blob -> FileReader.readAsDataURL`; 성공/실패 모두 nonce를 붙여 `GameForgeBridge`로 회신한다.
  - `data:` — nonce와 함께 브리지로 전달한다.
  - `http:`/`https:` — 쿠키(`CookieManager.getCookie(url)`)와 User-Agent를 넣어 `DownloadManager`의 앱 전용 staging 파일로 enqueue한다.
  - 그 밖의 scheme — 즉시 실패한다.
- 브리지는 `GameForgeBridge` 이름을 유지하되, Java가 만든 예측 불가능한 mission nonce와 현재 phase가 맞는 요청만 받는다. JS가 준 파일명·MIME은 받지 않는다. 이는 `addJavascriptInterface`가 하위 frame에도 노출되는 위험을 줄인다.

## HTTP의 실제 완료

`enqueue()`는 성공이 아니다. 다음 경로만 허용한다.

1. `ACTION_DOWNLOAD_COMPLETE` receiver를 `onCreate`에서 등록한다(API 33+는 `RECEIVER_NOT_EXPORTED`).
2. broadcast의 id가 현재 `pendingDownloadId`와 같은지 확인한다.
3. `DownloadManager.Query`로 `STATUS_SUCCESSFUL`인지 확인하고, 실패면 `COLUMN_REASON`을 포함해 미션을 해제한다.
4. `getUriForDownloadedFile(id)`의 stream을 worker에서 읽어 공통 PNG 변환기로 보낸다.
5. 변환 성공/실패 뒤 `DownloadManager.remove(id)`로 staging을 정리한다.
6. 최종 MediaStore PNG가 닫히고 재검증되기 전에는 `succeed()`를 호출하지 않는다.

프로세스가 죽으면 JS 미션도 복원할 수 없으므로 다음 실행은 유휴 상태에서 재시도한다. 남은 staging 파일은 앱 시작 시 정리한다.

## 모든 입력의 공통 PNG 관문

다음 메서드 하나로 blob/data/http를 합친다.

- `decodeDataUrlBounded(...)` — `data:image/*;base64,` 형식만 허용하고 크기 상한 안에서 Base64 디코드.
- `readBounded(InputStream, MAX_ENCODED_BYTES)` — HTTP staging도 같은 encoded-byte 상한 적용.
- `transcodeAndPublishPng(long id, byte[] encoded)` — worker 전용.
- `insertPendingPng(String exactName)` / `verifyPublishedPng(Uri uri)`.

변환 순서:

1. `BitmapFactory.Options.inJustDecodeBounds`로 이미지 여부·가로·세로·총 픽셀 상한을 검사한다(권장: encoded 32 MiB, 한 변 8192, 총 32 MP).
2. `BitmapFactory.decodeByteArray`로 실제 Bitmap을 만든다. null이면 HTML/오류 페이지/손상 파일로 보고 실패한다.
3. `MediaStore.Downloads`에 `DISPLAY_NAME=finalName`, `MIME_TYPE=image/png`, `RELATIVE_PATH=Download`, `IS_PENDING=1` row를 삽입한다.
4. `Bitmap.compress(PNG, 100, output)`가 true인지 확인하고 stream을 닫는다.
5. row를 다시 열어 PNG 8-byte signature와 decode bounds를 확인한다.
6. `IS_PENDING=0`으로 공개한 후에만 성공한다. 중간 오류에서는 pending row를 삭제한다.

최종 이름은 Java가 만든 `sprite_yyyyMMdd_HHmmss.png`만 사용한다. 확장자를 MIME에서 덧붙이지 않으므로 `.png.webp`가 생기지 않는다. 같은 초 이름이 이미 있으면 다음 미사용 timestamp를 골라 `(1)` 같은 시스템 rename을 피한다.

## navigation 보안 경계

- top-level navigation은 HTTPS만 허용한다.
- v0.1 allowlist는 `chatgpt.com` 및 그 하위 호스트, `auth.openai.com` 및 그 하위 호스트, 정확한 `auth0.openai.com`이다. host 비교는 소문자화 후 `host.equals(base) || host.endsWith("." + base)` 형태로 점 경계를 지킨다.
- `shouldOverrideUrlLoading(WebView, WebResourceRequest)`에서 `isForMainFrame()` 요청만 검사한다. 허용 host면 false, 나머지는 외부 앱으로 보내지 않고 true로 차단한다. subresource까지 막으면 ChatGPT가 깨지므로 그대로 둔다.
- `onPageStarted`에서도 동일 검사를 반복해 redirect 우회를 막는다. 미션 중 차단/navigation/page 오류/render process 종료는 `finishFailure`로 끝낸다.
- JS 평가와 저장 시작 전에도 `webView.getUrl()`이 신뢰 URL인지 다시 확인한다.
- 소셜 OAuth host는 광범위 wildcard로 열지 않는다. 필요 시 실제 로그인 방식의 정확한 IdP host만 별도 승인 후 추가한다.

## 원본에서 재사용할 패턴과 바꿀 부분

원본: `2026-06-15/webview-test-webview-3-webview-google/app/src/main/java/com/example/webviewtestbed/MainActivity.java`

- 재사용: WebView 연결 순서와 `DownloadListener` 설정 `431-442`.
- 재사용: prompt editor 탐색·native setter·input event `2586-2610`.
- 재사용: visible send button 선택 `2706-2720`; 단 Java에서 성공 문자열을 엄격히 확인.
- 재사용: 다운로드 control 우선 탐색과 `saveUrl` 분기 `2941-2973`; 단 검색 범위를 최신 turn으로 제한하고 preview는 최후 fallback.
- 재사용: `__androidWtbTurns` 캐시 + 역순 최신 assistant 탐색, visible stop 판정 `2991-3011`.
- 재사용: blob fetch/FileReader 브리지 패턴 `3458-3469`, 쿠키/User-Agent DownloadManager 요청 `3494-3509`, filename 정제 `3428-3438`.
- 재사용: listener 분기 `4025-4040`, bridge callback의 UI-thread 전환 `4053-4079`, base64 저장 성공/오류 callback 형태 `4105-4127`.
- **그대로 쓰지 않음:** 원본 `3816-3830`은 모든 http(s) navigation을 허용한다.
- **그대로 쓰지 않음:** 원본 `3525-3564`는 원본 바이트를 MIME 확장자로 저장한다. 공통 Bitmap PNG 재인코딩으로 교체한다.
- **그대로 쓰지 않음:** 원 브리프의 HTTP enqueue 직후 `succeed()` 호출. 완료 broadcast → decode → PNG publish 뒤로 이동한다.

## 검증 체크리스트

자동 검증:

- [ ] `gradlew.bat assembleDebug` 성공, 외부 의존성 없음.
- [ ] MainActivity에서 `new WebView`가 Task 9의 한 곳뿐이고 `destroy`/새 채팅 코드가 없음.
- [ ] `setDownloadListener`, `GameForgeBridge`, 제한형 `WebViewClient`가 모두 설정됨.
- [ ] send 실패, poll JSON 오류, timeout, no-src, unsupported scheme, blob fetch 오류, invalid base64, HTTP 실패, decode null/초과 크기, MediaStore 쓰기/검증 오류 각각이 `missionRunning=false`와 버튼 재활성화로 끝남.
- [ ] fixture data PNG, data WebP, blob JPEG/WebP, HTTP PNG/WebP가 모두 최종 PNG signature·`image/png`·정확한 `sprite_*.png` 이름으로 저장됨.
- [ ] DownloadManager enqueue 직후 완료 상태/Toast가 나오지 않고 완료 broadcast 뒤에만 나옴.
- [ ] 원본 링크가 있으면 preview보다 선택되고, 버튼 경로는 `DownloadListener`를 통하며, 둘 다 없을 때만 최신 turn preview를 사용함.
- [ ] 과거 assistant turn 이미지와 숨은 과거 stop 버튼을 무시함.
- [ ] untrusted top-level HTTPS, HTTP, `intent:`, `file:`, `javascript:` navigation이 차단되고 ChatGPT subresource는 정상 로드됨.
- [ ] timeout/실패 직후 같은 WebView에서 [생성] 재시도가 가능하며 늦은 이전 callback이 새 미션을 종료하지 않음.
- [ ] APK 빌드 후 `adb devices -l`을 설치 직전에 다시 확인하고 `adb install -r ...app-debug.apk` 성공.

사람 인계:

- [ ] 실제 WebView에서 ChatGPT 최초 로그인.
- [ ] [생성] 한 번으로 최신 assistant turn의 실제 생성 이미지가 저장되는지 확인.
- [ ] 폰 `Download/`의 파일을 열어 PNG임을 확인하고 PC에서 `forge pull`이 이를 수집하는지 확인.

## API 근거

- Android `DownloadManager`의 완료 broadcast와 완료 URI: https://developer.android.com/reference/android/app/DownloadManager
- `BitmapFactory` decode와 `Bitmap.compress(PNG, ...)` worker-thread 요구: https://developer.android.com/reference/android/graphics/BitmapFactory 및 https://developer.android.com/reference/android/graphics/Bitmap
- `WebViewClient.shouldOverrideUrlLoading`: https://developer.android.com/reference/android/webkit/WebViewClient
- OpenAI가 안내하는 ChatGPT 인증 host: https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web
