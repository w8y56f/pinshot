package dev.stone.pinshot

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class UpdateMetadataTest {
    private fun metadata() = JSONObject().put("versionCode", 6).put("versionName", "1.5.1")
        .put("minSdk", 30).put("apkName", "pinshot-1.5.1-6.apk")
        .put("sha256", "a".repeat(64)).put("commit", "b".repeat(40))
    private fun release() = JSONObject("""{"draft":false,"prerelease":false,"body":"Fixes", "html_url":"https://github.com/${BuildConfig.UPDATE_REPOSITORY}/releases/1.5.1", "assets":[{"name":"update.json","browser_download_url":"https://github.com/metadata"},{"name":"pinshot-1.5.1-6.apk","state":"uploaded","size":10,"browser_download_url":"https://github.com/apk"}]}""")
    @Test fun sameVersionRepairIsParsed() {
        val result = UpdateChecker.parse(release().toString()) { metadata().toString() }
        assertEquals(6L, result.code)
        assertEquals("1.5.1", result.name)
        assertEquals("Fixes", result.notes)
    }
    @Test fun malformedMetadataAndUnreadyAssetsAreRejected() {
        fun rejects(r: JSONObject = release(), m: JSONObject = metadata()) {
            assertThrows(Exception::class.java) { UpdateChecker.parse(r.toString()) { m.toString() } }
        }
        rejects(m = metadata().put("versionCode", -1))
        rejects(m = metadata().put("sha256", "bad"))
        rejects(m = metadata().put("commit", "short"))
        rejects(m = metadata().put("apkName", "missing.apk"))
        rejects(m = metadata().put("minSdk", 0))
        rejects(r = release().put("draft", true))
        rejects(r = release().put("prerelease", true))
        rejects(r = release().apply { getJSONArray("assets").getJSONObject(1).put("state", "new") })
        rejects(r = release().apply { getJSONArray("assets").getJSONObject(1).put("digest", "sha256:bad") })
        rejects(r = release().apply { getJSONArray("assets").remove(0) })
        assertThrows(Exception::class.java) { UpdateChecker.parse("invalid") { "{}" } }
    }
    @Test fun transportFailuresPropagateAndSdkIsChecked() {
        for (error in listOf(java.net.SocketTimeoutException(), java.net.UnknownHostException(), java.io.IOException("HTTP 429"))) {
            assertThrows(error.javaClass) { UpdateChecker.parse(release().toString()) { throw error } }
        }
        assertTrue(UpdatePolicy.compatible(30, 30))
        assertFalse(UpdatePolicy.compatible(31, 30))
    }
}
