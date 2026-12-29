package com.contentstudio.app.runtime

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class StreamCallbackGateTest {
    @Test
    fun stoppedStreamTokenIsRejected() {
        val gate = StreamCallbackGate()
        val token = gate.register("ses_1")
        assertTrue(gate.isCurrent("ses_1", token))

        gate.clear("ses_1")
        assertFalse(gate.isCurrent("ses_1", token))
    }

    @Test
    fun migrationMovesTokenToResolvedSessionKey() {
        val gate = StreamCallbackGate()
        val oldToken = gate.register("local_1")
        gate.move("local_1", "ses_9")

        assertFalse(gate.isCurrent("local_1", oldToken))
        assertTrue(gate.isCurrent("ses_9", oldToken))
    }

    @Test
    fun clearOnlyRemovesTheMatchingToken() {
        val gate = StreamCallbackGate()
        val first = gate.register("ses_1")
        val second = gate.register("ses_1")

        gate.clear("ses_1", first)
        assertFalse(gate.isCurrent("ses_1", first))
        assertTrue(gate.isCurrent("ses_1", second))
    }
}
