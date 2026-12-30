package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EngineProjectPackageMapperTest {
    private fun sourcePackage(): EngineProjectPackage = EngineProjectPackage(
        exportedAt = "2026-12-14T00:00:00.000Z",
        sourceProjectId = "web-project-1",
        sourceWorkspaceId = "web-workspace-1",
        sourceWorkspaceName = "Nature DNA",
        sourceWorkspaceSummary = "Wildlife content",
        sourceDnaProfile = "Research-led nature identity",
        projectId = "web-project-1",
        projectName = "Forest life",
        projectBrief = "A short forest wildlife video",
        references = listOf("https://example.org/source"),
        plan = EnginePackagePlan(
            aspectRatio = "9:16",
            estimatedDurationSeconds = 12,
            summary = "A forest sequence",
            assumptions = listOf("Species not specified"),
            videoSettings = EnginePackageVideoSettings(
                cameraStyle = "documentary",
                lens = "telephoto",
                cameraMovement = "tracking",
                lighting = "natural",
                frameRate = 30,
            ),
            scenes = listOf(
                EnginePackageScene(
                    id = "scene-a",
                    title = "Opening",
                    purpose = "Establish the habitat",
                    visualDirection = "Wide establishing shot",
                    narrationIntent = "Introduce the forest",
                    durationSeconds = 5,
                ),
                EnginePackageScene(
                    id = "scene-b",
                    title = "Movement",
                    purpose = "Show animal behavior",
                    visualDirection = "Medium tracking shot",
                    narrationIntent = "Explain the observed movement",
                    durationSeconds = 7,
                ),
            ),
        ),
    )

    @Test
    fun mapsSceneOrderDurationAndVisualDirectionWithoutInventingAssets() {
        val project = EngineProjectPackageMapper.toNativeProject(sourcePackage(), "WebImport_Forest", "2026-12-14T01:00:00Z")
        val scenes = project.getJSONArray("scenes")
        assertEquals("scene-a", scenes.getJSONObject(0).getString("id"))
        assertEquals("scene-b", scenes.getJSONObject(1).getString("id"))
        assertEquals(5.0, scenes.getJSONObject(0).getDouble("duration"), 0.0)
        assertEquals("Wide establishing shot", scenes.getJSONObject(0).getString("prompt"))
        assertEquals("", scenes.getJSONObject(0).getString("visual"))
        assertEquals("", scenes.getJSONObject(0).getString("narration"))
        assertEquals("script", project.getString("stage"))
        val provenance = project.getJSONObject("source_web_import")
        assertFalse(provenance.getBoolean("visual_assets_assigned"))
        assertEquals("Research-led nature identity", provenance.getString("source_dna_profile"))
        assertEquals("Establish the habitat",
            provenance.getJSONArray("scenes").getJSONObject(0).getString("purpose"))
        assertEquals("Introduce the forest",
            provenance.getJSONArray("scenes").getJSONObject(0).getString("narration_intent"))
        assertEquals("telephoto", provenance.getJSONObject("video_settings").getString("lens"))
        assertEquals(30, provenance.getJSONObject("video_settings").getInt("frame_rate"))
    }

    @Test
    fun scriptClearlySeparatesBriefDnaAndNonFinalSceneIntent() {
        val script = EngineProjectPackageMapper.buildMainScript(sourcePackage())
        assertTrue(script.contains("A short forest wildlife video"))
        assertTrue(script.contains("Research-led nature identity"))
        assertTrue(script.contains("Intent narasi (belum final): Introduce the forest"))
        assertTrue(script.contains("Arahan visual: Wide establishing shot"))
        assertTrue(script.contains("Pengaturan Video Sumber (referensi; belum otomatis diterapkan"))
        assertTrue(script.contains("Frame rate: 30 fps"))
    }

    @Test
    fun workspaceGuidePreservesSourceDnaAndWorkspaceSummary() {
        val guide = EngineProjectPackageMapper.toWorkspaceGuide(sourcePackage())
        assertEquals("", guide.niche)
        assertEquals("", guide.audience)
        assertEquals("", guide.narration)
        assertTrue(guide.referenceNotes.contains("DNA PROFILE SUMBER:"))
        assertTrue(guide.referenceNotes.contains("Research-led nature identity"))
        assertTrue(guide.referenceNotes.contains("Nature DNA"))
    }

    @Test
    fun workspaceDnaKeepsImportedProvenanceSeparateFromEditableDna() {
        val dna = EngineProjectPackageMapper.toWorkspaceDna(sourcePackage())
        val imported = dna.getJSONObject("source_import")
        assertEquals("Content Studio Web", imported.getString("application"))
        assertEquals("web-workspace-1", imported.getString("source_workspace_id"))
        assertEquals("Research-led nature identity", imported.getString("source_dna_profile"))
        assertEquals("web-project-1", imported.getString("project_id"))
        assertEquals(2, imported.getJSONObject("plan").getInt("scene_count"))
        assertEquals(1, imported.getJSONObject("plan").getInt("reference_count"))
        assertEquals("telephoto", imported.getJSONObject("plan")
            .getJSONObject("video_settings").getString("lens"))
        assertFalse(dna.has("core_dna"))
        assertFalse(dna.has("creative_dna"))
        assertTrue(dna.toString().toByteArray(Charsets.UTF_8).size < 32 * 1024)
    }

    @Test
    fun conversationBriefPreservesProductionIntentWithoutInventingFinalNarration() {
        val brief = EngineProjectPackageMapper.buildConversationBrief(sourcePackage())
        assertTrue(brief.contains("A short forest wildlife video"))
        assertTrue(brief.contains("Research-led nature identity"))
        assertTrue(brief.contains("Scene plan (arahan, bukan naskah final)"))
        assertTrue(brief.contains("Medium tracking shot"))
        assertTrue(brief.contains("Intent narasi: Explain the observed movement"))
        assertTrue(brief.contains("paket .csproject asli disimpan utuh"))
    }

}
