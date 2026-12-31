package com.contentstudio.app.runtime.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class Media3TimelineMapperTest {
    private fun clip(
        id: String,
        kind: Media3ClipKind,
        start: Long,
        duration: Long,
        sourceStart: Long = 0,
    ) = Media3ClipPlan(
        id = id,
        uri = "file:///data/user/0/com.contentstudio.app/files/$id.mp4",
        kind = kind,
        timelineStartMs = start,
        sourceStartMs = sourceStart,
        durationMs = duration,
    )

    @Test
    fun oneVideoAndOneAudioTrackAreSupportedForPreviewAndExport() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan("video", Media3TrackKind.VIDEO, listOf(clip("v1", Media3ClipKind.VIDEO, 0, 5_000))),
                    Media3TrackPlan("audio", Media3TrackKind.AUDIO, listOf(clip("a1", Media3ClipKind.AUDIO, 0, 4_000))),
                ),
            ),
        )

        assertTrue(report.exportSupported)
        assertTrue(report.previewSupported)
        assertTrue(report.exportReasons.isEmpty())
        assertTrue(report.previewReasons.isEmpty())
    }

    @Test
    fun multipleVideoTracksCanExportButCannotUseCompositionPlayerPreview() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan("base", Media3TrackKind.VIDEO, listOf(clip("v1", Media3ClipKind.VIDEO, 0, 5_000))),
                    Media3TrackPlan("overlay", Media3TrackKind.VIDEO, listOf(clip("v2", Media3ClipKind.VIDEO, 0, 2_000))),
                ),
            ),
        )

        assertTrue(report.exportSupported)
        assertFalse(report.previewSupported)
        assertTrue(report.previewReasons.any { it.contains("one video sequence") })
    }

    @Test
    fun gapsFallBackToBackendRendererForAudioAndVideoTracks() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan("video", Media3TrackKind.VIDEO, listOf(clip("v1", Media3ClipKind.VIDEO, 1_000, 5_000))),
                    Media3TrackPlan("audio", Media3TrackKind.AUDIO, listOf(clip("a1", Media3ClipKind.AUDIO, 0, 2_000))),
                ),
            ),
        )
        assertFalse(report.exportSupported)
        assertTrue(report.exportReasons.any { it.contains("Track gaps") })
    }

    @Test
    fun overlappingClipsWithinOneTrackAreRejected() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan(
                        "video",
                        Media3TrackKind.VIDEO,
                        listOf(
                            clip("v1", Media3ClipKind.VIDEO, 0, 4_000),
                            clip("v2", Media3ClipKind.VIDEO, 3_000, 2_000),
                        ),
                    ),
                ),
            ),
        )

        assertFalse(report.exportSupported)
        assertTrue(report.exportReasons.any { it.contains("overlapping clips") })
    }

    @Test
    fun crossfadesAndTextGraphicsUseBackendFallback() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan("video", Media3TrackKind.VIDEO, listOf(clip("v1", Media3ClipKind.VIDEO, 0, 5_000))),
                ),
                hasCrossfades = true,
                hasTextOrGraphicsOverlays = true,
            ),
        )

        assertFalse(report.exportSupported)
        assertTrue(report.exportReasons.any { it.contains("Crossfades") })
        assertTrue(report.exportReasons.any { it.contains("Text/graphics") })
    }

    @Test
    fun imageClipsAreAllowedOnVideoTracks() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan("visuals", Media3TrackKind.VIDEO, listOf(clip("image1", Media3ClipKind.IMAGE, 0, 2_500))),
                ),
            ),
        )

        assertTrue(report.exportSupported)
        assertTrue(report.previewSupported)
    }

    @Test
    fun invalidDurationAndUriAreRejected() {
        val report = Media3TimelineMapper.assess(
            Media3CompositionPlan(
                tracks = listOf(
                    Media3TrackPlan(
                        "video",
                        Media3TrackKind.VIDEO,
                        listOf(clip("bad", Media3ClipKind.VIDEO, 0, 0).copy(uri = "")),
                    ),
                ),
            ),
        )

        assertFalse(report.exportSupported)
        assertTrue(report.exportReasons.any { it.contains("no media URI") })
        assertTrue(report.exportReasons.any { it.contains("invalid timing") })
    }
}


class Media3StudioCompositionMapperTest {
    @Test
    fun mapsPersistedStudioVideoAndAudioTracksUsingStagedAssetUris() {
        val assets = listOf(
            org.json.JSONObject().put("id", "video-asset"),
            org.json.JSONObject().put("id", "audio-asset"),
        )
        val composition = org.json.JSONObject().put("data", org.json.JSONObject().put(
            "tracks", org.json.JSONArray()
                .put(org.json.JSONObject()
                    .put("id", "visual").put("track_type", "video")
                    .put("clips", org.json.JSONArray().put(org.json.JSONObject()
                        .put("id", "clip-v").put("clip_type", "video")
                        .put("asset_id", "video-asset").put("start_ms", 0)
                        .put("source_in_ms", 250).put("source_out_ms", org.json.JSONObject.NULL).put("duration_ms", 4_000))))
                .put(org.json.JSONObject()
                    .put("id", "sound").put("track_type", "audio")
                    .put("clips", org.json.JSONArray().put(org.json.JSONObject()
                        .put("id", "clip-a").put("clip_type", "audio")
                        .put("asset_id", "audio-asset").put("start_ms", 0)
                        .put("source_out_ms", org.json.JSONObject.NULL).put("duration_ms", 4_000)))),
        ))

        val result = Media3StudioCompositionMapper.map(
            composition,
            assets,
            mapOf(
                "video-asset" to "file:///data/user/0/app/files/video.mp4",
                "audio-asset" to "content://app.studio/audio",
            ),
        )

        assertTrue(result.reasons.joinToString(), result.supported)
        assertTrue(result.reasons.isEmpty())
        val plan = result.plan!!
        assertEquals(2, plan.tracks.size)
        assertEquals(250L, plan.tracks.first().clips.first().sourceStartMs)
    }

