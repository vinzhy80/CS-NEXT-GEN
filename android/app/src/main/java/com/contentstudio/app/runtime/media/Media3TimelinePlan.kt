package com.contentstudio.app.runtime.media

import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.EditedMediaItemSequence
import androidx.media3.common.util.UnstableApi

enum class Media3TrackKind { VIDEO, AUDIO }
enum class Media3ClipKind { VIDEO, AUDIO, IMAGE }

data class Media3ClipPlan(
    val id: String,
    val uri: String,
    val kind: Media3ClipKind,
    val timelineStartMs: Long,
    val sourceStartMs: Long,
    val durationMs: Long,
)

data class Media3TrackPlan(
    val id: String,
    val kind: Media3TrackKind,
    val clips: List<Media3ClipPlan>,
    val muted: Boolean = false,
)

data class Media3CompositionPlan(
    val tracks: List<Media3TrackPlan>,
    val hasCrossfades: Boolean = false,
    val hasTextOrGraphicsOverlays: Boolean = false,
)

data class Media3SupportReport(
    val exportSupported: Boolean,
    val previewSupported: Boolean,
    val exportReasons: List<String>,
    val previewReasons: List<String>,
)

/**
 * Maps a deliberately bounded subset of the CS timeline to Media3.
 *
 * The CS composition remains the source of truth. This adapter never creates
 * or exposes a separate user-facing project/session model.
 */
@UnstableApi
object Media3TimelineMapper {
    fun assess(plan: Media3CompositionPlan): Media3SupportReport {
        val exportReasons = mutableListOf<String>()
        val previewReasons = mutableListOf<String>()
        val activeTracks = plan.tracks.filterNot { it.muted }
        val videoTracks = activeTracks.filter { it.kind == Media3TrackKind.VIDEO }
        val audioTracks = activeTracks.filter { it.kind == Media3TrackKind.AUDIO }

        if (activeTracks.isEmpty()) exportReasons += "No active media tracks."

        activeTracks.forEach { track ->
            if (track.clips.isEmpty()) {
                exportReasons += "Track ${track.id} has no clips."
                return@forEach
            }
            var cursorMs = 0L
            track.clips.sortedBy { it.timelineStartMs }.forEach { clip ->
                if (clip.uri.isBlank()) exportReasons += "Clip ${clip.id} has no media URI."
                if (clip.timelineStartMs < 0 || clip.sourceStartMs < 0 || clip.durationMs <= 0) {
                    exportReasons += "Clip ${clip.id} has invalid timing."
                }
                if (clip.timelineStartMs < cursorMs) {
                    exportReasons += "Track ${track.id} contains overlapping clips; split them into separate sequences."
                }
                val kindMatches = when (track.kind) {
                    Media3TrackKind.VIDEO -> clip.kind == Media3ClipKind.VIDEO || clip.kind == Media3ClipKind.IMAGE
                    Media3TrackKind.AUDIO -> clip.kind == Media3ClipKind.AUDIO
                }
                if (!kindMatches) exportReasons += "Clip ${clip.id} media type does not match track ${track.id}."
                cursorMs = maxOf(cursorMs, clip.timelineStartMs + clip.durationMs)
            }
        }

        if (plan.hasCrossfades) exportReasons += "Crossfades require the CS backend renderer."
        if (plan.hasTextOrGraphicsOverlays) exportReasons += "Text/graphics overlays are not supported by this adapter."

        if (videoTracks.size > 1) previewReasons += "CompositionPlayer preview currently supports one video sequence."
        if (audioTracks.size > 1) previewReasons += "CompositionPlayer preview currently supports one audio sequence."
        if (videoTracks.isEmpty()) previewReasons += "CompositionPlayer preview requires a video sequence."
        if (exportReasons.isNotEmpty()) previewReasons += exportReasons

        return Media3SupportReport(
            exportSupported = exportReasons.isEmpty(),
            previewSupported = exportReasons.isEmpty() && previewReasons.isEmpty(),
            exportReasons = exportReasons.distinct(),
            previewReasons = previewReasons.distinct(),
        )
    }

    fun buildComposition(plan: Media3CompositionPlan): Composition {
        val report = assess(plan)
        require(report.exportSupported) { report.exportReasons.joinToString("; ") }
        val sequences = plan.tracks
            .filterNot { it.muted }
            .map(::buildSequence)
        require(sequences.isNotEmpty()) { "No active Media3 sequences." }
        return Composition.Builder(sequences).build()
    }

    private fun buildSequence(track: Media3TrackPlan): EditedMediaItemSequence {
        val trackType = when (track.kind) {
            Media3TrackKind.VIDEO -> C.TRACK_TYPE_VIDEO
            Media3TrackKind.AUDIO -> C.TRACK_TYPE_AUDIO
        }
        val builder = EditedMediaItemSequence.Builder(setOf(trackType))
        var cursorMs = 0L

        track.clips.sortedBy { it.timelineStartMs }.forEach { clip ->
            if (clip.timelineStartMs > cursorMs) {
                builder.addGap((clip.timelineStartMs - cursorMs) * 1_000L)
            }

            val mediaItemBuilder = MediaItem.Builder().setUri(clip.uri)
            val itemDurationUs = when (clip.kind) {
                Media3ClipKind.IMAGE -> {
                    mediaItemBuilder.setImageDurationMs(clip.durationMs)
                    clip.durationMs * 1_000L
                }
                Media3ClipKind.VIDEO, Media3ClipKind.AUDIO -> {
                    val sourceEndMs = clip.sourceStartMs + clip.durationMs
                    mediaItemBuilder.setClippingConfiguration(
                        MediaItem.ClippingConfiguration.Builder()
                            .setStartPositionMs(clip.sourceStartMs)
                            .setEndPositionMs(sourceEndMs)
                            .build(),
                    )
                    clip.durationMs * 1_000L
                }
            }

            val editedItem = EditedMediaItem.Builder(mediaItemBuilder.build())
                .setDurationUs(itemDurationUs)
                .build()
            builder.addItem(editedItem)
            cursorMs = clip.timelineStartMs + clip.durationMs
        }
        return builder.build()
    }
}
