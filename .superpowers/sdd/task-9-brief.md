### Task 9: 웹뷰 미니앱 1 — gradle 스캐폴드 + 빈 웹뷰 빌드

**Files:**
- Create: `app/settings.gradle`, `app/build.gradle`, `app/gradle.properties`
- Copy: `app/gradlew`, `app/gradlew.bat`, `app/gradle/wrapper/*`, `app/local.properties` (webviewtestbed에서)
- Create: `app/app/build.gradle`, `app/app/src/main/AndroidManifest.xml`
- Create: `app/app/src/main/res/values/strings.xml`, `app/app/src/main/res/values/styles.xml`
- Create: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java` (뼈대)

**Interfaces:**
- Produces: `./gradlew assembleDebug` 통과하는 최소 앱 — 상태 TextView + 프롬프트 EditText + [생성] Button + WebView(chatgpt.com 로드, 쿠키 유지). Task 10이 MainActivity에 자동화 로직을 채운다.

- [ ] **Step 1: gradle 파일 작성 + wrapper 복사**

Run:
```bash
cd /c/Users/SAMSUNG/Documents/Codex/GameForge && mkdir -p app
SRC="/c/Users/SAMSUNG/Documents/Codex/2026-06-15/webview-test-webview-3-webview-google"
cp "$SRC/gradlew" "$SRC/gradlew.bat" app/
cp -r "$SRC/gradle" app/
cp "$SRC/local.properties" app/ 2>/dev/null || echo "local.properties 없음 — Step 4에서 생성"
```

`app/settings.gradle`:
```groovy
pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "GameForgeSpriteApp"
include ":app"
```

`app/build.gradle`:
```groovy
plugins {
    id "com.android.application" version "8.7.3" apply false
}
```

`app/gradle.properties`:
```properties
org.gradle.jvmargs=-Xmx2048m
```

`app/app/build.gradle`:
```groovy
plugins { id "com.android.application" }

android {
    namespace "com.gameforge.spriteapp"
    compileSdk 35
    defaultConfig {
        applicationId "com.gameforge.spriteapp"
        minSdk 29          // MediaStore.Downloads 경로만 쓰기 위해 (레거시 저장소 코드 배제)
        targetSdk 35
        versionCode 1
        versionName "0.1.0"
    }
    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}
```

- [ ] **Step 2: 매니페스트/리소스 작성**

`app/app/src/main/AndroidManifest.xml`:
```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <application
        android:allowBackup="true"
        android:hardwareAccelerated="true"
        android:label="@string/app_name"
        android:theme="@style/AppTheme"
        android:usesCleartextTraffic="true">
        <activity
            android:name=".MainActivity"
            android:configChanges="keyboard|keyboardHidden|orientation|screenSize"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
```

`app/app/src/main/res/values/strings.xml`:
```xml
<resources>
    <string name="app_name">GameForge Sprite</string>
</resources>
```

`app/app/src/main/res/values/styles.xml`:
```xml
<resources>
    <style name="AppTheme" parent="android:Theme.Material.Light.NoActionBar" />
</resources>
```

- [ ] **Step 3: MainActivity 뼈대 작성**

`app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`:
```java
package com.gameforge.spriteapp;

import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** GameForge 스프라이트 생성 미니앱.
 *  webviewtest 검증 패턴 이식(웹뷰 1개 재사용·파괴 금지·최신 turn만 읽기).
 *  이식 원본: Codex/2026-06-15/webview-test-webview-3-webview-google MainActivity.java */
public class MainActivity extends Activity {
    // 프롬프트 규격: PIPELINE.md 부록 A — 그리드/행 구성이 forge cut 인자와 일치해야 함
    static final String DEFAULT_PROMPT =
            "2D 횡스크롤 게임용 캐릭터 스프라이트 시트를 만들어줘.\n\n"
            + "캐릭터: 파란 모자를 쓴 꼬마 탐험가\n\n"
            + "요구사항:\n"
            + "- 같은 캐릭터로 4×4 그리드, 총 16프레임, 각 셀 같은 크기\n"
            + "- 순수한 흰 배경(#FFFFFF), 그림자 없음\n"
            + "- 픽셀아트 스타일\n"
            + "- 1행: idle(제자리 숨쉬기) 4프레임\n"
            + "- 2~3행: 달리기 사이클 8프레임\n"
            + "- 4행: 점프(도약→체공→하강→착지) 4프레임\n"
            + "- 캐릭터 발이 각 셀의 같은 높이에 오도록";

    TextView statusView;
    EditText promptInput;
    Button generateButton;
    WebView webView;   // 단 1개, 파괴/재생성 금지 (webviewtest 규칙)

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.WHITE);

        statusView = new TextView(this);
        statusView.setText("준비 — ChatGPT 로그인 후 [생성]을 누르세요");
        statusView.setPadding(24, 24, 24, 8);
        root.addView(statusView);

        promptInput = new EditText(this);
        promptInput.setText(DEFAULT_PROMPT);
        promptInput.setMaxLines(5);
        root.addView(promptInput,
                new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT));

        generateButton = new Button(this);
        generateButton.setText("생성");
        root.addView(generateButton);

        webView = new WebView(this);
        root.addView(webView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);
        configureWebView();
        webView.loadUrl("https://chatgpt.com");
    }

    /** webviewtestbed configureWebView 이식 (첨부/카메라 관련 제외) */
    private void configureWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);
        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
    }

    void status(String message) {
        runOnUiThread(() -> statusView.setText(message));
    }
}
```

- [ ] **Step 4: 빌드 확인**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/app && ./gradlew assembleDebug`
Expected: `BUILD SUCCESSFUL`. 실패 시:
- `SDK location not found` → `app/local.properties`에 `sdk.dir=C\:\\Users\\SAMSUNG\\AppData\\Local\\Android\\Sdk` 작성 (실제 SDK 경로 확인: webviewtestbed의 local.properties 참고)
- JDK 문제 → webviewtestbed가 빌드되던 환경 그대로인지 확인

---

