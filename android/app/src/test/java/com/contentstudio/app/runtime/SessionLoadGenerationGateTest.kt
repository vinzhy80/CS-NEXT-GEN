package com.contentstudio.app.runtime

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionLoadGenerationGateTest {

    @Test
    fun outgoingPromptInvalidatesAnEarlierSessionHistoryRequest() {
        val gate = SessionLoadGenerationGate()
        val pendingInitialLoad = gate.beginRequest()

        gate.invalidatePendingRequests()

        assertFalse(gate.isCurrent(pendingInitialLoad))
    }

    @Test
    fun latestExplicitSessionLoadSupersedesAnOlderLoad() {
        val gate = SessionLoadGenerationGate()
        val oldLoad = gate.beginRequest()
        val selectedSessionLoad = gate.beginRequest()

        assertFalse(gate.isCurrent(oldLoad))
        assertTrue(gate.isCurrent(selectedSessionLoad))
    }

    @Test
    fun currentLoadRemainsApplicableUntilAUserActionSupersedesIt() {
        val gate = SessionLoadGenerationGate()
        val request = gate.beginRequest()

        assertTrue(gate.isCurrent(request))
        gate.invalidatePendingRequests()
        assertFalse(gate.isCurrent(request))
    }
}
