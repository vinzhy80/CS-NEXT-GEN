package com.contentstudio.app.runtime

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EngineProjectIntentContractTest {
    private val customMime = EngineProjectPackageContract.MIME_TYPE

    @Test
    fun acceptsWebShareUsingTheExactPackageMime() {
        assertTrue(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_SEND,
                declaredMime = customMime,
                providerMime = null,
                uriScheme = "content",
            ),
        )
    }

    @Test
    fun acceptsCustomMimeFromTheContentProviderWhenDeclaredMimeIsGeneric() {
        assertTrue(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_SEND,
                declaredMime = "application/octet-stream",
                providerMime = customMime,
                uriScheme = "content",
            ),
        )
    }

    @Test
    fun acceptsFileManagerViewForCustomAndGenericJsonMime() {
        assertTrue(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = "application/json",
                providerMime = null,
                uriScheme = "content",
            ),
        )
        assertTrue(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = null,
                providerMime = customMime,
                uriScheme = "content",
            ),
        )
    }

    @Test
    fun rejectsUnsupportedActionsMimeTypesAndNonContentUris() {
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = "android.intent.action.EDIT",
                declaredMime = customMime,
                providerMime = customMime,
                uriScheme = "content",
            ),
        )
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_SEND,
                declaredMime = "application/json",
                providerMime = "application/json",
                uriScheme = "content",
            ),
        )
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = customMime,
                providerMime = null,
                uriScheme = "file",
            ),
        )
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = null,
                providerMime = "application/octet-stream",
                uriScheme = "content",
            ),
        )
    }

    @Test
    fun acceptsFileManagerViewForCsprojectWhenProviderUsesGenericBinaryMime() {
        assertTrue(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = "application/octet-stream",
                providerMime = "application/octet-stream",
                uriScheme = "content",
                uriDisplayName = "content-studio-project.csproject",
            ),
        )
    }

    @Test
    fun rejectsGenericBinaryFilesWithoutCsprojectExtensionOrWithConflictingMime() {
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = "application/octet-stream",
                providerMime = "application/octet-stream",
                uriScheme = "content",
                uriDisplayName = "unrelated.bin",
            ),
        )
        assertFalse(
            EngineProjectIntentContract.accepts(
                action = EngineProjectIntentContract.ACTION_VIEW,
                declaredMime = "image/png",
                providerMime = "image/png",
                uriScheme = "content",
                uriDisplayName = "content-studio-project.csproject",
            ),
        )
    }
}
