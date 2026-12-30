package com.contentstudio.app.runtime

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

internal const val MAX_STUDIO_API_REQUEST_BYTES = 256 * 1024
internal const val MAX_STUDIO_API_RESPONSE_BYTES = 8 * 1024 * 1024

/** Read a bounded UTF-8 response; never let a local bridge endpoint allocate unbounded memory. */
internal fun readBoundedStudioApiResponse(input: InputStream, maxBytes: Int = MAX_STUDIO_API_RESPONSE_BYTES): String {
    require(maxBytes > 0) { "Batas respons harus lebih besar dari nol" }
    val output = ByteArrayOutputStream(minOf(maxBytes, 8 * 1024))
    val buffer = ByteArray(8 * 1024)
    var total = 0
    while (true) {
        val remaining = maxBytes + 1 - total
        if (remaining <= 0) throw IOException("Bridge response exceeds $maxBytes byte limit")
        val count = input.read(buffer, 0, minOf(buffer.size, remaining))
        if (count < 0) break
        total += count
        if (total > maxBytes) throw IOException("Bridge response exceeds $maxBytes byte limit")
        output.write(buffer, 0, count)
    }
    return output.toString(Charsets.UTF_8.name())
}

/**
 * Hasil panggilan API yang selalu aman dibaca.
 * Tidak pernah melempar exception; kegagalan dikembalikan sebagai status error.
 */
data class StudioApiResponse(
    val status: Int,
    val body: JSONObject,
) {
    val isOk: Boolean get() = status in 200..299 && body.optString("status", "ok") != "error"
    val error: String
        get() = body.optString("error", if (isOk) "" else "Koneksi ke engine lokal gagal")

    fun optString(key: String, fallback: String = ""): String = body.optString(key, fallback)
    fun optInt(key: String, fallback: Int = 0): Int = body.optInt(key, fallback)
    fun optBoolean(key: String, fallback: Boolean = false): Boolean = body.optBoolean(key, fallback)
    fun optJSONObject(key: String): JSONObject? = body.optJSONObject(key)
    fun optJSONArray(key: String): JSONArray? = body.optJSONArray(key)

    companion object {
        fun failure(message: String): StudioApiResponse = StudioApiResponse(
            status = 0,
            body = JSONObject().apply {
                put("status", "error")
                put("error", message)
            },
        )
    }
}

/**
 * Satu-satunya tempat HTTP/SSE ke bridge lokal.
 * Semua I/O dibungkus try-catch dan menghasilkan JSON error yang aman.
 */
object StudioApiClient {

    private fun baseUrl(): String = LinuxRuntimeManager.BRIDGE_BASE_URL

    private fun execute(
        method: String,
        path: String,
        payload: String? = null,
        timeoutMs: Int = 25_000,
    ): StudioApiResponse {
        var conn: HttpURLConnection? = null
        return try {
            if (payload != null && payload.toByteArray(Charsets.UTF_8).size > MAX_STUDIO_API_REQUEST_BYTES) {
                throw IOException("Bridge request exceeds $MAX_STUDIO_API_REQUEST_BYTES byte limit")
            }
            val url = URL(baseUrl() + path)
            val c = LinuxRuntimeManager.openBridgeConnection(url.toString()).apply {
                requestMethod = method
                connectTimeout = 6_000
                readTimeout = timeoutMs
                setRequestProperty("Accept", "application/json")
                if (payload != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
            }
            conn = c
            if (payload != null) {
                OutputStreamWriter(c.outputStream, Charsets.UTF_8).use { it.write(payload) }
            }
            val code = c.responseCode
            val stream = if (code in 200..299) c.inputStream else c.errorStream
            val text = stream?.use { readBoundedStudioApiResponse(it) }
            val body = try {
                if (text.isNullOrBlank()) JSONObject() else JSONObject(text)
            } catch (_: Exception) {
                JSONObject().apply { put("raw", text.orEmpty().take(2_000)) }
            }
            if (body.optString("error").isBlank() && code !in 200..299) {
                body.put("error", "HTTP $code")
            }
            StudioApiResponse(status = code, body = body)
        } catch (e: Exception) {
            StudioApiResponse.failure(e.message ?: "Koneksi ke engine lokal gagal")
        } finally {
            try {
                conn?.disconnect()
            } catch (_: Exception) {
            }
        }
    }

    // ── Blocking (dipanggil dari Dispatchers.IO oleh repository/UI) ───────────

    fun getBlocking(path: String, timeoutMs: Int = 25_000): StudioApiResponse =
        execute("GET", path, null, timeoutMs)

    fun postBlocking(path: String, payload: JSONObject, timeoutMs: Int = 45_000): StudioApiResponse =
        execute("POST", path, payload.toString(), timeoutMs)

    fun putBlocking(path: String, payload: JSONObject, timeoutMs: Int = 45_000): StudioApiResponse =
        execute("PUT", path, payload.toString(), timeoutMs)

    fun patchBlocking(path: String, payload: JSONObject, timeoutMs: Int = 45_000): StudioApiResponse =
        execute("PATCH", path, payload.toString(), timeoutMs)

    fun deleteBlocking(path: String, timeoutMs: Int = 45_000): StudioApiResponse =
        execute("DELETE", path, null, timeoutMs)

    // ── Suspend (dipakai langsung dari Composable/ViewModel) ─────────────────

    suspend fun get(path: String, timeoutMs: Int = 25_000): StudioApiResponse =
        withContext(Dispatchers.IO) { getBlocking(path, timeoutMs) }

    suspend fun post(
        path: String,
        payload: JSONObject,
        timeoutMs: Int = 45_000,
    ): StudioApiResponse = withContext(Dispatchers.IO) {
        postBlocking(path, payload, timeoutMs)
    }

    suspend fun put(
        path: String,
        payload: JSONObject,
        timeoutMs: Int = 45_000,
    ): StudioApiResponse = withContext(Dispatchers.IO) {
        putBlocking(path, payload, timeoutMs)
    }

    suspend fun delete(path: String, timeoutMs: Int = 45_000): StudioApiResponse =
        withContext(Dispatchers.IO) { deleteBlocking(path, timeoutMs) }

    /** URL absolut untuk streaming media (tidak melakukan request). */
    fun absoluteUrl(path: String): String {
        if (path.isBlank()) return ""
        return LinuxRuntimeManager.authenticatedMediaUrl(if (path.startsWith("http")) path else baseUrl() + path)
    }
}
