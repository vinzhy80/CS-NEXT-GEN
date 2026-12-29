package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream

class EngineProjectImporterInputTest {
    @Test
    fun readsValidUtf8WithinPackageLimit() {
        val text = """{"type":"com.contentstudio.engine-project"}"""
        assertEquals(
            text,
            EngineProjectImporter.readBoundedUtf8(ByteArrayInputStream(text.toByteArray(Charsets.UTF_8))),
        )
    }

    @Test
    fun rejectsEmptyAndOversizedStreams() {
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImporter.readBoundedUtf8(ByteArrayInputStream(byteArrayOf()))
        }
        val oversized = ByteArray(EngineProjectPackageContract.MAX_PACKAGE_BYTES + 1)
        assertThrows(IllegalArgumentException::class.java) {
            EngineProjectImporter.readBoundedUtf8(ByteArrayInputStream(oversized))
        }
    }

    @Test
    fun rejectsMalformedUtf8InsteadOfReplacingInvalidBytes() {
        val invalid = byteArrayOf(0xC3.toByte(), 0x28)
        assertThrows(java.nio.charset.CharacterCodingException::class.java) {
            EngineProjectImporter.readBoundedUtf8(ByteArrayInputStream(invalid))
        }
    }
}
