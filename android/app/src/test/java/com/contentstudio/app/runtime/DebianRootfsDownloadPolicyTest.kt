package com.contentstudio.app.runtime

import org.junit.Assert.assertThrows
import org.junit.Test
import java.net.URL

class DebianRootfsDownloadPolicyTest {
    @Test
    fun acceptsGitHubReleaseAndAssetHostsOverHttps() {
        listOf(
            "https://github.com/vinzhy80/CS-NEXT-GEN/releases/download/tag/rootfs.tar.gz",
            "https://objects.githubusercontent.com/github-production-release-asset/rootfs.tar.gz",
            "https://release-assets.githubusercontent.com/github-production-release-asset/rootfs.tar.gz",
            "https://github-releases.githubusercontent.com/rootfs.tar.gz",
        ).forEach { DebianRootfsDownloadPolicy.validateFinalUrl(URL(it)) }
    }

    @Test
    fun rejectsHttpDowngradeAndUnrelatedHosts() {
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateFinalUrl(URL("http://github.com/rootfs.tar.gz"))
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateFinalUrl(URL("https://example.com/rootfs.tar.gz"))
        }
    }

    @Test
    fun rejectsCredentialAndNonHttpsPortInRedirectUrl() {
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateFinalUrl(URL("https://token@github.com/rootfs.tar.gz"))
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateFinalUrl(URL("https://github.com:8443/rootfs.tar.gz"))
        }
    }

    @Test
    fun acceptsOnlyExactHttp200AndPinnedContentLength() {
        DebianRootfsDownloadPolicy.validateResponse(200, 1024L, 1024L)
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateResponse(206, 1024L, 1024L)
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateResponse(200, -1L, 1024L)
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validateResponse(200, 1023L, 1024L)
        }
    }

    @Test
    fun acceptsOnlyExactDownloadedSizeAndSha256() {
        val sha = "a".repeat(64)
        DebianRootfsDownloadPolicy.validatePayload(1024L, sha, 1024L, sha)
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validatePayload(1023L, sha, 1024L, sha)
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validatePayload(1024L, "b".repeat(64), 1024L, sha)
        }
        assertThrows(IllegalArgumentException::class.java) {
            DebianRootfsDownloadPolicy.validatePayload(1024L, sha, 1024L, "not-a-sha")
        }
    }
}
