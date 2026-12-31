package com.contentstudio.app.runtime

import java.net.URL
import java.util.Locale

/**
 * Pure validation for the immutable Debian release download.
 *
 * GitHub release assets redirect to GitHub-owned asset hosts. Restrict the
 * final URL after redirects so an HTTPS release URL cannot downgrade to HTTP
 * or redirect the app-private installer to an unrelated host.
 */
internal object DebianRootfsDownloadPolicy {
    private val allowedHosts = setOf(
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "github-releases.githubusercontent.com",
    )

    fun validateFinalUrl(url: URL) {
        require(url.protocol.equals("https", ignoreCase = true)) {
            "Unduhan rootfs harus tetap menggunakan HTTPS"
        }
        require(url.host.lowercase(Locale.ROOT) in allowedHosts) {
            "Host pengalihan rootfs tidak diizinkan"
        }
        require(url.userInfo == null) {
            "URL pengalihan rootfs tidak boleh membawa kredensial"
        }
        require(url.port == -1 || url.port == 443) {
            "Port pengalihan rootfs tidak diizinkan"
        }
    }

    fun resolveRedirectUrl(currentUrl: URL, location: String): URL {
        validateFinalUrl(currentUrl)
        require(location.isNotBlank()) { "Header Location rootfs kosong" }
        val nextUrl = URL(currentUrl, location)
        validateFinalUrl(nextUrl)
        return nextUrl
    }

    fun validateResponse(responseCode: Int, contentLength: Long, expectedBytes: Long) {
        require(responseCode == 200) {
            "Unduhan rootfs gagal: HTTP $responseCode"
        }
        require(expectedBytes > 0L && contentLength == expectedBytes) {
            "Ukuran rootfs tidak sesuai manifest: $contentLength"
        }
    }

    fun validatePayload(
        downloadedBytes: Long,
        actualSha256: String,
        expectedBytes: Long,
        expectedSha256: String,
    ) {
        require(downloadedBytes == expectedBytes) {
            "Unduhan rootfs terpotong: $downloadedBytes byte"
        }
        require(expectedSha256.matches(Regex("[A-Fa-f0-9]{64}"))) {
            "Checksum rootfs tidak valid"
        }
        require(actualSha256.matches(Regex("[A-Fa-f0-9]{64}")) &&
            actualSha256.equals(expectedSha256, ignoreCase = true)
        ) {
            "Checksum rootfs tidak cocok"
        }
    }
}
