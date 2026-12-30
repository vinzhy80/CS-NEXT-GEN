package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.IOException

class StudioApiClientBoundsTest {
    @Test
    fun acceptsResponseWithinByteLimit() {
        val result = readBoundedStudioApiResponse(
            ByteArrayInputStream("small response".toByteArray(Charsets.UTF_8)),
            maxBytes = 32,
        )
        assertEquals("small response", result)
    }

    @Test(expected = IOException::class)
    fun rejectsResponseThatExceedsByteLimit() {
        readBoundedStudioApiResponse(
            ByteArrayInputStream("0123456789".toByteArray(Charsets.UTF_8)),
            maxBytes = 9,
        )
    }

    @Test(expected = IOException::class)
    fun enforcesUtf8ByteLengthRatherThanCharacterCount() {
        readBoundedStudioApiResponse(
            ByteArrayInputStream("é".toByteArray(Charsets.UTF_8)),
            maxBytes = 1,
        )
    }

    @Test
    fun acceptsMultibyteTextAtExactByteLimit() {
        val result = readBoundedStudioApiResponse(
            ByteArrayInputStream("é".toByteArray(Charsets.UTF_8)),
            maxBytes = 2,
        )
        assertEquals("é", result)
    }
}
