package ai.nodemode.formmark

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.hardware.input.InputManager
import android.net.Uri
import android.os.Bundle
import android.provider.DocumentsContract
import android.util.Log
import android.view.InputDevice
import android.view.View
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private lateinit var root: FrameLayout
    private var web: WebView? = null
    private var origin: String? = null
    private var shown = false
    private var loaded = false
    private val incoming = mutableListOf<JSONObject>()
    private val io = Executors.newSingleThreadExecutor()
    private var choosing: ValueCallback<Array<Uri>>? = null
    private var saving: Pair<String, File>? = null
    private var form = ""
    private var platform: ScriptHandler? = null
    private var asking: String? = null

    private val allow = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        asking?.let { done(it, if (granted) "yes" else "") }
        asking = null
    }

    private val devices = object : InputManager.InputDeviceListener {
        override fun onInputDeviceAdded(deviceId: Int) = reform()
        override fun onInputDeviceRemoved(deviceId: Int) = reform()
        override fun onInputDeviceChanged(deviceId: Int) = reform()
    }

    private val chooser = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val callback = choosing ?: return@registerForActivityResult
        choosing = null
        val data = result.data
        val clips = data?.clipData
        val picked = when {
            result.resultCode != RESULT_OK -> null
            clips != null -> Array(clips.itemCount) { clips.getItemAt(it).uri }
            data?.data != null -> arrayOf(data.data!!)
            else -> null
        }
        callback.onReceiveValue(picked)
    }

    private var placing: Pair<String, File>? = null

    private val placer = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { tree ->
        val (token, folder) = placing ?: return@registerForActivityResult
        placing = null
        if (tree == null) {
            done(token, "")
            return@registerForActivityResult
        }
        io.execute {
            val got = Files.copyTree(this, folder, tree)
            val answer = JSONObject().put("files", got.done).put("of", got.of).put("name", got.name).toString()
            runOnUiThread { done(token, answer) }
        }
    }

    private var making: String? = null
    private val granted = mutableSetOf<String>()

    private val maker = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val token = making ?: return@registerForActivityResult
        making = null
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) {
            done(token, "")
            return@registerForActivityResult
        }
        granted.add(uri.toString())
        io.execute {
            val name = Files.displayName(this, uri).orEmpty()
            val answer = JSONObject().put("id", uri.toString()).put("name", name).put("project", Files.projectFor(this, uri.toString(), name)).toString()
            runOnUiThread { done(token, answer) }
        }
    }

    private var opening: Pair<String, Set<String>>? = null

    private val opener = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val (token, endings) = opening ?: return@registerForActivityResult
        opening = null
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) {
            done(token, "")
            return@registerForActivityResult
        }
        granted.add(uri.toString())
        io.execute {
            val answer = brought(uri, Files.bringIn(this, uri, contentResolver.getType(uri), endings)).toString()
            runOnUiThread { done(token, answer) }
        }
    }

    private var openingFolder: String? = null

    private val folderOpener = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { tree ->
        val token = openingFolder ?: return@registerForActivityResult
        openingFolder = null
        if (tree == null) {
            done(token, "")
            return@registerForActivityResult
        }
        io.execute {
            val folder = Files.bringTree(this, tree)
            val answer = if (folder == null) JSONObject().put("error", getString(R.string.folder_failed))
            else JSONObject().put("path", folder.path).put("name", folder.name).put("id", "").put("project", Files.projectFor(this, "", folder.name))
            runOnUiThread { done(token, answer.toString()) }
        }
    }

    private fun brought(uri: Uri, file: File?): JSONObject =
        if (file == null) JSONObject().put("error", getString(R.string.pick_failed))
        else JSONObject().put("path", file.path).put("name", file.name).put("id", uri.toString()).put("project", Files.projectFor(this, uri.toString(), file.name))

    private val saver = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val (token, file) = saving ?: return@registerForActivityResult
        saving = null
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) {
            done(token, "")
            return@registerForActivityResult
        }
        io.execute {
            val ok = Files.copyOut(this, file, uri)
            val label = if (ok) Files.displayName(this, uri) ?: file.name else ""
            runOnUiThread {
                if (!ok) Toast.makeText(this, R.string.save_failed, Toast.LENGTH_LONG).show()
                done(token, label)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            WindowInsetsCompat.CONSUMED
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val view = web
                if (view != null && view.canGoBack()) view.goBack() else moveTaskToBack(true)
            }
        })
        take(intent)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            say(getString(R.string.webview_old))
            return
        }
        val engine = (application as FormmarkApp).engine
        engine.whenReady { result ->
            result.onSuccess { address -> engine.windowScript { kept -> if (!isDestroyed) open(address, kept) } }.onFailure {
                say(if (it is SecretKeyError) it.message.orEmpty() else getString(R.string.engine_failed, it.message ?: it.javaClass.simpleName))
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(intent)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        reform()
    }

    override fun onStart() {
        super.onStart()
        (getSystemService(INPUT_SERVICE) as InputManager).registerInputDeviceListener(devices, null)
        reform()
        web?.onResume()
    }

    override fun onResume() {
        super.onResume()
        web?.evaluateJavascript("window.dispatchEvent(new CustomEvent('form-resume'));", null)
    }

    override fun onStop() {
        (getSystemService(INPUT_SERVICE) as InputManager).unregisterInputDeviceListener(devices)
        web?.onPause()
        super.onStop()
    }

    private fun pointer(): Boolean = InputDevice.getDeviceIds().any { id ->
        InputDevice.getDevice(id)?.let { !it.isVirtual && (it.supportsSource(InputDevice.SOURCE_MOUSE) || it.supportsSource(InputDevice.SOURCE_TOUCHPAD)) } == true
    }

    private fun formFactor(): String {
        val wide = resources.configuration.screenWidthDp
        return when {
            wide >= 1024 && pointer() -> "desktop"
            wide >= 600 -> "tablet"
            else -> "phone"
        }
    }

    private fun platformScript(): String = "window.__FORM_PLATFORM__ = Object.freeze({os: \"android\", form: \"$form\"});"

    private fun reform() {
        val now = formFactor()
        if (now == form) return
        form = now
        val view = web ?: return
        val here = origin ?: return
        platform?.remove()
        platform = WebViewCompat.addDocumentStartJavaScript(view, platformScript(), setOf(here))
        view.evaluateJavascript("${platformScript()}window.dispatchEvent(new CustomEvent('form-platform'));", null)
    }

    override fun onDestroy() {
        web?.let {
            root.removeView(it)
            it.destroy()
        }
        web = null
        if (isFinishing) (application as FormmarkApp).engine.stop()
        super.onDestroy()
    }

    private fun say(text: String) {
        root.removeAllViews()
        root.addView(TextView(this).apply {
            setTextColor(Color.rgb(237, 237, 237))
            textSize = 16f
            setPadding(48, 48, 48, 48)
            this.text = text
        })
    }

    private fun take(intent: Intent?) {
        if (intent == null) return
        val uri: Uri = when (intent.action) {
            Intent.ACTION_VIEW -> intent.data
            Intent.ACTION_SEND -> intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            else -> null
        } ?: return
        val type = intent.type
        intent.action = Intent.ACTION_MAIN
        if (uri.scheme != "content") {
            Toast.makeText(this, R.string.open_failed, Toast.LENGTH_LONG).show()
            return
        }
        io.execute {
            val file = Files.bringIn(this, uri, type ?: contentResolver.getType(uri))
            val item = file?.let { found ->
                brought(uri, found).apply {
                    if (found.extension.equals("svg", ignoreCase = true)) put("svg", runCatching { found.readText() }.getOrDefault(""))
                }
            }
            runOnUiThread {
                when {
                    item == null -> Toast.makeText(this, R.string.open_failed, Toast.LENGTH_LONG).show()
                    loaded -> hand(listOf(item))
                    else -> incoming.add(item)
                }
            }
        }
    }

    private fun hand(items: List<JSONObject>) {
        val list = JSONArray(items).toString()
        web?.evaluateJavascript("(function f(n){if(window.formmarkOpenFiles)window.formmarkOpenFiles($list);else if(n<60)setTimeout(function(){f(n+1)},250)})(0)", null)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun open(address: Engine.Address, kept: String) {
        origin = address.origin
        val view = WebView(this)
        web = view
        view.setBackgroundColor(Color.BLACK)
        view.visibility = View.INVISIBLE
        view.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = true
            setSupportMultipleWindows(false)
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
            textZoom = 100
            mediaPlaybackRequiresUserGesture = true
            userAgentString = "$userAgentString FormMark-Android/${BuildConfig.VERSION_NAME}"
        }
        WebViewCompat.addDocumentStartJavaScript(view, "window.__FORMMARK_TOKEN = ${JSONObject.quote(address.key)};", setOf(address.origin))
        form = formFactor()
        platform = WebViewCompat.addDocumentStartJavaScript(view, platformScript(), setOf(address.origin))
        if (kept.isNotEmpty()) WebViewCompat.addDocumentStartJavaScript(view, kept, setOf(address.origin))
        view.setDownloadListener { _, _, _, mime, _ ->
            Log.w("FormMark", "a download nobody handles: $mime")
            Toast.makeText(this, R.string.download_unhandled, Toast.LENGTH_LONG).show()
        }
        view.addJavascriptInterface(Bridge(), "FormmarkAndroid")
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (ours(request.url)) return false
                runCatching { startActivity(Intent(Intent.ACTION_VIEW, request.url).addCategory(Intent.CATEGORY_BROWSABLE)) }
                return true
            }

            override fun onPageFinished(view: WebView, url: String?) {
                if (!ours(Uri.parse(url ?: ""))) return
                loaded = true
                if (!shown) {
                    shown = true
                    view.visibility = View.VISIBLE
                }
                if (incoming.isNotEmpty()) {
                    hand(incoming.toList())
                    incoming.clear()
                }
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                root.removeView(view)
                view.destroy()
                web = null
                loaded = false
                shown = false
                recreate()
                return true
            }
        }
        view.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                choosing?.onReceiveValue(null)
                choosing = callback
                val types = params.acceptTypes.flatMap { it.split(',') }.map { it.trim() }.filter { it.contains('/') }
                val pick = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).apply {
                    type = types.singleOrNull() ?: "*/*"
                    if (types.size > 1) putExtra(Intent.EXTRA_MIME_TYPES, types.toTypedArray())
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
                }
                return try {
                    chooser.launch(pick)
                    true
                } catch (_: ActivityNotFoundException) {
                    choosing = null
                    false
                }
            }
        }
        root.addView(view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        view.loadUrl(Uri.parse(address.origin).buildUpon().path("/").build().toString())
    }

    private fun ours(uri: Uri): Boolean {
        val here = origin?.let { Uri.parse(it) } ?: return false
        return uri.scheme == "http" && uri.host == here.host && uri.port == here.port
    }

    private fun done(token: String, label: String) {
        web?.evaluateJavascript("window.__formmarkAndroidDone && window.__formmarkAndroidDone(${JSONObject.quote(token)}, ${JSONObject.quote(label)})", null)
    }

    private fun onPage(token: String, path: String, action: (File) -> Unit) {
        runOnUiThread {
            val view = web
            val file = Files.inside(this, path)?.takeIf { it.isFile }
            if (view == null || !ours(Uri.parse(view.url ?: "")) || file == null) {
                done(token, "")
                return@runOnUiThread
            }
            action(file)
        }
    }

    private fun onOurs(token: String, action: () -> Unit) {
        runOnUiThread {
            val view = web
            if (view == null || !ours(Uri.parse(view.url ?: ""))) {
                done(token, "")
                return@runOnUiThread
            }
            action()
        }
    }

    inner class Bridge {
        @JavascriptInterface
        fun save(token: String, path: String, name: String, mime: String) = onPage(token, path) { file ->
            saving?.let { done(it.first, "") }
            saving = token to file
            val ask = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(mime.ifBlank { "application/octet-stream" })
                .putExtra(Intent.EXTRA_TITLE, name)
            try {
                saver.launch(ask)
            } catch (_: ActivityNotFoundException) {
                saving = null
                done(token, "")
            }
        }

        @JavascriptInterface
        fun share(token: String, path: String, name: String, mime: String) = onPage(token, path) { file ->
            val uri = FileProvider.getUriForFile(this@MainActivity, "$packageName.files", file)
            val send = Intent(Intent.ACTION_SEND).setType(mime.ifBlank { "application/octet-stream" })
                .putExtra(Intent.EXTRA_STREAM, uri)
                .putExtra(Intent.EXTRA_TITLE, name)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            runCatching { startActivity(Intent.createChooser(send, getString(R.string.share_title))) }
            done(token, name)
        }

        @JavascriptInterface
        fun saveFolder(token: String, path: String) = onOurs(token) {
            val folder = Files.inside(this@MainActivity, path)?.takeIf { it.isDirectory }
            if (folder == null) {
                done(token, "")
                return@onOurs
            }
            placing?.let { done(it.first, "") }
            placing = token to folder
            try {
                placer.launch(null)
            } catch (_: ActivityNotFoundException) {
                placing = null
                done(token, "")
            }
        }

        @JavascriptInterface
        fun pickSave(token: String, name: String, mime: String) = onOurs(token) {
            making?.let { done(it, "") }
            making = token
            val ask = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(mime.ifBlank { "application/octet-stream" })
                .putExtra(Intent.EXTRA_TITLE, name)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
            try {
                maker.launch(ask)
            } catch (_: ActivityNotFoundException) {
                making = null
                done(token, "")
            }
        }

        @JavascriptInterface
        fun pickOpen(token: String, endings: String) = onOurs(token) {
            opening?.let { done(it.first, "") }
            opening = token to endings.split(',').map { it.trim().lowercase() }.filter { it in Files.PICKED }.toSet()
            val ask = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
            try {
                opener.launch(ask)
            } catch (_: ActivityNotFoundException) {
                opening = null
                done(token, "")
            }
        }

        @JavascriptInterface
        fun pickFolder(token: String) = onOurs(token) {
            openingFolder?.let { done(it, "") }
            openingFolder = token
            try {
                folderOpener.launch(null)
            } catch (_: ActivityNotFoundException) {
                openingFolder = null
                done(token, "")
            }
        }

        @JavascriptInterface
        fun write(token: String, id: String, path: String) = onPage(token, path) { file ->
            val here = this@MainActivity
            val uri = Uri.parse(id)
            val mayWrite = id in granted || contentResolver.persistedUriPermissions.any { it.uri == uri && it.isWritePermission }
            if (uri.scheme != "content" || !mayWrite) {
                done(token, JSONObject().put("lost", true).toString())
                return@onPage
            }
            io.execute {
                val answer = if (Files.copyOut(here, file, uri)) JSONObject().put("name", Files.displayName(here, uri) ?: file.name) else {
                    if (id in granted && Files.stamp(here, uri).endsWith(":0")) runCatching { DocumentsContract.deleteDocument(contentResolver, uri) }
                    JSONObject().put("lost", true)
                }
                runOnUiThread { done(token, answer.toString()) }
            }
        }

        @JavascriptInterface
        fun link(token: String, id: String, project: String) = onOurs(token) {
            io.execute {
                val ok = Files.link(this@MainActivity, project, Uri.parse(id))
                runOnUiThread { done(token, if (ok) "yes" else "") }
            }
        }

        @JavascriptInterface
        fun linked(token: String, project: String) = onOurs(token) {
            done(token, Files.linked(this@MainActivity, project)?.toString().orEmpty())
        }

        @JavascriptInterface
        fun fresh(token: String, project: String) = onOurs(token) {
            val here = this@MainActivity
            val kept = Files.linked(here, project)
            if (kept == null) {
                done(token, "")
                return@onOurs
            }
            io.execute {
                val uri = Uri.parse(kept.optString("id"))
                val now = Files.stamp(here, uri)
                val file = if (now.isEmpty() || now == kept.optString("stamp")) null else Files.bringIn(here, uri, null, setOf("fmark"))
                val answer = if (file == null) "" else JSONObject().put("path", file.path).put("name", file.name).put("id", uri.toString()).put("project", project).toString()
                runOnUiThread { done(token, answer) }
            }
        }

        @JavascriptInterface
        fun outbox(token: String) = onOurs(token) {
            done(token, Files.outbox(this@MainActivity).path)
        }

        @JavascriptInterface
        fun home(token: String) = onOurs(token) {
            done(token, Files.home(this@MainActivity).path)
        }

        @JavascriptInterface
        fun termuxProbe(token: String) = onOurs(token) {
            Termux.probe(this@MainActivity) { state -> done(token, state.json()) }
        }

        @JavascriptInterface
        fun termuxAllow(token: String) = onOurs(token) {
            asking?.let { done(it, "") }
            asking = token
            allow.launch(Termux.PERMISSION)
        }

        @JavascriptInterface
        fun termuxStart(token: String, id: String) = onOurs(token) {
            done(token, if (Termux.start(this@MainActivity, id)) "ok" else "")
        }
    }
}
