# Task 9 사전 감사 — Android scaffold와 빈 WebView

## 결론

Task 9는 새 `app/` 프로젝트를 **AGP 8.7.3 + Gradle 8.9 + compile/target SDK 35 +
Java source/target 17**로 만드는 것이 가장 작고 안전하다. Gradle 자체는 현재 Android
Studio JBR 21.0.10으로 실행한다. 앱 코드는 Android 플랫폼 API만 사용하고 `dependencies {}`는
비워 둔다. 특히 원본 프로젝트의 `androidx.webkit` 의존성은 복사하지 않는다.

현재 `GameForge/app/`은 존재하지 않는다. 이번 감사에서는 앱 코드나 scaffold를 만들지 않았다.

## 확인한 로컬 환경

| 항목 | 현재 상태 | Task 9 선택 |
|---|---|---|
| Android SDK | `C:\Users\SAMSUNG\AppData\Local\Android\Sdk` | `local.properties`에 이 경로 고정 |
| SDK platforms | `android-35` rev 2, `android-36.1`, `android-37.0` | `compileSdk 35`, `targetSdk 35` |
| SDK Build Tools | `34.0.0`, `36.0.0`, `36.1.0`, `37.0.0` | AGP 8.7 기본인 `34.0.0` 사용 |
| Platform Tools | `37.0.0` | 이후 adb 설치 검증에 사용 가능 |
| Gradle wrapper cache | `8.9`, `9.0.0`, `9.4.1` | 이미 완전히 캐시된 `8.9` |
| AGP cache | `8.7.3`, `9.2.1` | 브리프와 API 35에 맞는 `8.7.3` |
| Java runtime | Android Studio JBR `21.0.10` | Gradle 실행 JVM으로 사용 |
| Java bytecode | 선택 사항 | `sourceCompatibility/targetCompatibility = 17` |

