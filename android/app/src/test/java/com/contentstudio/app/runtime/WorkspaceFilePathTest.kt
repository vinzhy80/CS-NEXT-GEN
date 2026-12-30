package com.contentstudio.app.runtime

import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class WorkspaceFilePathTest {
    @get:Rule
    val temporaryFolder = TemporaryFolder()

    @Test
    fun resolvesFilesStrictlyInsideWorkspace() {
        val root = temporaryFolder.newFolder("workspace")
        val nested = File(root, "media/clip.mp4")
        nested.parentFile?.mkdirs()
        nested.writeText("clip")

        assertEquals(nested.canonicalFile, resolveWorkspaceFilePath(root, "media/clip.mp4"))
    }

    @Test
    fun rejectsTraversalAbsolutePathsAndSiblingPrefixPaths() {
        val parent = temporaryFolder.newFolder("parent")
        val root = File(parent, "workspace").apply { mkdirs() }
        val sibling = File(parent, "workspace-private").apply { mkdirs() }
        File(sibling, "secret.txt").writeText("secret")

        listOf("../workspace-private/secret.txt", sibling.absolutePath, "media/../../secret.txt", ".")
            .forEach { candidate ->
                try {
                    resolveWorkspaceFilePath(root, candidate)
                    fail("Expected unsafe path to be rejected: $candidate")
                } catch (_: IllegalArgumentException) {
                    // Expected.
                }
            }
    }

    @Test
    fun rejectsSymlinkFilesAndParentsEvenWhenTargetIsInsideWorkspace() {
        val root = temporaryFolder.newFolder("workspace")
        val real = File(root, "real.txt").apply { writeText("safe") }
        Files.createSymbolicLink(File(root, "alias.txt").toPath(), real.toPath())

        try {
            resolveWorkspaceFilePath(root, "alias.txt")
            fail("Expected symbolic link to be rejected")
        } catch (_: IllegalArgumentException) {
            // Expected.
        }
    }

    @Test
    fun allowsSafeNonexistentDestinationForNewWorkspaceFiles() {
        val root = temporaryFolder.newFolder("workspace")
        val target = resolveWorkspaceFilePath(root, "exports/final.mp4", requireExistingFile = false)
        assertEquals(File(root, "exports/final.mp4").canonicalFile, target)
    }
}
