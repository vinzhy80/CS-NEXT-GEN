package com.contentstudio.app.runtime

/**
 * Pure routing contract for incoming Web Engine packages.
 *
 * Manifest filters are only an entry-point hint. This check keeps the activity
 * queueing policy aligned with the package formats accepted by the importer;
 * payload trust is established only by EngineProjectPackageContract.
 */
internal object EngineProjectIntentContract {
    const val ACTION_SEND = "android.intent.action.SEND"
    const val ACTION_VIEW = "android.intent.action.VIEW"
    const val GENERIC_JSON_MIME = "application/json"
    const val GENERIC_BINARY_MIME = "application/octet-stream"

    fun accepts(
        action: String?,
        declaredMime: String?,
        providerMime: String?,
        uriScheme: String?,
        uriDisplayName: String? = null,
    ): Boolean {
        if (uriScheme != "content") return false

        val customMime = EngineProjectPackageContract.MIME_TYPE
        return when (action) {
            ACTION_SEND -> declaredMime == customMime || providerMime == customMime
            ACTION_VIEW -> {
                val recognizedMime = declaredMime == customMime ||
                    providerMime == customMime ||
                    declaredMime == GENERIC_JSON_MIME ||
                    providerMime == GENERIC_JSON_MIME
                val genericMime = setOf(null, "", GENERIC_JSON_MIME, GENERIC_BINARY_MIME)
                val namedPackage = uriDisplayName
                    ?.substringAfterLast('/')
                    ?.endsWith(".csproject", ignoreCase = true) == true &&
                    declaredMime in genericMime &&
                    providerMime in genericMime
                recognizedMime || namedPackage
            }
            else -> false
        }
    }
}