공식 AGP 8.7 호환표도 최대 API 35, Gradle 8.9, SDK Build Tools 34.0.0, 최소
JDK 17을 명시한다. 따라서 이 조합은 로컬 설치와 브리프를 동시에 만족한다.
[Android Gradle Plugin 8.7 compatibility](https://developer.android.com/build/releases/agp-8-7-0-release-notes#compatibility)
Gradle 8.9는 Java 21에서 실행 가능하다.
[Gradle Java compatibility](https://docs.gradle.org/current/userguide/compatibility.html#java_runtime)

참고로 원본 webviewtestbed에서 `gradlew.bat :app:assembleDebug --offline --no-daemon`을
실행했을 때 wrapper, AGP, SDK, AAPT2와 Java compiler 단계까지 모두 오프라인으로 해결되었다.
빌드는 원본 `MainActivity.java`의 누락된 `KeyDispatchCount` 타입 때문에
`:app:compileDebugJavaWithJavac`에서 실패했다. 이는 로컬 Android toolchain 문제가 아니지만,
**성공 빌드 증거로 간주해서는 안 된다**. 새 최소 Task 9 프로젝트에서 별도로 성공을 확인해야 한다.

## 검토한 선택지

1. **권장 — AGP 8.7.3 / Gradle 8.9 / API 35 / Java 17 bytecode**
   - 브리프와 정확히 일치하고 필요한 artifacts가 캐시되어 있다.
   - Build Tools 34.0.0도 설치되어 있어 `--offline` 검증이 가능하다.
2. AGP 9.2.1 / Gradle 9.4.1 / JBR 21
   - 캐시는 있지만 Task 9에 필요 없는 대규모 toolchain 변경이다.
   - DSL/기본값 변화와 Task 10 회귀 위험만 늘리므로 사용하지 않는다.
3. 원본 webviewtestbed 전체 복제
   - wrapper만 재사용할 수는 있지만 앱 코드와 AndroidX 의존성까지 복사하면 최소 scaffold가
     아니며 원본의 현재 Java 컴파일 오류도 따라온다. 채택하지 않는다.

## 최소 파일 집합과 고정 값

```text
app/
├── settings.gradle
├── build.gradle
├── gradle.properties
├── local.properties
├── gradlew
├── gradlew.bat
├── gradle/wrapper/gradle-wrapper.jar
├── gradle/wrapper/gradle-wrapper.properties
└── app/
    ├── build.gradle
    └── src/main/
        ├── AndroidManifest.xml
        ├── java/com/gameforge/spriteapp/MainActivity.java
        └── res/
            ├── values/strings.xml
            ├── values/styles.xml
            └── xml/network_security_config.xml
```

### Gradle 계약

- `gradle-wrapper.properties`: 원본의
  `https\://services.gradle.org/distributions/gradle-8.9-bin.zip` 그대로 사용한다.
- root `build.gradle`: `com.android.application`을 `8.7.3`으로 고정한다.
- module `build.gradle`:
  - `namespace/applicationId = com.gameforge.spriteapp`
  - `compileSdk 35`, `targetSdk 35`, `minSdk 29`
  - `sourceCompatibility/targetCompatibility = JavaVersion.VERSION_17`
  - 외부 `dependencies` 없음
  - `buildToolsVersion`은 생략한다. AGP 8.7 기본 `34.0.0`이 설치되어 있다.
- `gradle.properties` 권장 최소값:

```properties
org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=false
android.nonTransitiveRClass=true
```

- `local.properties`는 preflight 교정사항대로 새로 만든다:

```properties
sdk.dir=C\:\\Users\\SAMSUNG\\AppData\\Local\\Android\\Sdk
```

JBR 경로는 사용자별 값이므로 프로젝트 파일에 고정하지 않고 검증 명령에서 `JAVA_HOME`으로
지정한다.

## Manifest와 네트워크 보안

필수 permission은 `android.permission.INTERNET` 하나다. `ACCESS_NETWORK_STATE`는 Task 10에서
실제로 연결 상태 API를 사용할 때만 추가한다. MediaStore Downloads 저장에는 minSdk 29에서
저장소 permission이 필요하지 않다.

권장 application/activity 속성:

- `android:allowBackup="false"`: WebView 로그인/cookie 데이터가 백업 대상으로 확산되는 것을 방지.
- `android:hardwareAccelerated="true"`.
- `android:usesCleartextTraffic="false"`.
- `android:networkSecurityConfig="@xml/network_security_config"`.
- launcher activity는 `android:exported="true"`.
- `android:windowSoftInputMode="adjustResize"`.
- `android:configChanges`는 최소
  `keyboard|keyboardHidden|orientation|screenLayout|screenSize|smallestScreenSize|uiMode`로 두어
  회전/화면 모드 변화가 미션 중 WebView 재생성으로 이어지지 않게 한다.

`res/xml/network_security_config.xml`은 HTTPS 전용 정책만 둔다:

```xml
<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
    <base-config cleartextTrafficPermitted="false" />
</network-security-config>
```

Task 9 브리프 예시의 `usesCleartextTraffic="true"`는 제거해야 한다. ChatGPT 로그인 경로는
HTTPS이고 cleartext 허용은 자격 증명 흐름의 불필요한 공격면이다.
[Android cleartext guidance](https://developer.android.com/privacy-and-security/risks/cleartext-communications)
Network Security Config는 URL host allowlist가 아니다. Task 10의 `WebViewClient`가 URI를 파싱해
신뢰 host를 정확히 비교해야 한다.
[Unsafe WebView URI loading](https://developer.android.com/privacy-and-security/risks/unsafe-uri-loading)

## WindowInsets — targetSdk 35 필수 교정

Android 15에서 target 35 앱은 edge-to-edge가 기본 강제되므로 상태/내비게이션 바가 상단 상태
TextView나 하단 WebView를 가릴 수 있다.
[Android 15 edge-to-edge behavior](https://developer.android.com/about/versions/15/behavior-changes-15#edge-to-edge)

외부 AndroidX 없이 root view에 플랫폼 `View.OnApplyWindowInsetsListener`를 설치한다.

- API 30 이상: `insets.getInsets(WindowInsets.Type.systemBars() |
  WindowInsets.Type.displayCutout())`의 네 방향을 root padding에 반영.
- API 29: deprecated `getSystemWindowInsetLeft/Top/Right/Bottom()`을 fallback으로 사용.
- `root.requestApplyInsets()` 호출.
- Android 15에서 무력화되는 `Window.setDecorFitsSystemWindows(...)`에 의존하지 않는다.
- IME는 manifest의 `adjustResize`로 먼저 처리하고 Task 10 실기기에서 prompt 입력 시 다시 확인한다.

## 안전한 WebView 기본값

WebView는 `onCreate()`에서 **정확히 한 번** 만들고 Activity field로 유지한다. 미션 중
`new WebView`, `removeView`, `destroy`, 새 채팅 URL 로드는 금지한다.

필요한 설정:

```text
JavaScript                         true   (ChatGPT 필수)
DOM storage                       true
database                          true   (로그인/사이트 호환)
allowFileAccess                   false
allowContentAccess                false  (사진 첨부 범위 제외)
allowFileAccessFromFileURLs       false
allowUniversalAccessFromFileURLs  false
mixedContentMode                  MIXED_CONTENT_NEVER_ALLOW
JavaScriptCanOpenWindows          false
supportMultipleWindows            false
safeBrowsing                      true
CookieManager.acceptCookie        true
acceptThirdPartyCookies           true   (로그인 공급자 호환; Task 10에서 실검증)
```

파일 접근을 켜는 브리프 예시는 Task 10 범위에 사진 첨부가 없으므로 사용하지 않는다.
[Android WebView file-access security](https://developer.android.com/privacy-and-security/risks/webview-unsafe-file-inclusion)
`addJavascriptInterface`도 필요 없다. 검증된 `evaluateJavascript` 요청/응답과
`DownloadListener`만 Task 10에서 연결한다.

## MainActivity의 Task 10 확장 지점

한 파일을 유지하되 메서드 경계를 먼저 고정한다. 다음 이름은 제안이며 책임 분리가 핵심이다.

```text
buildUi()                    상태/프롬프트/버튼/WebView를 한 번 생성
applySystemBarInsets(root)   플랫폼 WindowInsets 처리
configureWebView()           위 보안 기본값만 설정
installNavigationPolicy()   Task 10 신뢰 host와 외부 navigation 차단
installDownloadHandling()   검증된 DownloadListener + PNG 저장 경로
startMission(prompt)         missionRunning 전이와 send 시작
pollLatestAssistantTurn()    __androidWtbTurns 캐시 + 최신 turn 역순 탐색
finishMission(message)       callback 취소, 버튼 복구, 성공 상태
failMission(message)         모든 종단 오류의 공통 해제/재시도 상태
```

구조 원칙:

- `Handler`와 polling `Runnable`은 field 하나씩만 두고 새 mission 전에 기존 callback을 제거한다.
- `missionRunning` 상태 변경은 `start/finish/fail` 세 경로로만 한다.
- 모든 UI 변경은 main thread에서 수행한다.
- WebViewClient/DownloadListener는 한 번 설치하고 mission마다 교체하지 않는다.
- 신뢰 host 검사는 문자열 `contains/startsWith`가 아니라 파싱된 `Uri.getScheme()`와
  `Uri.getHost()`의 정확한 host 또는 `"." + baseDomain` suffix 비교로 한다.
- `onSaveInstanceState`에 prompt/status를 보존하되 cookie/session은 WebView 데이터 디렉터리에 맡긴다.
- `onDestroy`에서는 callbacks를 먼저 제거한다. 최종 Activity 종료 때만 WebView를 정리하며,
  미션 중 transient configuration change로 파괴되지 않도록 manifest 설정을 유지한다.
- Task 10의 다운로드 성공은 MediaStore write/PNG decode·re-encode가 끝난 뒤에만 확정한다.

## 실제 빌드 검증 명령 — PowerShell

Task 9 구현 후 GameForge의 새 프로젝트에서 다음을 그대로 실행한다.

```powershell
Set-Location 'C:\Users\SAMSUNG\Documents\Codex\GameForge\app'
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
$env:ANDROID_HOME = 'C:\Users\SAMSUNG\AppData\Local\Android\Sdk'
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME

.\gradlew.bat --version
.\gradlew.bat :app:clean :app:assembleDebug --offline --no-daemon --console=plain

$apk = Resolve-Path '.\app\build\outputs\apk\debug\app-debug.apk'
Get-Item -LiteralPath $apk | Select-Object FullName, Length
Get-FileHash -Algorithm SHA256 -LiteralPath $apk
& "$env:ANDROID_HOME\build-tools\34.0.0\apksigner.bat" verify --verbose $apk
& "$env:ANDROID_HOME\build-tools\34.0.0\aapt.exe" dump badging $apk
```

합격 조건:

1. `gradlew --version`이 Gradle 8.9와 JVM 21.0.10을 표시한다.
2. `assembleDebug`가 `BUILD SUCCESSFUL`과 exit code 0으로 끝난다.
3. APK가 존재하고 0 byte보다 크다.
4. `apksigner verify`가 exit code 0이다.
5. `aapt dump badging`에 package `com.gameforge.spriteapp`, targetSdkVersion `35`, launcher
   activity `.MainActivity`가 나타난다.

온라인 fallback 없이 캐시 완전성을 증명하려면 첫 합격은 반드시 `--offline`로 수행한다. 실패 시
`--refresh-dependencies`를 바로 쓰지 말고 먼저 SDK 경로, wrapper 8.9, AGP 8.7.3 cache, API 35,
Build Tools 34.0.0을 대조한다.

## 구현 전 체크리스트

- [ ] 원본에서 wrapper 네 파일만 복사하고 앱 코드/AndroidX 의존성은 복사하지 않는다.
- [ ] 새 `local.properties`를 위 SDK 경로로 만든다.
- [ ] target/compile 35, min 29, Java source/target 17을 고정한다.
- [ ] INTERNET만 선언하고 cleartext/file/content access를 막는다.
- [ ] 플랫폼 WindowInsets를 root에 적용한다.
- [ ] WebView를 한 번만 만들고 Task 10용 메서드 경계를 둔다.
- [ ] PowerShell의 `gradlew.bat ... --offline`로 실제 APK와 서명을 검증한다.

