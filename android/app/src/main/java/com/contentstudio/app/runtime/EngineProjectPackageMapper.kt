package com.contentstudio.app.runtime

import com.contentstudio.app.data.StudioGuide
import org.json.JSONArray
import org.json.JSONObject

/** Maps a validated Web package onto the existing native Project Board schema. */
internal object EngineProjectPackageMapper {
    fun toNativeProject(
        source: EngineProjectPackage,
        nativeWorkspaceName: String,
        importedAt: String,
    ): JSONObject {
        val scenes = JSONArray().apply {
            source.plan.scenes.forEach { scene ->
                put(JSONObject().apply {
                    put("id", scene.id)
                    put("title", scene.title)
                    put("beat_role", scene.title)
                    // Intent and purpose are planning metadata, not final voiceover copy.
                    // Keep the native narration field empty so TTS cannot mistake intent for a script.
                    put("narration", "")
                    put("prompt", scene.visualDirection)
                    // A plan's visual direction is not a real media asset.
                    put("visual", "")
                    put("duration", scene.durationSeconds.toDouble())
                })
            }
        }

        return JSONObject().apply {
            put("version", 1)
            put("name", nativeWorkspaceName)
            put("title", source.projectName)
            put("aspect_ratio", source.plan.aspectRatio)
            put("stage", "script")
            put("scenes", scenes)
            put("audio", JSONObject().apply {
                put("vo_file", JSONObject.NULL)
                put("bgm_file", JSONObject.NULL)
                put("bgm_volume", 0.18)
            })
            put("output_file", JSONObject.NULL)
            put("source_web_import", JSONObject().apply {
                put("application", "Content Studio Web")
                put("schema_version", EngineProjectPackageContract.SCHEMA_VERSION)
                put("exported_at", source.exportedAt)
                put("imported_at", importedAt)
                put("source_project_id", source.sourceProjectId)
                put("source_workspace_id", source.sourceWorkspaceId)
                put("source_workspace_name", source.sourceWorkspaceName)
                put("source_workspace_summary", source.sourceWorkspaceSummary)
                put("source_dna_profile", source.sourceDnaProfile)
                put("project_id", source.projectId)
                put("project_brief", source.projectBrief)
                put("plan_summary", source.plan.summary)
                put("assumptions", JSONArray(source.plan.assumptions))
                put("references", JSONArray(source.references))
                put("scenes", JSONArray().apply {
                    source.plan.scenes.forEach { scene ->
                        put(JSONObject().apply {
                            put("id", scene.id)
                            put("title", scene.title)
                            put("purpose", scene.purpose)
                            put("visual_direction", scene.visualDirection)
                            put("narration_intent", scene.narrationIntent)
                            put("duration_seconds", scene.durationSeconds)
                        })
                    }
                })
                put("video_settings", source.plan.videoSettings?.let { settings ->
                    JSONObject().apply {
                        put("camera_style", settings.cameraStyle)
                        put("lens", settings.lens)
                        put("camera_movement", settings.cameraMovement)
                        put("lighting", settings.lighting)
                        put("frame_rate", settings.frameRate)
                    }
                } ?: JSONObject.NULL)
                put("visual_assets_assigned", false)
            })
            put("updated_at", importedAt)
        }
    }

    fun buildMainScript(source: EngineProjectPackage): String = buildString {
        appendLine("# ${source.projectName}")
        appendLine()
        appendLine("## Brief")
        appendLine(source.projectBrief)
        appendLine()
        appendLine("## Ringkasan Production Plan")
        appendLine(source.plan.summary)
        appendLine()
        appendLine("## DNA Workspace Sumber")
        appendLine("Workspace: ${source.sourceWorkspaceName}")
        appendLine(source.sourceDnaProfile)
        appendLine()
        source.plan.videoSettings?.let { settings ->
            appendLine("## Pengaturan Video Sumber (referensi; belum otomatis diterapkan pada render native)")
            appendLine("Gaya kamera: ${settings.cameraStyle}")
            appendLine("Lensa: ${settings.lens}")
            appendLine("Gerakan kamera: ${settings.cameraMovement}")
            appendLine("Pencahayaan: ${settings.lighting}")
            appendLine("Frame rate: ${settings.frameRate} fps")
            appendLine()
        }
        appendLine("## Asumsi")
        source.plan.assumptions.forEach { appendLine("- $it") }
        appendLine()
        appendLine("## Scene Plan (bukan naskah final)")
        source.plan.scenes.forEachIndexed { index, scene ->
            appendLine("### Scene ${index + 1}: ${scene.title}")
            appendLine("Tujuan: ${scene.purpose}")
            appendLine("Arahan visual: ${scene.visualDirection}")
            appendLine("Intent narasi (belum final): ${scene.narrationIntent}")
            appendLine("Durasi: ${scene.durationSeconds} detik")
            appendLine()
        }
        if (source.references.isNotEmpty()) {
            appendLine("## Referensi sumber")
            source.references.forEach { appendLine("- $it") }
        }
    }.trimEnd() + "\n"

