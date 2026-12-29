package com.contentstudio.app.runtime

import com.contentstudio.app.data.StudioGuide
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.File
import java.nio.file.Files

class EngineProjectImportVerificationTest {
    private fun source(): EngineProjectPackage = EngineProjectPackage(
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
            scenes = listOf(
                EnginePackageScene("scene-a", "Opening", "Establish habitat", "Wide forest shot", "Introduce the forest", 5),
                EnginePackageScene("scene-b", "Movement", "Show behavior", "Medium tracking shot", "Explain movement", 7),
            ),
            videoSettings = EnginePackageVideoSettings("documentary", "telephoto", "tracking", "natural", 30),
        ),
    )

    private fun nativeProject(): JSONObject =
        EngineProjectPackageMapper.toNativeProject(source(), "WebImport_Forest", "2026-12-14T01:00:00Z")

    @Test
    fun acceptsAnExactNativeProjectMapping() {
        val source = source()
        val native = EngineProjectPackageMapper.toNativeProject(source, "WebImport_Forest", "2026-12-14T01:00:00Z")
        EngineProjectImportVerification.verifyProject(native, source, "WebImport_Forest")
    }

    @Test
    fun rejectsReorderedOrAlteredSceneContentAndDurations() {
        val reordered = nativeProject()
        val scenes = reordered.getJSONArray("scenes")
        val first = JSONObject(scenes.getJSONObject(0).toString())
        val second = JSONObject(scenes.getJSONObject(1).toString())
        reordered.put("scenes", JSONArray().put(second).put(first))
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(reordered, source(), "WebImport_Forest")
        }

        val alteredDuration = nativeProject()
        alteredDuration.getJSONArray("scenes").getJSONObject(0).put("duration", 99)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(alteredDuration, source(), "WebImport_Forest")
        }
    }

    @Test
    fun rejectsFinalNarrationOrInventedVisualAssets() {
        val narration = nativeProject()
        narration.getJSONArray("scenes").getJSONObject(0).put("narration", "Not final narration")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(narration, source(), "WebImport_Forest")
        }

        val visual = nativeProject()
        visual.getJSONArray("scenes").getJSONObject(0).put("visual", "invented.mp4")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(visual, source(), "WebImport_Forest")
        }
    }

    @Test
    fun rejectsMissingSourceDNAOrSceneProvenance() {
        val noDna = nativeProject()
        noDna.getJSONObject("source_web_import").put("source_dna_profile", "lost")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(noDna, source(), "WebImport_Forest")
        }

        val noSceneIntent = nativeProject()
        noSceneIntent.getJSONObject("source_web_import")
            .getJSONArray("scenes").getJSONObject(0).put("narration_intent", "")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImportVerification.verifyProject(noSceneIntent, source(), "WebImport_Forest")
        }
    }

    @Test
    fun verifiesThePersistedPackageScriptAndGuideFiles() {
        val root = Files.createTempDirectory("cs-import-verify").toFile()
        try {
            val rawPackage = """{"type":"com.contentstudio.engine-project","schemaVersion":1}"""
            val guide = StudioGuide(
                format = "Video 9:16 • 12 detik",
                referenceNotes = "DNA PROFILE SUMBER:\nResearch-led nature identity",
                agentPresets = "Imported from Web",
            )
            val script = "# Forest life\n\nScene plan"
            File(root, "source").mkdirs()
            File(root, "scripts").mkdirs()
            File(root, "source/web-import.json").writeText(rawPackage)
            File(root, "scripts/main.txt").writeText(script)
            File(root, "guide.json").writeText(JSONObject().apply {
                put("niche", guide.niche)
                put("audience", guide.audience)
                put("format", guide.format)
                put("narration", guide.narration)
                put("banned", guide.banned)
                put("referenceNotes", guide.referenceNotes)
                put("referenceAssets", guide.referenceAssets)
                put("agentPresets", guide.agentPresets)
            }.toString())

            EngineProjectImportVerification.verifyWorkspaceFiles(root, rawPackage, script, guide)

            File(root, "scripts/main.txt").writeText("truncated")
            assertThrows(IllegalArgumentException::class.java) {
                EngineProjectImportVerification.verifyWorkspaceFiles(root, rawPackage, script, guide)
            }
        } finally {
            root.deleteRecursively()
        }
    }
}
