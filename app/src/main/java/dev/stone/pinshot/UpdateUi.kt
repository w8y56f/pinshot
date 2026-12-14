package dev.stone.pinshot

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity

internal class UpdateUi(private val activity: AppCompatActivity) {
    private var resumed = true
    fun resume() { resumed = true; check(false) }
    fun pause() {
        resumed = false
        updateHandler.removeCallbacks(updatePoll)
        updateDialog?.dismiss()
        updateDialog = null
    }
    private val updateHandler = Handler(Looper.getMainLooper())
    private var updateDialog: AlertDialog? = null
    private val updatePoll = object : Runnable {
        override fun run() {
            if (!resumed || activity.isFinishing || activity.isDestroyed) return
            if (UpdateChecker.running) {
                updateHandler.postDelayed(this, 250)
                return
            }
            val (result, manual) = UpdateChecker.consume() ?: return
            updateDialog?.dismiss()
            updateDialog = null
            val release = result.release
            if (result.error != null || (release != null && !UpdatePolicy.compatible(release.minSdk, Build.VERSION.SDK_INT))) {
                if (manual) updateDialog = AlertDialog.Builder(activity)
                    .setTitle("检查更新失败")
                    .setMessage(result.error ?: "新构建需要 Android API ${release?.minSdk} 或更高版本")
                    .setPositiveButton("重试") { _, _ -> check(true) }
                    .setNegativeButton("关闭", null).show()
            } else if (release != null && UpdatePolicy.notify(release.code, BuildConfig.VERSION_CODE.toLong(), UpdateChecker.skipped(activity), manual)) {
                val repair = if (release.name == BuildConfig.VERSION_NAME) "（修复构建）" else ""
                updateDialog = AlertDialog.Builder(activity).setTitle("发现更新")
                    .setMessage("${release.name}$repair / 构建 ${release.code}\n\n${release.notes}")
                    .setNegativeButton("稍后", null)
                    .setNeutralButton("跳过此构建") { _, _ -> UpdateChecker.skip(activity, release.code) }
                    .setPositiveButton("前往下载") { _, _ ->
                        try { activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(release.page))) }
                        catch (_: android.content.ActivityNotFoundException) { Toast.makeText(activity, "没有可打开网页的浏览器", Toast.LENGTH_SHORT).show() }
                    }.show()
            } else if (manual) {
                updateDialog = AlertDialog.Builder(activity).setTitle("检查更新")
                    .setMessage("已是最新版本").setPositiveButton("关闭", null).show()
            }
        }
    }

    fun check(manual: Boolean) {
        if (UpdateChecker.start(activity.applicationContext, manual)) {
            if (manual) {
                updateDialog?.dismiss()
                updateDialog = AlertDialog.Builder(activity).setTitle("检查更新")
                    .setMessage("正在检查…").setNegativeButton("关闭", null).show()
            }
            updateHandler.removeCallbacks(updatePoll)
            updateHandler.post(updatePoll)
        } else if (UpdateChecker.result != null) {
            updateHandler.post(updatePoll)
        }
    }

}
