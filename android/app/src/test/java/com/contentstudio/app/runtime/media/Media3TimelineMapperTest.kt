package com.contentstudio.app.runtime.media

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
