package com.contentstudio.app.runtime

import java.util.concurrent.ConcurrentHashMap

/**
 * Per-session token for the active chat stream. Callbacks from a stopped or
 * superseded stream must not overwrite the UI state after Stop or a session
 * migration.
 */
internal class StreamCallbackGate {
    private val activeTokens = ConcurrentHashMap<String, Any>()

    fun register(sessionKey: String): Any {
        val token = Any()
        activeTokens[sessionKey] = token
        return token
    }

    fun isCurrent(sessionKey: String, token: Any): Boolean =
        activeTokens[sessionKey] === token

    fun move(fromKey: String, toKey: String) {
        if (fromKey == toKey) return
        val token = activeTokens.remove(fromKey) ?: return
        activeTokens[toKey] = token
    }

    fun clear(sessionKey: String, token: Any? = null) {
        if (token == null) {
            activeTokens.remove(sessionKey)
        } else {
            activeTokens.remove(sessionKey, token)
        }
    }
}
