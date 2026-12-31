package com.contentstudio.app.runtime.media

import java.net.URI
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import org.json.JSONObject

/**
 * Adapts the persisted CS Studio composition schema to the bounded Media3 model.
 *
 * Asset URIs must be app-owned file/content URIs or authenticated loopback Studio
 * download URLs. The latter are accepted only with the bridge access_token query
 * and the exact per-session asset download route.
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
                // java.net.URI is deliberately used here: android.net.Uri is a framework
                // stub in local JVM tests and throws "Method not mocked" outside a device.
                val parsedUri = runCatching { URI(uri) }.getOrNull()
                val localUri = parsedUri?.scheme?.lowercase() in setOf("file", "content")
                val queryParameters = parsedUri?.rawQuery.orEmpty()
                    .split('&')
                    .filter { it.isNotBlank() }
                    .mapNotNull { part ->
                        val separator = part.indexOf('=')
                        if (separator < 0) null else runCatching {
                            URLDecoder.decode(part.substring(0, separator), StandardCharsets.UTF_8.name()) to
                                URLDecoder.decode(part.substring(separator + 1), StandardCharsets.UTF_8.name())
                        }.getOrNull()
                    }
                    .groupBy({ it.first }, { it.second })
                fun hasSingleNonBlankQueryValue(name: String): Boolean =
                    queryParameters[name]?.singleOrNull()?.isNotBlank() == true
                val authenticatedStudioUri = parsedUri?.let { parsed ->
                    parsed.scheme.equals("http", ignoreCase = true) &&
                        parsed.host == "127.0.0.1" &&
                        parsed.port == 18950 &&
                        parsed.rawUserInfo == null &&
                        parsed.path == "/v1/studio/media/download" &&
                        parsed.rawFragment == null &&
                        hasSingleNonBlankQueryValue("studio_id") &&
                        hasSingleNonBlankQueryValue("asset_id") &&
                        hasSingleNonBlankQueryValue("access_token")
                } == true
                if (!localUri && !authenticatedStudioUri) {
                    reasons += "Aset $assetId belum tersedia melalui URI lokal atau endpoint Studio terautentikasi."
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
                val durationMs = clip.optLong("duration_ms", 0L)
                val sourceStartMs = clip.optLong("source_in_ms", clip.optLong("source_start_ms", 0L))
                val sourceOutMs = if (clip.has("source_out_ms") && !clip.isNull("source_out_ms")) {
                    clip.optLong("source_out_ms", -1L)
                } else {
                    -1L
                }
                if (sourceOutMs >= 0L && sourceOutMs - sourceStartMs != durationMs) {
                    reasons += "Clip $clipId memiliki rentang sumber yang tidak dapat dipetakan tanpa perubahan kecepatan."
                    continue
                }
                val properties = clip.optJSONObject("properties") ?: JSONObject()
                val hasUnsupportedProperties =
                    (properties.has("x") && properties.optDouble("x", 0.5) != 0.5) ||
                    (properties.has("y") && properties.optDouble("y", 0.5) != 0.5) ||
                    (properties.has("scale") && properties.optDouble("scale", 1.0) != 1.0) ||
                    (properties.has("opacity") && properties.optDouble("opacity", 1.0) != 1.0) ||
                    (properties.has("gain_db") && properties.optDouble("gain_db", 0.0) != 0.0) ||
                    properties.optLong("fade_in_ms", 0L) > 0L ||
                    properties.optLong("fade_out_ms", 0L) > 0L
                if (hasUnsupportedProperties || (clip.optJSONArray("keyframes")?.length() ?: 0) > 0) {
                    reasons += "Clip $clipId memiliki properti, keyframe, gain, atau fade yang memerlukan renderer CS."
                    continue
                }
                if (clip.optJSONObject("transition_in") != null || clip.optJSONObject("transition_out") != null) {
                    reasons += "Clip $clipId memiliki transisi yang memerlukan renderer CS."
                    continue
                }
                clips += Media3ClipPlan(
                    id = clipId,
                    uri = uri,
                    kind = clipKind,
                    timelineStartMs = clip.optLong("start_ms", 0L),
                    sourceStartMs = sourceStartMs,
                    durationMs = durationMs,
                )
            }
            tracks += Media3TrackPlan(
                id = trackId,
                kind = kind,
                clips = clips,
                muted = track.optBoolean("muted", false) || !track.optBoolean("enabled", true),
            )
        }

        if (reasons.isNotEmpty()) return Result(null, reasons.distinct())
        val plan = Media3CompositionPlan(
            tracks = tracks,
            hasCrossfades = data.optBoolean("has_crossfades", false) ||
                data.optJSONObject("ducking")?.optBoolean("enabled", false) == true,
            hasTextOrGraphicsOverlays = false,
        )
        val support = Media3TimelineMapper.assess(plan)
        val allReasons = (support.exportReasons + support.previewReasons).distinct()
        return if (allReasons.isEmpty()) Result(plan, emptyList())
        else Result(null, allReasons)
    }
}
