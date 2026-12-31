package com.contentstudio.app.runtime.media

import android.net.Uri
import org.json.JSONObject

/**
 * Adapts the persisted CS Studio composition schema to the bounded Media3 model.
 *
 * Asset bytes must first be staged through the authenticated Studio asset API.
 * Only app-owned file:// or content:// URIs are accepted here; protected bridge
 * download URLs are deliberately never handed to Media3's unauthenticated source.
 */
object Media3StudioCompositionMapper {
    data class Result(
        val plan: Media3CompositionPlan?,
        val reasons: List<String>,
    ) {
        val supported: Boolean get() = plan != null && reasons.isEmpty()
    }

    fun map(
        composition: JSONObject,
        assets: List<JSONObject>,
        stagedAssetUris: Map<String, String>,
    ): Result {
        val reasons = mutableListOf<String>()
        val data = composition.optJSONObject("data") ?: composition
        val tracksJson = data.optJSONArray("tracks")
        if (tracksJson == null) return Result(null, listOf("Composition tidak memiliki daftar tracks."))

        val knownAssets = assets.mapNotNull { asset ->
            asset.optString("id").takeIf { it.isNotBlank() }
        }.toSet()
        val tracks = mutableListOf<Media3TrackPlan>()

        for (trackIndex in 0 until tracksJson.length()) {
            val track = tracksJson.optJSONObject(trackIndex) ?: continue
            val trackId = track.optString("id").ifBlank { "track-$trackIndex" }
            val trackType = track.optString("track_type").lowercase()
            val kind = when (trackType) {
                "video" -> Media3TrackKind.VIDEO
                "audio" -> Media3TrackKind.AUDIO
                else -> {
                    reasons += "Track $trackId bertipe '$trackType' perlu renderer CS."
                    continue
                }
            }
            val clipsJson = track.optJSONArray("clips")
            if (clipsJson == null) {
                reasons += "Track $trackId tidak memiliki daftar clips."
                continue
            }
            val clips = mutableListOf<Media3ClipPlan>()
            for (clipIndex in 0 until clipsJson.length()) {
                val clip = clipsJson.optJSONObject(clipIndex) ?: continue
                val clipId = clip.optString("id").ifBlank { "$trackId-clip-$clipIndex" }
                val assetId = clip.optString("asset_id")
                if (assetId.isBlank() || assetId !in knownAssets) {
                    reasons += "Clip $clipId merujuk aset Studio yang tidak ditemukan."
                    continue
                }
                val uri = stagedAssetUris[assetId].orEmpty()
                val parsedUri = runCatching { Uri.parse(uri) }.getOrNull()
                if (parsedUri == null || parsedUri.scheme !in setOf("file", "content")) {
                    reasons += "Aset $assetId belum tersedia sebagai URI lokal terautentikasi."
                    continue
                }
                val clipKind = when (clip.optString("clip_type").lowercase()) {
                    "video" -> Media3ClipKind.VIDEO
                    "audio" -> Media3ClipKind.AUDIO
                    "image" -> Media3ClipKind.IMAGE
                    else -> {
                        reasons += "Clip $clipId bukan media video/audio/image yang didukung."
                        continue
                    }
                }
                clips += Media3ClipPlan(
                    id = clipId,
                    uri = uri,
                    kind = clipKind,
                    timelineStartMs = clip.optLong("start_ms", 0L),
                    sourceStartMs = clip.optLong("source_start_ms", 0L),
                    durationMs = clip.optLong("duration_ms", 0L),
                )
            }
            tracks += Media3TrackPlan(
                id = trackId,
                kind = kind,
                clips = clips,
                muted = track.optBoolean("muted", false),
            )
        }

        if (reasons.isNotEmpty()) return Result(null, reasons.distinct())
        val plan = Media3CompositionPlan(
            tracks = tracks,
            hasCrossfades = data.optBoolean("has_crossfades", false),
            hasTextOrGraphicsOverlays = false,
        )
        val support = Media3TimelineMapper.assess(plan)
        val allReasons = (support.exportReasons + support.previewReasons).distinct()
        return if (allReasons.isEmpty()) Result(plan, emptyList())
        else Result(null, allReasons)
    }
}
