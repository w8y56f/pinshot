package dev.stone.pinshot

internal object UpdatePolicy {
    const val INTERVAL = 24 * 60 * 60 * 1000L
    fun due(now: Long, last: Long) = last == 0L || now < last || now - last >= INTERVAL
    fun shouldRequest(now: Long, last: Long, manual: Boolean) = manual || due(now, last)
    fun compatible(minSdk: Int, deviceSdk: Int) = deviceSdk >= minSdk
    fun notify(remote: Long, local: Long, skipped: Long, manual: Boolean) =
        remote > local && (manual || remote != skipped)
}
