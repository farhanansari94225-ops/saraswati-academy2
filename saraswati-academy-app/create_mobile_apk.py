import os
import sys
import zlib
import struct

def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print("✅ बनाया:", path)


def _esc_kotlin(s: str) -> str:
    """Kotlin string literal के लिए safe escape (Bug 1 Fix)"""
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")


def _make_png(width, height, pixel_func):
    """Pure-python PNG writer (कोई external library नहीं चाहिए)"""
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0
        for x in range(width):
            r, g, b, a = pixel_func(x, y, width, height)
            raw.extend((r, g, b, a))

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 9)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _write_icon_pngs(base_res):
    """सभी density के लिए legacy PNG icons बनाता है (Minor 2 Fix)"""

    def pixel(x, y, w, h):
        # Blue background #0D47A1
        r, g, b, a = 13, 71, 161, 255
        # Book white shape in center
        bx1, bx2 = int(w * 0.24), int(w * 0.76)
        by1, by2 = int(h * 0.30), int(h * 0.72)
        if bx1 <= x <= bx2 and by1 <= y <= by2:
            # Split book pages
            mid = (bx1 + bx2) // 2
            if abs(x - mid) <= max(1, w // 48):
                r, g, b = 21, 101, 192  # spine
            else:
                r, g, b = 255, 255, 255
            # Book lines
            if (x > bx1 + int(w * 0.06)) and (x < bx2 - int(w * 0.06)):
                for ly in (int(h * 0.38), int(h * 0.46), int(h * 0.54)):
                    if abs(y - ly) <= max(1, h // 80):
                        r, g, b = 21, 101, 192
        # Yellow SDA mark bottom right
        if int(w * 0.60) <= x <= int(w * 0.72) and int(h * 0.58) <= y <= int(h * 0.68):
            r, g, b = 255, 213, 79
        return r, g, b, a

    densities = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, size in densities.items():
        png_data = _make_png(size, size, pixel)
        for name in ("ic_launcher.png", "ic_launcher_round.png"):
            full = os.path.join(base_res, folder, name)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(png_data)
        print(f"✅ बनाया: {folder}/ic_launcher.png ({size}x{size})")


def build():
    APP_URL = (
        sys.argv[1].strip()
        if len(sys.argv) > 1
        else "https://saraswati-digital-academy.streamlit.app"
    )
    if not APP_URL.startswith("http://") and not APP_URL.startswith("https://"):
        APP_URL = "http://" + APP_URL

    print(f"🚀 SaraswatiMobileApp v5.0 बन रहा है...\n🔗 Default URL: {APP_URL}\n")

    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SaraswatiMobileApp")
    res_dir = os.path.join(base, "app/src/main/res")

    # ---------------- ROOT GRADLE FILES ----------------
    write(os.path.join(base, "settings.gradle.kts"), '''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "SaraswatiMobileApp"
include(":app")
''')

    write(os.path.join(base, "build.gradle.kts"), '''plugins {
    id("com.android.application") version "8.2.2" apply false
    id("org.jetbrains.kotlin.android") version "1.9.22" apply false
}
''')

    write(os.path.join(base, "gradle.properties"), '''android.useAndroidX=true
android.enableJetifier=true
kotlin.code.style=official
org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
''')

    # ---------------- APP MODULE GRADLE (Proguard ON) ----------------
    write(os.path.join(base, "app/build.gradle.kts"), '''plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.saraswati.digitalacademy"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.saraswati.digitalacademy"
        minSdk = 24
        targetSdk = 34
        versionCode = 5
        versionName = "5.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.12.0")
    implementation("androidx.appcompat:appcompat:1.6.1")
    implementation("com.google.android.material:material:1.11.0")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.1.0")
    implementation("androidx.activity:activity-ktx:1.8.2")
}
''')

    # ---------------- PROGUARD RULES ----------------
    write(os.path.join(base, "app/proguard-rules.pro"), '''# WebView / JS Interface safe rules
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
-keepattributes JavascriptInterface
-keepattributes *Annotation*
-dontwarn android.webkit.**
-keep public class * extends android.webkit.WebViewClient
-keep public class * extends android.webkit.WebChromeClient
-keep class com.saraswati.digitalacademy.** { *; }
''')

    # ---------------- MANIFEST (Predictive back ON) ----------------
    write(os.path.join(base, "app/src/main/AndroidManifest.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE"
        android:maxSdkVersion="28" />

    <application
        android:allowBackup="true"
        android:hardwareAccelerated="true"
        android:icon="@mipmap/ic_launcher"
        android:roundIcon="@mipmap/ic_launcher_round"
        android:label="@string/app_name"
        android:supportsRtl="true"
        android:enableOnBackInvokedCallback="true"
        android:networkSecurityConfig="@xml/network_security_config"
        android:theme="@style/Theme.AppCompat.Light.NoActionBar">

        <activity
            android:name=".MainActivity"
            android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"
            android:exported="true"
            android:launchMode="singleTop">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
''')

    # ---------------- RESOURCES ----------------
    write(os.path.join(base, "app/src/main/res/values/strings.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">Saraswati Academy</string>
</resources>
''')

    write(os.path.join(base, "app/src/main/res/xml/network_security_config.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
    <base-config cleartextTrafficPermitted="true">
        <trust-anchors>
            <certificates src="system" />
        </trust-anchors>
    </base-config>
</network-security-config>
''')

    # ---------------- ADAPTIVE ICON (API 26+) ----------------
    write(os.path.join(base, "app/src/main/res/drawable/ic_launcher_foreground.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#FFFFFF"
        android:pathData="M26,34h26c4,0 7,3 7,7v36c0,2 -2,3 -4,3h-22c-4,0 -7,-3 -7,-7v-36c0,-2 0,-3 0,-3z" />
    <path
        android:fillColor="#E3F2FD"
        android:pathData="M59,41c0,-4 3,-7 7,-7h18v42h-18c-4,0 -7,3 -7,7v-42z" />
    <path
        android:strokeColor="#1565C0"
        android:strokeWidth="2.5"
        android:pathData="M33,44h17 M33,51h17 M33,58h13" />
    <path
        android:fillColor="#FFD54F"
        android:pathData="M56,69 L64,57 L72,69 L68,69 L64,63 L60,69 Z" />
</vector>
''')

    write(os.path.join(base, "app/src/main/res/drawable/ic_launcher_background.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path android:fillColor="#0D47A1" android:pathData="M0,0h108v108h-108z" />
</vector>
''')

    write(os.path.join(base, "app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
</adaptive-icon>
''')

    write(os.path.join(base, "app/src/main/res/mipmap-anydpi-v26/ic_launcher_round.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
</adaptive-icon>
''')

    # Legacy PNG icons (API 24-25 + OEM launcher safe)
    _write_icon_pngs(res_dir)

    # ---------------- MAIN ACTIVITY (v5.0) ----------------
    main_kt = r'''package com.saraswati.digitalacademy

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.DownloadListener
import android.webkit.RenderProcessGoneDetail
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout

class MainActivity : AppCompatActivity() {

    private lateinit var rootFrame: FrameLayout
    private lateinit var mainLayout: LinearLayout
    private lateinit var webView: WebView
    private lateinit var swipe: SwipeRefreshLayout
    private lateinit var loadingLayout: LinearLayout
    private lateinit var errorLayout: LinearLayout
    private lateinit var errorText: TextView

    private var customView: View? = null
    private var customViewCallback: WebChromeClient.CustomViewCallback? = null
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val DEFAULT_URL = "__APP_URL__"
    private val PREFS_NAME = "saraswati_prefs"
    private val PREF_URL_KEY = "app_url"

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (filePathCallback == null) return@registerForActivityResult
        val results: Array<Uri>? = if (result.resultCode == RESULT_OK) {
            val data = result.data
            if (data?.data != null) arrayOf(data.data!!) else null
        } else null
        filePathCallback?.onReceiveValue(results)
        filePathCallback = null
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        rootFrame = FrameLayout(this)

        mainLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.WHITE)
        }

        // ----- Top Bar -----
        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Color.parseColor("#0D47A1"))
            setPadding(24, 24, 16, 24)
            gravity = Gravity.CENTER_VERTICAL
        }

        val titleTv = TextView(this).apply {
            text = "📚 Saraswati Academy"
            contentDescription = "Saraswati Academy Title"
            setTextColor(Color.WHITE)
            textSize = 18f
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        }

        val reloadBtn = Button(this).apply {
            text = "🔄"
            contentDescription = "Reload"
            textSize = 16f
            setPadding(8, 0, 8, 0)
            setOnClickListener {
                errorLayout.visibility = View.GONE
                loadingLayout.visibility = View.VISIBLE
                swipe.isRefreshing = true
                webView.reload()
            }
        }

        val settingsBtn = Button(this).apply {
            text = "⚙️"
            contentDescription = "Settings"
            textSize = 16f
            setPadding(8, 0, 8, 0)
            setOnClickListener { showUrlDialog() }
        }

        topBar.addView(titleTv)
        topBar.addView(reloadBtn)
        topBar.addView(settingsBtn)
        mainLayout.addView(topBar)

        // ----- WebView + SwipeRefresh -----
        swipe = SwipeRefreshLayout(this)
        webView = WebView(this)

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            mediaPlaybackRequiresUserGesture = false
            loadWithOverviewMode = true
            useWideViewPort = true
            builtInZoomControls = false
            displayZoomControls = false
            mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
            cacheMode = WebSettings.LOAD_DEFAULT
            userAgentString = userAgentString + " SaraswatiMobileApp/5.0"
        }

        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true)

        webView.webViewClient = object : WebViewClient() {
            override fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) {
                super.onPageStarted(view, url, favicon)
                errorLayout.visibility = View.GONE
                loadingLayout.visibility = View.VISIBLE
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                loadingLayout.visibility = View.GONE
                swipe.isRefreshing = false
                injectMobileFixes()
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?
            ) {
                super.onReceivedError(view, request, error)
                if (request?.isForMainFrame == true) {
                    loadingLayout.visibility = View.GONE
                    swipe.isRefreshing = false
                    errorText.text = "❌ सर्वर से कनेक्ट नहीं हो पाया\n\n${error?.description ?: "Internet/Server जाँचें"}\n\nURL: ${request.url}"
                    errorLayout.visibility = View.VISIBLE
                }
            }

            // Minor 1: YouTube links को native YouTube App में खोलें
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?
            ): Boolean {
                val url = request?.url?.toString() ?: return false
                if (url.contains("youtube.com") || url.contains("youtu.be")) {
                    try {
                        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                        startActivity(intent)
                        return true
                    } catch (_: Exception) {
                        // YouTube app न हो तो WebView में ही खुले
                    }
                }
                return false
            }

            // Renderer crash safety (API 26+)
            override fun onRenderProcessGone(
                view: WebView?,
                detail: RenderProcessGoneDetail?
            ): Boolean {
                Toast.makeText(
                    this@MainActivity,
                    "WebView crash हुआ — ऐप reload हो रहा है...",
                    Toast.LENGTH_SHORT
                ).show()
                recreate()
                return true
            }
        }

        // ----- WebChromeClient (Fullscreen + File Chooser) -----
        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowCustomView(view: View?, callback: CustomViewCallback?) {
                if (customView != null) {
                    callback?.onCustomViewHidden()
                    return
                }
                customView = view
                customViewCallback = callback
                mainLayout.visibility = View.GONE
                rootFrame.addView(
                    view,
                    FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT
                    )
                )
            }

            override fun onHideCustomView() {
                if (customView != null) {
                    rootFrame.removeView(customView)
                    customView = null
                    customViewCallback?.onCustomViewHidden()
                    customViewCallback = null
                }
                mainLayout.visibility = View.VISIBLE
            }

            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback

                return try {
                    val intent = fileChooserParams?.createIntent()
                        ?: Intent(Intent.ACTION_GET_CONTENT).apply {
                            addCategory(Intent.CATEGORY_OPENABLE)
                            type = "*/*"
                        }
                    fileChooserLauncher.launch(intent)
                    true
                } catch (e: Exception) {
                    this@MainActivity.filePathCallback = null
                    false
                }
            }
        }

        // ----- Download Listener -----
        webView.setDownloadListener(DownloadListener { url, userAgent, contentDisposition, mimetype, _ ->
            try {
                if (url.startsWith("blob:") || url.startsWith("data:")) {
                    Toast.makeText(
                        this,
                        "यह डाउनलोड ब्राउज़र से करें या YouTube/Chrome में खोलें",
                        Toast.LENGTH_LONG
                    ).show()
                    return@DownloadListener
                }
                val fileName = URLUtil.guessFileName(url, contentDisposition, mimetype)
                val request = DownloadManager.Request(Uri.parse(url))
                request.setMimeType(mimetype)
                request.addRequestHeader("User-Agent", userAgent)
                request.setDescription("Saraswati Academy फाइल")
                request.setTitle(fileName)
                request.allowScanningByMediaScanner()
                request.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                )
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                dm.enqueue(request)
                Toast.makeText(this, "डाउनलोड शुरू...", Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                Toast.makeText(this, "डाउनलोड शुरू नहीं हो सका", Toast.LENGTH_SHORT).show()
            }
        })

        swipe.addView(webView)

        swipe.setOnChildScrollUpCallback { _, _ -> webView.scrollY > 0 }

        swipe.setOnRefreshListener {
            webView.reload()
        }

        mainLayout.addView(
            swipe,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
        )
        rootFrame.addView(
            mainLayout,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        // ----- LOADING OVERLAY -----
        loadingLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.WHITE)
        }
        loadingLayout.addView(ProgressBar(this))
        loadingLayout.addView(TextView(this).apply {
            text = "📚 Saraswati Academy\nलोड हो रहा है, कृपया प्रतीक्षा करें..."
            textSize = 15f
            gravity = Gravity.CENTER
            setPadding(32, 20, 32, 20)
        })
        rootFrame.addView(
            loadingLayout,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        // ----- ERROR OVERLAY -----
        errorLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.WHITE)
            visibility = View.GONE
            setPadding(32, 32, 32, 32)
        }
        errorText = TextView(this).apply {
            text = "सर्वर से कनेक्ट नहीं हो पाया"
            textSize = 15f
            gravity = Gravity.CENTER
            setTextColor(Color.parseColor("#B71C1C"))
        }
        val retryBtn = Button(this).apply {
            text = "🔄 दोबारा कोशिश करें"
            contentDescription = "Retry"
            setOnClickListener {
                errorLayout.visibility = View.GONE
                loadingLayout.visibility = View.VISIBLE
                webView.loadUrl(getSavedUrl())
            }
        }
        val urlBtn = Button(this).apply {
            text = "⚙️ Server URL बदलें"
            contentDescription = "Change Server URL"
            setOnClickListener { showUrlDialog() }
        }
        errorLayout.addView(errorText)
        errorLayout.addView(retryBtn)
        errorLayout.addView(urlBtn)
        rootFrame.addView(
            errorLayout,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        setContentView(rootFrame)

        // ----- Modern Back Handler -----
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (customView != null) {
                    webView.webChromeClient?.onHideCustomView()
                } else if (webView.canGoBack()) {
                    webView.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })

        // Bug 2 Fix: restoreState null check
        if (savedInstanceState != null && webView.restoreState(savedInstanceState) != null) {
            // restored
        } else {
            webView.loadUrl(getSavedUrl())
        }
    }

    private fun getSavedUrl(): String {
        val prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return prefs.getString(PREF_URL_KEY, DEFAULT_URL) ?: DEFAULT_URL
    }

    private fun showUrlDialog() {
        val prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val current = prefs.getString(PREF_URL_KEY, DEFAULT_URL) ?: DEFAULT_URL

        val edit = EditText(this).apply {
            setText(current)
            hint = "https://xxx.streamlit.app या http://192.168.x.x:8501"
            setSingleLine()
        }
        val container = FrameLayout(this).apply {
            setPadding(48, 24, 48, 0)
            addView(edit)
        }

        AlertDialog.Builder(this)
            .setTitle("⚙️ Server URL सेटिंग")
            .setMessage("Streamlit Cloud URL (https://...) या PC का LAN IP (http://192.168.x.x:8501) डालें।")
            .setView(container)
            .setPositiveButton("Save & Load") { _, _ ->
                var u = edit.text.toString().trim()
                if (!u.startsWith("http://") && !u.startsWith("https://")) {
                    u = "http://$u"
                }
                prefs.edit().putString(PREF_URL_KEY, u).apply()
                errorLayout.visibility = View.GONE
                loadingLayout.visibility = View.VISIBLE
                webView.loadUrl(u)
            }
            .setNeutralButton("Default") { _, _ ->
                prefs.edit().putString(PREF_URL_KEY, DEFAULT_URL).apply()
                errorLayout.visibility = View.GONE
                loadingLayout.visibility = View.VISIBLE
                webView.loadUrl(DEFAULT_URL)
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun injectMobileFixes() {
        val js = """
            (function() {
                try {
                    var meta = document.querySelector('meta[name="viewport"]');
                    if (!meta) {
                        meta = document.createElement('meta');
                        meta.name = 'viewport';
                        meta.content = 'width=device-width, initial-scale=1.0, maximum-scale=5.0';
                        document.head.appendChild(meta);
                    }
                    if (window.innerWidth < 768) {
                        var closeBtn = document.querySelector('[data-testid="stSidebarCollapseButton"] button');
                        if (closeBtn && closeBtn.offsetParent !== null) {
                            closeBtn.click();
                        }
                    }
                } catch(e) {}
            })();
        """.trimIndent()
        webView.evaluateJavascript(js, null)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onPause() {
        super.onPause()
        webView.onPause()
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
    }

    override fun onDestroy() {
        webView.destroy()
        super.onDestroy()
    }
}
'''
    # Bug 1 Fix: Kotlin string escape
    main_kt = main_kt.replace("__APP_URL__", _esc_kotlin(APP_URL))
    write(os.path.join(base, "app/src/main/java/com/saraswati/digitalacademy/MainActivity.kt"), main_kt)

    print("\n🎉 SaraswatiMobileApp v5.0 प्रोजेक्ट तैयार है!")
    print(f"📁 Location: {base}")
    print(f"🔗 Embedded Default URL: {APP_URL}")
    print("\n➡️ अगले स्टेप:")
    print("   1. Android Studio खोलें → Open → SaraswatiMobileApp चुनें")
    print("   2. Gradle Sync होने दें")
    print("   3. Build → Build Bundle(s)/APK(s) → Build APK(s)")
    print("   4. फोन में APK install करें")
    print("   5. ऐप के अंदर ⚙️ बटन से Server URL भी बदल सकते हैं")

if __name__ == "__main__":
    build()