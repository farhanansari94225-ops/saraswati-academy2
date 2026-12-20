package com.saraswati.digitalacademy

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

    private val DEFAULT_URL = "https://your-app.streamlit.app"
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
