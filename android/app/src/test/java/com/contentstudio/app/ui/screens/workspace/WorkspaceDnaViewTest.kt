package com.contentstudio.app.ui.screens.workspace

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class WorkspaceDnaViewTest {
    @Test
    fun parsesExtractedDnaContractForDisplay() {
        val dna = JSONObject(
            """
            {
              "format_scale": "short",
              "aspect_ratio": "9:16",
              "resolution": "1080x1920",
              "audio_modality": "vo_plus_bgm",
              "pacing_profile": {"style": "fast_cut", "avg_scene_sec": 3.25},
              "visual_style_anchor": "Referensi video: resolusi 1080x1920",
              "mechanics_summary": "Metrik: durasi 30 dtk",
              "extracted_traits": ["Ritme visual: 10 adegan", "Format pendek"],
              "extraction": {
                "source_type": "video_url",
                "source": "https://www.youtube.com/watch?v=abc",
                "extracted_at": "2026-12-16T00:00:00+00:00"
              }
            }
            """.trimIndent()
        )

        val view = parseWorkspaceDnaView(dna)

        assertEquals("short", view?.formatScale)
        assertEquals("9:16", view?.aspectRatio)
        assertEquals("1080x1920", view?.resolution)
        assertEquals("3.25 dtk", view?.avgSceneSec)
        assertEquals("fast_cut", view?.pacingStyle)
        assertEquals(2, view?.traits?.size)
        assertEquals("video_url", view?.sourceType)
        assertTrue(view?.styleAnchor.orEmpty().contains("1080x1920"))
    }

    @Test
    fun missingDnaReturnsNull() {
        assertNull(parseWorkspaceDnaView(null))
    }
}
