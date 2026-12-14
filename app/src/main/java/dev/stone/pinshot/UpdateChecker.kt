package dev.stone.pinshot

import android.content.Context
import org.json.JSONObject
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import java.util.concurrent.Executors

/** Process-scoped request; only application context is retained. UI polls while resumed. */
internal object UpdateChecker {
    data class Release(val code: Long, val name: String, val minSdk: Int, val notes: String, val page: String)
    data class Result(val release: Release? = null, val error: String? = null)
    private val executor = Executors.newSingleThreadExecutor()
    @Volatile var running = false
        private set
    @Volatile var result: Result? = null
        private set
    @Volatile var manual = false
        private set
    private fun prefs(context: Context) = context.getSharedPreferences("updates", Context.MODE_PRIVATE)
    fun skip(context: Context, code: Long) { prefs(context).edit().putLong("skipped", code).apply() }
    fun skipped(context: Context) = prefs(context).getLong("skipped", -1)
    @Synchronized fun start(context: Context, requested: Boolean): Boolean {
        if (running) { if (requested) manual = true; return true }
        val p = prefs(context.applicationContext)
        val now = System.currentTimeMillis()
        if (!UpdatePolicy.shouldRequest(now, p.getLong("last", 0), requested)) return false
        // Persist at request start, including failed requests.
        p.edit().putLong("last", now).commit()
        result = null
        manual = requested
        running = true
        executor.execute {
            result = try { Result(fetch()) } catch (e: Exception) {
                Result(error = when (e) {
                    is java.net.SocketTimeoutException -> "请求超时，请重试"
                    is java.net.UnknownHostException -> "无法连接 GitHub，请检查网络"
                    is java.io.IOException -> e.message ?: "网络连接失败"
                    else -> "更新元数据无效或安装包未就绪"
                })
            }
            running = false
        }
        return true
    }
    @Synchronized fun consume(): Pair<Result, Boolean>? {
        if (running) return null
        val value = result ?: return null
        result = null
        return value to manual
    }
    private fun read(url: String, limit: Int): String {
        require(URL(url).protocol == "https")
        var current = url
        repeat(6) {
            val c = URL(current).openConnection() as HttpsURLConnection
            try {
                c.connectTimeout = 10000; c.readTimeout = 10000
                c.instanceFollowRedirects = false
                c.setRequestProperty("User-Agent", "PinShot")
                c.setRequestProperty("Accept", "application/vnd.github+json")
                when (c.responseCode) {
                    301, 302, 303, 307, 308 -> {
                        current = URL(URL(current), c.getHeaderField("Location")).toString()
                        require(URL(current).protocol == "https")
                    }
                    200 -> return c.inputStream.use {
                        val buffer = java.io.ByteArrayOutputStream()
                        val block = ByteArray(4096)
                        while (buffer.size() <= limit) {
                            val count = it.read(block, 0, minOf(block.size, limit + 1 - buffer.size()))
                            if (count < 0) break
                            buffer.write(block, 0, count)
                        }
                        val bytes = buffer.toByteArray()
                        require(bytes.size <= limit)
                        bytes.toString(Charsets.UTF_8)
                    }
                    404 -> throw java.io.IOException("暂无正式 Release 或更新附件不存在")
                    403, 429 -> throw java.io.IOException("GitHub 请求受限，请稍后重试")
                    else -> throw java.io.IOException("GitHub 请求失败（HTTP ${c.responseCode}）")
                }
            } finally { c.disconnect() }
        }
        throw java.io.IOException("GitHub 重定向次数过多")
    }
    private fun fetch(): Release = parse(read("https://api.github.com/repos/${BuildConfig.UPDATE_REPOSITORY}/releases/latest", 1024 * 1024)) { read(it, 16384) }

    internal fun parse(json: String, metadataReader: (String) -> String): Release {
        val r = JSONObject(json)
        require(!r.getBoolean("draft") && !r.getBoolean("prerelease"))
        val assets = r.getJSONArray("assets")
        val list = (0 until assets.length()).map { assets.getJSONObject(it) }
        val metadata = list.singleOrNull { it.getString("name") == "update.json" }
            ?: throw java.io.IOException("Release 缺少 update.json，发布者尚未准备更新信息")
        val m = JSONObject(metadataReader(metadata.getString("browser_download_url")))
        require(m.get("versionCode") is Int || m.get("versionCode") is Long)
        require(m.get("minSdk") is Int)
        val code = m.getLong("versionCode"); val name = m.getString("versionName")
        val sdk = m.getInt("minSdk"); val apk = m.getString("apkName")
        require(code in 1..2100000000 && name.isNotBlank() && sdk > 0)
        require(m.getString("sha256").matches(Regex("[a-f0-9]{64}")))
        require(m.getString("commit").matches(Regex("[a-f0-9]{40}")))
        val asset = list.singleOrNull { it.getString("name") == apk && apk.endsWith(".apk") }
            ?: throw java.io.IOException("更新安装包尚未就绪")
        require(asset.getString("state") == "uploaded" && asset.getLong("size") > 0)
        require(URL(asset.getString("browser_download_url")).protocol == "https")
        val digest = asset.optString("digest")
        require(digest.isEmpty() || digest == "null" || digest == "sha256:${m.getString("sha256")}")
        val page = r.getString("html_url")
        require(page.startsWith("https://github.com/${BuildConfig.UPDATE_REPOSITORY}/releases/"))
        return Release(code, name, sdk, r.optString("body"), page)
    }
}