    fun toWorkspaceGuide(source: EngineProjectPackage): StudioGuide = StudioGuide(
        niche = "",
        audience = "",
        format = "Video ${source.plan.aspectRatio} • ${source.plan.estimatedDurationSeconds} detik",
        narration = "",
        referenceNotes = buildString {
            appendLine("DNA PROFILE SUMBER:")
            appendLine(source.sourceDnaProfile)
            appendLine()
            appendLine("RINGKASAN WORKSPACE SUMBER:")
            appendLine("Workspace: ${source.sourceWorkspaceName}")
            appendLine(source.sourceWorkspaceSummary)
            appendLine()
            appendLine("REFERENSI:")
            source.references.forEach { appendLine(it) }
        }.trim(),
        agentPresets = "Diimpor dari Content Studio Web; DNA lengkap tersimpan di source/web-import.json",
    )

    /** Workspace DNA stores bounded provenance; the byte-exact source remains in the import archive. */
    fun toWorkspaceDna(source: EngineProjectPackage): JSONObject = JSONObject().apply {
        put("source_import", JSONObject().apply {
            put("application", "Content Studio Web")
            put("schema_version", EngineProjectPackageContract.SCHEMA_VERSION)
            put("exported_at", source.exportedAt.take(80))
            put("source_workspace_id", source.sourceWorkspaceId.take(120))
            put("source_workspace_name", source.sourceWorkspaceName.take(160))
            put("source_workspace_summary", source.sourceWorkspaceSummary.take(900))
            put("source_dna_profile", source.sourceDnaProfile.take(2_000))
            put("source_project_id", source.sourceProjectId.take(120))
            put("project_id", source.projectId.take(120))
            put("project_name", source.projectName.take(160))
            put("project_brief", source.projectBrief.take(900))
            put("references", JSONArray().apply {
                source.references.forEach { put(it.take(180)) }
            })
            put("plan", JSONObject().apply {
                put("aspect_ratio", source.plan.aspectRatio)
                put("estimated_duration_seconds", source.plan.estimatedDurationSeconds)
                put("summary", source.plan.summary.take(900))
                put("assumptions", JSONArray().apply {
                    source.plan.assumptions.forEach { put(it.take(100)) }
                })
                put("scenes", JSONArray().apply {
                    source.plan.scenes.forEach { scene ->
                        put(JSONObject().apply {
                            put("id", scene.id.take(120))
                            put("title", scene.title.take(100))
                            put("purpose", scene.purpose.take(140))
                            put("visual_direction", scene.visualDirection.take(160))
                            put("narration_intent", scene.narrationIntent.take(100))
                            put("duration_seconds", scene.durationSeconds)
                        })
                    }
                })
                put("video_settings", source.plan.videoSettings?.let { settings ->
                    JSONObject().apply {
                        put("camera_style", settings.cameraStyle)
                        put("lens", settings.lens)
                        put("camera_movement", settings.cameraMovement)
                        put("lighting", settings.lighting)
                        put("frame_rate", settings.frameRate)
                    }
                } ?: JSONObject.NULL)
            })
        })
    }

    /** Human-readable handoff brief; the exact original package is retained separately. */
    fun buildConversationBrief(source: EngineProjectPackage): String = buildString {
        appendLine("Impor production plan dari Content Studio Web.")
        appendLine("Project: ${source.projectName}")
        appendLine("Brief: ${source.projectBrief}")
        appendLine("Workspace sumber: ${source.sourceWorkspaceName}")
        appendLine("DNA sumber: ${source.sourceDnaProfile}")
        appendLine("Ringkasan: ${source.plan.summary}")
        appendLine("Format: video ${source.plan.aspectRatio}, ${source.plan.estimatedDurationSeconds} detik")
        appendLine()
        appendLine("Scene plan (arahan, bukan naskah final):")
        source.plan.scenes.forEachIndexed { index, scene ->
            appendLine("${index + 1}. ${scene.title} (${scene.durationSeconds}s)")
            appendLine("Tujuan: ${scene.purpose}")
            appendLine("Visual: ${scene.visualDirection}")
            appendLine("Intent narasi: ${scene.narrationIntent}")
        }
        appendLine()
        appendLine("Referensi:")
        source.references.forEach { appendLine("- $it") }
        appendLine()
        appendLine("Catatan: paket .csproject asli disimpan utuh sebagai arsip impor lokal. Scene plan tidak otomatis dianggap sebagai naskah final atau aset visual.")
    }.trim().take(7_900)

}
