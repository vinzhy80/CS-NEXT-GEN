package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VerifiedFreeModelSelectionTest {
    @Test
    fun selectsOnlyExplicitlyVerifiedFreeModelsForRequestedProvider() {
        val models = listOf(
            VerifiedModel("gemini", "paid-model", "Paid Model", free = false),
            VerifiedModel("openrouter", "vendor/model:free", "OpenRouter Model", free = true),
            VerifiedModel("gemini", "gemini-4-flash", "Gemini Flash", free = true),
        )

        val selected = findVerifiedFreeModel(" GEMINI ", models)

        assertEquals("gemini-4-flash", selected?.id)
        assertEquals(true, selected?.free)
    }

    @Test
    fun unknownOrPaidOnlyModelsAreNeverSelectedAsFree() {
        val models = listOf(
            VerifiedModel("groq", "some-model", "Unknown price model"),
            VerifiedModel("cerebras", "trial-model", "Trial model", free = false),
        )

        assertNull(findVerifiedFreeModel("groq", models))
        assertNull(findVerifiedFreeModel("cerebras", models))
        assertNull(findVerifiedFreeModel("missing-provider", models))
        assertNull(findVerifiedFreeModel("", models))
    }

    @Test
    fun providerMatchIsExactAndDoesNotSelectAnotherProvidersFreeModel() {
        val models = listOf(
            VerifiedModel("openrouter", "vendor/model:free", "Free", free = true),
        )

        assertNull(findVerifiedFreeModel("gemini", models))
        assertEquals("vendor/model:free", findVerifiedFreeModel("openrouter", models)?.id)
    }
    @Test
    fun geminiFreeTierCatalogKeepsUnknownProjectBillingAndWarningVisible() {
        val model = hubModelOptionFromFields(
            id = "gemini-3.8-flash",
            label = "Gemini 3.8 Flash",
            free = true,
            autoFree = false,
            billingTierStatus = "unknown",
            billingNote = "Project tier must be checked before manual use.",
            tools = true,
            multimodal = true,
        )

        assertTrue(model.free)
        assertFalse(model.autoFree)
        assertEquals("unknown", model.billingTierStatus)
        assertTrue(model.billingNote.contains("Project tier"))
        assertTrue(model.tools)
        assertTrue(model.multimodal)
    }

}
