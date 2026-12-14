package dev.stone.pinshot

import android.app.Activity
import android.app.Application
import android.os.Bundle
import androidx.appcompat.app.AppCompatActivity

class PinShotApplication : Application(), Application.ActivityLifecycleCallbacks {
    internal var updates: UpdateUi? = null
    override fun onCreate() { super.onCreate(); registerActivityLifecycleCallbacks(this) }
    override fun onActivityResumed(activity: Activity) {
        if (activity is AppCompatActivity) {
            updates?.pause()
            updates = UpdateUi(activity).also { it.resume() }
        }
    }
    override fun onActivityPaused(activity: Activity) { updates?.pause(); updates = null }
    override fun onActivityCreated(activity: Activity, state: Bundle?) = Unit
    override fun onActivityStarted(activity: Activity) = Unit
    override fun onActivityStopped(activity: Activity) = Unit
    override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) = Unit
    override fun onActivityDestroyed(activity: Activity) = Unit
}
