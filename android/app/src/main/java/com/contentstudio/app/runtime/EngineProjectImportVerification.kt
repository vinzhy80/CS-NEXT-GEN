package com.contentstudio.app.runtime

import com.contentstudio.app.data.StudioGuide
import org.json.JSONObject
import java.io.File

/**
 * Verifies persisted native Project Board content and Workspace artifacts before
 * an import can be reported as successful. This checks values, not just counts.
 */
internal object EngineProjectImportVerification {
    fun verifyProject(
        savedProject: JSONObject,
        source: EngineProjectPackage,
        nativeWorkspaceName: String,
    ) {
        require(savedProject.optString("name") == nativeWorkspaceName) {
            "Nama Workspace pada Project Board hasil impor tidak cocok"
        }
        require(savedProject.optString("title") == source.projectName) {
            "Judul proyek sumber tidak tersimpan pada Project Board"
        }
        require(savedProject.optString("aspect_ratio") == source.plan.aspectRatio) {
            "Rasio proyek sumber tidak tersimpan pada Project Board"
        }
        require(savedProject.optString("stage") == "script") {
            "Project Board impor harus dimulai dari tahap naskah"
        }

        val scenes = savedProject.optJSONArray("scenes")
            ?: throw IllegalArgumentException("Project Board hasil impor tidak memiliki daftar scene")
        require(scenes.length() == source.plan.scenes.size) {
            "Jumlah scene Project Board hasil impor tidak cocok"
        }
        source.plan.scenes.forEachIndexed { index, expected ->
            val label = "Scene " + (index + 1)
            val actual = scenes.optJSONObject(index)
                ?: throw IllegalArgumentException("$label tidak tersimpan sebagai objek")
            require(actual.optString("id") == expected.id) {
                "ID atau urutan $label berubah saat impor"
            }
            require(actual.optString("title") == expected.title &&
                actual.optString("beat_role") == expected.title) {
                "Judul $label tidak tersimpan dengan benar"
            }
            require(actual.optString("prompt") == expected.visualDirection) {
                "Arahan visual $label tidak tersimpan dengan benar"
            }
            require(actual.optString("narration").isBlank()) {
                "Intent narasi tidak boleh masuk ke kolom naskah final $label"
            }
            require(actual.optString("visual").isBlank()) {
                "$label tidak boleh dianggap sudah memiliki aset visual"
            }
            require(kotlin.math.abs(actual.optDouble("duration", Double.NaN) - expected.durationSeconds) < 0.000001) {
                "Durasi $label berubah saat impor"
            }
        }

        val provenance = savedProject.optJSONObject("source_web_import")
            ?: throw IllegalArgumentException("Metadata asal proyek Web hilang dari Project Board")
        require(provenance.optString("application") == "Content Studio Web") {
            "Identitas aplikasi sumber tidak tersimpan"
        }
        require(provenance.optString("source_project_id") == source.sourceProjectId &&
            provenance.optString("project_id") == source.projectId) {
            "Identitas proyek sumber tidak tersimpan"
        }
        require(provenance.optString("source_workspace_id") == source.sourceWorkspaceId &&
            provenance.optString("source_workspace_name") == source.sourceWorkspaceName) {
            "Identitas Workspace sumber tidak tersimpan"
        }
        require(provenance.optString("source_workspace_summary") == source.sourceWorkspaceSummary &&
            provenance.optString("source_dna_profile") == source.sourceDnaProfile) {
            "Snapshot DNA atau ringkasan Workspace sumber tidak tersimpan"
        }
        require(!provenance.optBoolean("visual_assets_assigned", true)) {
            "Project Board tidak boleh menandai aset visual seolah sudah dipasangkan"
        }

        val sourceScenes = provenance.optJSONArray("scenes")
            ?: throw IllegalArgumentException("Metadata asal tidak menyimpan rincian scene sumber")
        require(sourceScenes.length() == source.plan.scenes.size) {
            "Jumlah metadata scene sumber tidak cocok"
        }
        source.plan.scenes.forEachIndexed { index, expected ->
            val actual = sourceScenes.optJSONObject(index)
                ?: throw IllegalArgumentException("Metadata scene sumber " + (index + 1) + " tidak valid")
            require(actual.optString("id") == expected.id &&
                actual.optString("title") == expected.title &&
                actual.optString("purpose") == expected.purpose &&
                actual.optString("visual_direction") == expected.visualDirection &&
                actual.optString("narration_intent") == expected.narrationIntent &&
                actual.optInt("duration_seconds", -1) == expected.durationSeconds) {
                "Metadata scene sumber " + (index + 1) + " berubah saat impor"
            }
        }

        val expectedSettings = source.plan.videoSettings
        val savedSettings = provenance.optJSONObject("video_settings")
        if (expectedSettings == null) {
            require(savedSettings == null || provenance.isNull("video_settings")) {
                "Pengaturan video tidak seharusnya muncul pada paket sumber"
            }
        } else {
            require(savedSettings != null &&
                savedSettings.optString("camera_style") == expectedSettings.cameraStyle &&
                savedSettings.optString("lens") == expectedSettings.lens &&
                savedSettings.optString("camera_movement") == expectedSettings.cameraMovement &&
                savedSettings.optString("lighting") == expectedSettings.lighting &&
                savedSettings.optInt("frame_rate", -1) == expectedSettings.frameRate) {
                "Pengaturan video sumber tidak tersimpan dengan benar"
            }
        }
    }

    fun verifyWorkspaceFiles(
        workspaceDir: File,
        rawPackage: String,
        expectedScript: String,
        expectedGuide: StudioGuide,
    ) {
        require(workspaceDir.isDirectory) { "Direktori Workspace hasil impor tidak tersedia" }

        val packageFile = File(workspaceDir, "source/web-import.json")
        require(packageFile.isFile && packageFile.readText(Charsets.UTF_8) == rawPackage) {
            "Paket sumber tidak tersimpan utuh di source/web-import.json"
        }

        val scriptFile = File(workspaceDir, "scripts/main.txt")
        require(scriptFile.isFile && scriptFile.readText(Charsets.UTF_8) == expectedScript) {
            "Scene plan tidak tersimpan utuh di scripts/main.txt"
        }

        val guideFile = File(workspaceDir, "guide.json")
        require(guideFile.isFile) { "File guide.json Workspace tidak ditemukan" }
        val savedGuide = JSONObject(guideFile.readText(Charsets.UTF_8))
        require(savedGuide.optString("niche") == expectedGuide.niche &&
            savedGuide.optString("audience") == expectedGuide.audience &&
            savedGuide.optString("format") == expectedGuide.format &&
            savedGuide.optString("narration") == expectedGuide.narration &&
            savedGuide.optString("banned") == expectedGuide.banned &&
            savedGuide.optString("referenceNotes") == expectedGuide.referenceNotes &&
            savedGuide.optString("referenceAssets") == expectedGuide.referenceAssets &&
            savedGuide.optString("agentPresets") == expectedGuide.agentPresets) {
            "Isi guide.json Workspace tidak cocok dengan snapshot sumber"
        }
    }
}
