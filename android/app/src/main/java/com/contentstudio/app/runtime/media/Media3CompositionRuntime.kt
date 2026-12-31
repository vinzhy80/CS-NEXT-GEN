package com.contentstudio.app.runtime.media

import android.content.Context
import android.os.Looper
import androidx.media3.common.util.Size
import android.view.Surface
import androidx.media3.common.Player
import androidx.media3.common.util.ExperimentalApi
import androidx.media3.common.util.UnstableApi
import androidx.media3.transformer.CompositionPlayer
import androidx.media3.transformer.ProgressHolder
import androidx.media3.transformer.Transformer
import java.io.File

/**
 * Owns Media3 preview/export objects on the Android main thread.
 * CS remains responsible for durable composition and export-job state.
 */
@OptIn(ExperimentalApi::class, UnstableApi::class)
class Media3CompositionRuntime(context: Context) : AutoCloseable {
    val player: CompositionPlayer
    private val transformer: Transformer

    init {
        checkMainThread()
        val appContext = context.applicationContext
        player = CompositionPlayer.Builder(appContext).build()
        transformer = Transformer.Builder(appContext).build()
    }

    fun preparePreview(plan: Media3CompositionPlan) {
        checkMainThread()
        val report = Media3TimelineMapper.assess(plan)
        require(report.previewSupported) { report.previewReasons.joinToString("; ") }
        player.setComposition(Media3TimelineMapper.buildComposition(plan))
        player.prepare()
    }

    fun attachSurface(surface: Surface, width: Int, height: Int) {
        checkMainThread()
        require(width > 0 && height > 0) { "Surface dimensions must be positive." }
        player.setVideoSurface(surface, Size(width, height))
    }

    fun detachSurface() {
        checkMainThread()
        player.clearVideoSurface()
    }

    fun startExport(
        plan: Media3CompositionPlan,
        outputFile: File,
        listener: Transformer.Listener,
    ) {
        checkMainThread()
        val report = Media3TimelineMapper.assess(plan)
        require(report.exportSupported) { report.exportReasons.joinToString("; ") }
        require(outputFile.parentFile?.isDirectory == true) { "Export directory must already exist." }
        require(!outputFile.exists()) { "Refusing to overwrite an existing export file." }
        transformer.addListener(listener)
        transformer.start(Media3TimelineMapper.buildComposition(plan), outputFile.absolutePath)
    }

    fun removeExportListener(listener: Transformer.Listener) {
        checkMainThread()
        transformer.removeListener(listener)
    }

    fun exportProgress(holder: ProgressHolder): Int {
        checkMainThread()
        return transformer.getProgress(holder)
    }

    fun cancelExport() {
        checkMainThread()
        transformer.cancel()
    }

    fun addPlayerListener(listener: Player.Listener) {
        checkMainThread()
        player.addListener(listener)
    }

    fun removePlayerListener(listener: Player.Listener) {
        checkMainThread()
        player.removeListener(listener)
    }

    override fun close() {
        checkMainThread()
        transformer.removeAllListeners()
        player.release()
    }

    private fun checkMainThread() {
        check(Looper.myLooper() == Looper.getMainLooper()) {
            "Media3CompositionRuntime must be accessed from the Android main thread."
        }
    }
}