    @Test
    fun refusesProtectedRemoteAssetUrlUntilAuthenticatedLocalStagingExists() {
        val composition = org.json.JSONObject().put("data", org.json.JSONObject().put(
            "tracks", org.json.JSONArray().put(org.json.JSONObject()
                .put("id", "visual").put("track_type", "video")
                .put("clips", org.json.JSONArray().put(org.json.JSONObject()
                    .put("id", "clip").put("clip_type", "video")
                    .put("asset_id", "asset-1").put("start_ms", 0)
                    .put("duration_ms", 1_000)))),
        ))
        val result = Media3StudioCompositionMapper.map(
            composition,
            listOf(org.json.JSONObject().put("id", "asset-1")),
            mapOf("asset-1" to "http://127.0.0.1:8765/protected/download"),
        )

        assertFalse(result.supported)
        assertTrue(result.reasons.any { it.contains("endpoint Studio terautentikasi") })
    }

    @Test
    fun rejectsMissingPersistedAssetsAndUnsupportedTextTracks() {
        val composition = org.json.JSONObject().put("data", org.json.JSONObject().put(
            "tracks", org.json.JSONArray().put(org.json.JSONObject()
                .put("id", "captions").put("track_type", "text")
                .put("clips", org.json.JSONArray())),
        ))
        val result = Media3StudioCompositionMapper.map(composition, emptyList(), emptyMap())

        assertFalse(result.supported)
        assertTrue(result.reasons.any { it.contains("renderer CS") })
    }


    @Test
    fun acceptsOnlyAuthenticatedLoopbackStudioAssetDownloadUri() {
    val composition = org.json.JSONObject().put("data", org.json.JSONObject().put(
        "tracks", org.json.JSONArray().put(org.json.JSONObject()
            .put("id", "visual").put("track_type", "video")
            .put("clips", org.json.JSONArray().put(org.json.JSONObject()
                .put("id", "clip").put("clip_type", "video")
                .put("asset_id", "asset-1").put("start_ms", 0)
                .put("duration_ms", 1_000)))),
    ))
    val result = Media3StudioCompositionMapper.map(
        composition,
        listOf(org.json.JSONObject().put("id", "asset-1")),
        mapOf("asset-1" to "http://127.0.0.1:18950/v1/studio/media/download?studio_id=s1&asset_id=asset-1&access_token=secret"),
    )
    assertTrue(result.supported)
}

    @Test
    fun fallsBackForTransitionsAndNonDefaultClipProperties() {
        val uri = "file:///data/user/0/app/files/video.mp4"
        val assets = listOf(org.json.JSONObject().put("id", "asset-1"))

        val transitionClip = org.json.JSONObject()
            .put("id", "clip")
            .put("clip_type", "video")
            .put("asset_id", "asset-1")
            .put("start_ms", 0)
            .put("duration_ms", 1_000)
            .put("transition_in", org.json.JSONObject().put("type", "fade").put("duration_ms", 200))
        val transitionTrack = org.json.JSONObject()
            .put("id", "visual")
            .put("track_type", "video")
            .put("clips", org.json.JSONArray().put(transitionClip))
        val transitionComposition = org.json.JSONObject().put(
            "data",
            org.json.JSONObject().put("tracks", org.json.JSONArray().put(transitionTrack)),
        )
        val transitionResult = Media3StudioCompositionMapper.map(
            transitionComposition, assets, mapOf("asset-1" to uri),
        )
        assertFalse(transitionResult.supported)
        assertTrue(transitionResult.reasons.joinToString(), transitionResult.reasons.any { it.contains("transisi") })

        val transformClip = org.json.JSONObject()
            .put("id", "clip")
            .put("clip_type", "video")
            .put("asset_id", "asset-1")
            .put("start_ms", 0)
            .put("duration_ms", 1_000)
            .put("properties", org.json.JSONObject().put("scale", 0.8))
        val transformTrack = org.json.JSONObject()
            .put("id", "visual")
            .put("track_type", "video")
            .put("clips", org.json.JSONArray().put(transformClip))
        val transformComposition = org.json.JSONObject().put(
            "data",
            org.json.JSONObject().put("tracks", org.json.JSONArray().put(transformTrack)),
        )
        val transformResult = Media3StudioCompositionMapper.map(
            transformComposition, assets, mapOf("asset-1" to uri),
        )
        assertFalse(transformResult.supported)
        assertTrue(transformResult.reasons.joinToString(), transformResult.reasons.any { it.contains("properti") })
    }

    @Test
    fun rejectsStudioDownloadUriWithoutQueryToken() {
        val composition = org.json.JSONObject().put("data", org.json.JSONObject().put(
            "tracks", org.json.JSONArray().put(org.json.JSONObject()
                .put("id", "visual").put("track_type", "video")
                .put("clips", org.json.JSONArray().put(org.json.JSONObject()
                    .put("id", "clip").put("clip_type", "video")
                    .put("asset_id", "asset-1").put("start_ms", 0)
                    .put("duration_ms", 1_000)))),
        ))
        val result = Media3StudioCompositionMapper.map(
            composition,
            listOf(org.json.JSONObject().put("id", "asset-1")),
            mapOf("asset-1" to "http://127.0.0.1:18950/v1/studio/media/download?studio_id=s1&asset_id=asset-1"),
        )
        assertFalse(result.supported)
    }
}
