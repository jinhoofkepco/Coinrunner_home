# Task 9 완료 보고서 — Android 스캐폴드와 빈 WebView

## 구현 결과

`app/`에 외부 AndroidX 의존성이 없는 플랫폼 전용 Android 프로젝트를 만들었다.

- Gradle wrapper 8.9 / Android Gradle Plugin 8.7.3
- `compileSdk 35`, `targetSdk 35`, `minSdk 29`
- Java source/target 17
- application/package: `com.gameforge.spriteapp`
- INTERNET 권한만 선언한 exported launcher `MainActivity`
- HTTPS 전용 network security config, cleartext/파일/content/mixed-content 차단
- 백업과 기기 전송에서 앱 데이터 제외
- targetSdk 35용 플랫폼 `WindowInsets` 처리
- 상태 TextView, 프롬프트 EditText, 생성 Button, 단일 WebView를 프로그램 UI로 구성
- ChatGPT/OpenAI의 HTTPS 정규 host와 하위 도메인만 허용하는 navigation 정책
- Task 10용 필드/메서드 계약 유지: `statusView`, `promptInput`, `generateButton`, `webView`, `status()`, `installNavigationPolicy()`, `installDownloadHandling()`
- DownloadListener, prompt 전송, assistant turn polling, PNG 저장 자동화는 Task 10 범위로 남김

## 생성 파일

- `app/settings.gradle`
- `app/build.gradle`
- `app/gradle.properties`
- `app/local.properties`
- `app/gradlew`, `app/gradlew.bat`
- `app/gradle/wrapper/gradle-wrapper.jar`
- `app/gradle/wrapper/gradle-wrapper.properties`
- `app/app/build.gradle`
- `app/app/src/main/AndroidManifest.xml`
- `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`
- `app/app/src/main/res/values/strings.xml`
- `app/app/src/main/res/values/styles.xml`
- `app/app/src/main/res/xml/network_security_config.xml`
- `app/app/src/main/res/xml/data_extraction_rules.xml`
- `app/app/src/main/res/drawable/ic_launcher.xml`
- `app/scaffold_contract_test.py`

표준 wrapper 실행 스크립트와 binary JAR만 검증된 webviewtestbed 원본에서 기계적으로 복사했고, 나머지 파일은 새로 작성했다.

## TDD 증거

1. 스캐폴드가 없는 상태에서 `python scaffold_contract_test.py` 실행:
   - 필수 Gradle 파일, manifest, network config, MainActivity 부재로 4개 계약이 예상대로 실패했다.
2. 최초 구현 뒤 같은 검사:
   - 4/4 통과.
3. deprecated API 경고를 호환 메서드 범위로 제한하는 계약을 먼저 추가:
   - 해당 단일 검사가 예상대로 실패한 뒤 구현하고 5/5 통과.
4. lint가 발견한 백업 규칙/아이콘/필수 JavaScript 표시 계약을 먼저 추가:
   - 2 failures + 1 error로 예상대로 실패한 뒤 구현하고 최종 `6/6 OK`를 확인했다.

## 실제 확인한 빌드와 APK

### Toolchain

`gradlew.bat --version`:

- Gradle 8.9
- Launcher JVM 21.0.10 (Android Studio JBR)
- Windows 10 amd64

### 오프라인 clean build

다음 명령을 Android Studio JBR과 로컬 SDK를 지정해 실행했다.

```powershell
.\gradlew.bat :app:clean :app:assembleDebug --offline --no-daemon --console=plain
```

확인 결과:

- `BUILD SUCCESSFUL in 1m 21s`
- `33 actionable tasks: 33 executed`
- Java deprecated 경고를 메서드 범위 suppression으로 정리한 뒤 깨끗한 출력으로 성공

### APK 검사

위 성공 빌드에서 생성된 `app/app/build/outputs/apk/debug/app-debug.apk`를 검사했다.

- 파일 크기: 19,266 bytes
- SHA-256: `6EDFADA257A5418E5BF427F40C681E56458B792BAF874E8319E4B916442EF6F0`
- `apksigner verify --verbose --print-certs`: exit 0
- APK Signature Scheme v2: `true`
- signer: `C=US, O=Android, CN=Android Debug`
- package: `com.gameforge.spriteapp`
- versionCode/versionName: `1` / `0.1.0`
- compileSdk/minSdk/targetSdk: `35` / `29` / `35`
- permission: `android.permission.INTERNET`
- launcher: `com.gameforge.spriteapp.MainActivity`
- packaged manifest에서 `allowBackup=false`, `usesCleartextTraffic=false`, `networkSecurityConfig`, `exported=true`, `adjustResize` 확인

## Lint와 독립 리뷰

`lintDebug --offline --no-daemon`은 `BUILD SUCCESSFUL`, 0 errors로 끝났고 다음 3 warnings를 찾았다.

- 필수 JavaScript 사용 표시
- Android 12+ data extraction rules 미지정
- application icon 미지정

각 경고에 대해 메서드 범위 `@SuppressLint("SetJavaScriptEnabled")`, 전면 제외 data extraction rules, 최소 vector icon을 추가했고 그 계약 검사는 6/6 통과했다.

독립 리뷰 결과 치명적인 보안/빌드 문제는 없었고 조건부 승인되었다. 확인된 합격 항목은 toolchain 버전, 외부 의존성 없음, HTTPS/file/content/mixed-content 보안, 백업 제외, WindowInsets, 단일 WebView, 정확한 host 경계 검사, 계약 테스트와 기존 APK 서명이다.

## 남은 확인과 Task 10 인계

- 마지막 lint 정리 변경(data extraction rules/icon/SuppressLint) 뒤 시작한 결합 clean build/lint는 사용자 중단으로 완료 출력을 받지 못했다. 위 APK 크기/hash/signature/aapt 결과는 그 직전 성공 빌드 산출물 기준이다. Task 10 구현을 합친 뒤 최종 clean assemble/lint에서 다시 확인해야 한다.
- `scaffold_contract_test.py`의 `setDownloadListener` 부재 검사는 Task 9 경계를 고정한다. Task 10이 DownloadListener를 구현할 때 이 부정 검사를 실제 다운로드 계약을 확인하는 긍정 검사로 교체해야 한다.
- deprecated suppression 개수를 정확히 2개로 고정한 검사는 Task 10에서 호환 API가 늘면 느슨하게 바꾸는 것이 안전하다.
- API 29/35 실제 WindowInsets, ChatGPT/OpenAI 로그인 redirect, WebView cookie 유지, Task 10 자동화는 실기기 검증 항목이다.
- 기기 설치는 요청대로 Task 10 이후로 보류했다.

## 컨트롤러 fresh verification addendum

위의 중단/이전 APK 증거는 이 addendum으로 대체한다. 최종 Task 9 소스에서 계약 테스트 6/6이 통과했고, `gradlew.bat :app:assembleDebug --offline --no-daemon --console=plain`가 `BUILD SUCCESSFUL`로 끝났다. 새 APK는 21,047 bytes였고 `apksigner`가 v2 서명을 검증했으며 `aapt dump badging`의 package/SDK/launcher 검사도 exit 0이었다. 독립 재리뷰 결과 Critical/Important 없음으로 Task 9가 승인됐다.
