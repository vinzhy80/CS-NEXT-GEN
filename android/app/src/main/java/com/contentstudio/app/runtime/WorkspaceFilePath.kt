package com.contentstudio.app.runtime

import java.io.File
import java.nio.file.Files
import java.nio.file.Path

/**
 * Resolves a workspace-relative file without allowing traversal, sibling-prefix
 * confusion, or symlink redirection. The returned path remains below the root.
 */
internal fun resolveWorkspaceFilePath(
    workspaceRoot: File,
    relativePath: String,
    requireExistingFile: Boolean = true,
): File {
    require(relativePath.isNotBlank()) { "Path file workspace kosong" }
    val root = workspaceRoot.canonicalFile.toPath()
    val relative = Path.of(relativePath)
    require(!relative.isAbsolute) { "Path absolut tidak diizinkan" }
    require(relative.nameCount > 0) { "Path file workspace tidak valid" }
    for (index in 0 until relative.nameCount) {
        val segment = relative.getName(index).toString()
        require(segment.isNotBlank() && segment != "." && segment != "..") {
            "Path traversal tidak diizinkan"
        }
    }

    val candidate = root.resolve(relative).normalize()
    require(candidate != root && candidate.startsWith(root)) {
        "Akses file di luar workspace dilarang"
    }

    var current = root
    for (index in 0 until relative.nameCount) {
        current = current.resolve(relative.getName(index))
        require(!Files.isSymbolicLink(current)) {
            "Akses melalui symbolic link workspace ditolak"
        }
    }

    val canonical = candidate.toFile().canonicalFile
    require(canonical.toPath().startsWith(root)) {
        "Akses file di luar workspace dilarang"
    }
    if (requireExistingFile) {
        require(canonical.isFile) { "File tidak ditemukan" }
    }
    return canonical
}
