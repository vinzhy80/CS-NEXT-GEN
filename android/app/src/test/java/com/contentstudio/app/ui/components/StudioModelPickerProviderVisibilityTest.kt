package com.contentstudio.app.ui.components

import com.contentstudio.app.runtime.knownProviderIds
import com.contentstudio.app.runtime.pickerProviderIds
import com.contentstudio.app.runtime.sanitizeActiveProvider
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class StudioModelPickerProviderVisibilityTest {
    private fun registryProviderIds(): List<String> {
        val candidates = listOf(
            "../../engine/provider_registry.json",
            "../engine/provider_registry.json",
            "engine/provider_registry.json",
            "../../../engine/provider_registry.json",
            "provider_registry.json",
        )
        val file = candidates.map(::File).firstOrNull { it.isFile }
            ?: error("engine/provider_registry.json tidak ditemukan dari ${File(".").absolutePath}")
        val text = file.readText(Charsets.UTF_8)
        return Regex("\"id\"\\s*:\\s*\"([a-z0-9_]+)\"")
            .findAll(text)
            .map { it.groupValues[1] }
            .filter { it != "id" }
            .distinct()
            .toList()
    }

    @Test
    fun pickerIdsComeFromRegistryAndExcludeOnlyAuto() {
        val registryIds = registryProviderIds()
        val pickerIds = pickerProviderIds(registryIds)
        assertEquals(registryIds.toSet(), pickerIds)
        assertTrue("Cerebras must remain selectable", pickerIds.contains("cerebras"))
        assertTrue("Zero-key public providers must be selectable", pickerIds.containsAll(setOf("kilo", "horde")))
        assertTrue("Local provider must be visible", pickerIds.contains("ollama"))
        assertFalse("Auto is represented by its own router card", pickerIds.contains("auto"))
        assertFalse("Removed antigravity provider must not reappear", pickerIds.contains("antigravity"))
    }

    @Test
    fun staleProviderSelectionFallsBackToAuto() {
        val known = knownProviderIds(registryProviderIds())
        assertTrue(known.contains("auto"))
        assertEquals("auto", sanitizeActiveProvider("antigravity", known))
        assertEquals("auto", sanitizeActiveProvider("unknown-provider", known))
        assertEquals("horde", sanitizeActiveProvider("horde", known))
    }
}
