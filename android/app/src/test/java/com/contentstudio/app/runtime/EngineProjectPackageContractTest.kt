package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.json.JSONObject

class EngineProjectPackageContractTest {
    private fun validPackage(): JSONObject {
        val scene = JSONObject().apply {
            put("id", "scene-1")
            put("title", "Pembuka")
            put("purpose", "Memperkenalkan lokasi")
            put("visualDirection", "Wide shot dari habitat")
            put("narrationIntent", "Memperkenalkan konteks")
            put("durationSeconds", 8)
        }
        return JSONObject().apply {
            put("type", EngineProjectPackageContract.PACKAGE_TYPE)
            put("schemaVersion", EngineProjectPackageContract.SCHEMA_VERSION)
            put("exportedAt", "2026-12-14T00:00:00.000Z")
            put("source", JSONObject().apply {
                put("application", "Content Studio Web")
                put("projectId", "project-1")
                put("workspaceId", "workspace-1")
            })
            put("workspace", JSONObject().apply {
                put("id", "workspace-1")
                put("name", "Wildlife")
                put("summary", "Workspace summary")
                put("dnaProfile", "Nature DNA")
            })
            put("project", JSONObject().apply {
                put("id", "project-1")
                put("name", "Forest story")
                put("brief", "A short wildlife story")
                put("status", "approved")
                put("references", org.json.JSONArray().put("https://example.org/reference"))
                put("plan", JSONObject().apply {
                    put("format", "video")
                    put("aspectRatio", "9:16")
                    put("estimatedDurationSeconds", 8)
                    put("summary", "Video plan")
                    put("assumptions", org.json.JSONArray().put("Species not specified"))
                    put("scenes", org.json.JSONArray().put(scene))
                })
            })
        }
    }

    @Test
    fun parsesApprovedVideoPackageAndPreservesSourceDna() {
        val parsed = EngineProjectPackageContract.parse(validPackage().toString())
        assertEquals("Nature DNA", parsed.sourceDnaProfile)
        assertEquals("workspace-1", parsed.sourceWorkspaceId)
        assertEquals(8, parsed.plan.scenes.single().durationSeconds)
        assertEquals("9:16", parsed.plan.aspectRatio)
    }

    @Test
    fun parsesAndValidatesOptionalVideoSettings() {
        val packageWithSettings = validPackage()
        packageWithSettings.getJSONObject("project").getJSONObject("plan").put(
            "videoSettings",
            JSONObject().apply {
                put("cameraStyle", "documentary")
                put("lens", "telephoto")
                put("cameraMovement", "tracking")
                put("lighting", "natural")
                put("frameRate", 30)
            },
        )
        val parsed = EngineProjectPackageContract.parse(packageWithSettings.toString())
        assertEquals("documentary", parsed.plan.videoSettings?.cameraStyle)
        assertEquals("telephoto", parsed.plan.videoSettings?.lens)
        assertEquals("tracking", parsed.plan.videoSettings?.cameraMovement)
        assertEquals("natural", parsed.plan.videoSettings?.lighting)
        assertEquals(30, parsed.plan.videoSettings?.frameRate)

        val invalid = validPackage()
        invalid.getJSONObject("project").getJSONObject("plan")
            .put("videoSettings", JSONObject().put("cameraStyle", "unsupported"))
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(invalid.toString())
        }
    }

    @Test
    fun rejectsWrongPackageTypeAndUnsupportedVersion() {
        val wrongType = validPackage().put("type", "other")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(wrongType.toString())
        }
        val wrongVersion = validPackage().put("schemaVersion", 99)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(wrongVersion.toString())
        }
    }

    @Test
    fun rejectsUnapprovedPlansAndNonVideoFormats() {
        val unapproved = validPackage()
        unapproved.getJSONObject("project").put("status", "draft")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(unapproved.toString())
        }
        val image = validPackage()
        image.getJSONObject("project").getJSONObject("plan").put("format", "image")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(image.toString())
        }
    }

    @Test
    fun rejectsMismatchedSourceIdsAndDurationTotals() {
        val wrongId = validPackage()
        wrongId.getJSONObject("workspace").put("id", "another-workspace")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(wrongId.toString())
        }
        val wrongDuration = validPackage()
        wrongDuration.getJSONObject("project").getJSONObject("plan")
            .put("estimatedDurationSeconds", 9)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(wrongDuration.toString())
        }
    }

    @Test
    fun rejectsUnsupportedRatiosEmptyScenesAndOversizedPackages() {
        val ratio = validPackage()
        ratio.getJSONObject("project").getJSONObject("plan").put("aspectRatio", "3:2")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(ratio.toString())
        }
        val empty = validPackage()
        empty.getJSONObject("project").getJSONObject("plan")
            .put("scenes", org.json.JSONArray())
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(empty.toString())
        }
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(" ".repeat(EngineProjectPackageContract.MAX_PACKAGE_BYTES + 1))
        }
    }

    @Test
    fun rejectsFractionalDurationsAndDuplicateSceneIds() {
        val fractional = validPackage()
        fractional.getJSONObject("project").getJSONObject("plan")
            .getJSONArray("scenes").getJSONObject(0).put("durationSeconds", 1.5)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(fractional.toString())
        }
        val duplicate = validPackage()
        val scenes = duplicate.getJSONObject("project").getJSONObject("plan").getJSONArray("scenes")
        scenes.put(JSONObject(scenes.getJSONObject(0).toString()))
        duplicate.getJSONObject("project").getJSONObject("plan")
            .put("estimatedDurationSeconds", 16)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(duplicate.toString())
        }
    }

    @Test
    fun rejectsMalformedJsonWithContractError() {
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse("{")
        }
    }

    @Test
    fun rejectsInvalidSceneDurationsAndMissingSceneFields() {
        val duration = validPackage()
        duration.getJSONObject("project").getJSONObject("plan")
            .getJSONArray("scenes").getJSONObject(0).put("durationSeconds", 0)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(duration.toString())
        }
        val missing = validPackage()
        missing.getJSONObject("project").getJSONObject("plan")
            .getJSONArray("scenes").getJSONObject(0).put("visualDirection", " ")
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectPackageContract.parse(missing.toString())
        }
    }
}
