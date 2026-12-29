package com.contentstudio.app.runtime

/**
 * Rejects delayed session-history responses after a newer user action has
 * selected or started a session.
 *
 * The caller still serializes compound session-selection operations with its
 * own lock; this gate makes the monotonic request revision independently
 * testable and safe across the IO/UI threads.
 */
internal class SessionLoadGenerationGate {
    private var generation = 0L

    @Synchronized
    fun beginRequest(): Long {
        generation += 1L
        return generation
    }

    /** Invalidate every load request that began before the newer user action. */
    @Synchronized
    fun invalidatePendingRequests(): Long {
        generation += 1L
        return generation
    }

    @Synchronized
    fun isCurrent(requestGeneration: Long): Boolean =
        requestGeneration == generation
}
