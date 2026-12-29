package com.contentstudio.app

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.core.content.ContextCompat
import kotlinx.coroutines.flow.MutableStateFlow
import com.contentstudio.app.data.StudioSettings
import com.contentstudio.app.runtime.EngineProjectIntentContract
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.runtime.StudioForegroundService
import com.contentstudio.app.ui.screens.AppShell
import com.contentstudio.app.ui.screens.SetupScreen
import com.contentstudio.app.ui.theme.ContentStudioTheme
import com.contentstudio.app.ui.theme.StudioDesignSystem

class MainActivity : ComponentActivity() {

    private val incomingPackageUri = MutableStateFlow<Uri?>(null)
    private val pendingPackageStateKey = "contentstudio.pending_engine_package_uri"

    private val notificationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { _ -> }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Edge-to-edge: status bar & navigation bar transparan adaptif tema OS.
        enableEdgeToEdge()

        val restoredUri = savedInstanceState?.getString(pendingPackageStateKey)?.let(Uri::parse)
        if (restoredUri != null) incomingPackageUri.value = restoredUri else captureEnginePackageIntent(intent)

        StudioSettings.initialize(this)
        // Reset flag berhenti manual saat cold start agar mesin lokal aktif kembali.
        StudioSettings.setRuntimeUserStopped(false)
        requestNotificationPermissionIfNeeded()
        startRuntimeService()
        LinuxRuntimeManager.startSetup(applicationContext)

        setContent {
            ContentStudioTheme {
                val isReady by LinuxRuntimeManager.isReady.collectAsState()
                val packageUri by incomingPackageUri.collectAsState()

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(StudioDesignSystem.BgCanvas)
                ) {
                    // Tidak ada gerbang login paksa: pengguna langsung masuk ke Beranda
                    // setelah bootstrap siap dan dapat memasang API Key kapan saja.
                    if (!isReady) {
                        SetupScreen()
                    } else {
                        AppShell(
                            incomingPackageUri = packageUri,
                            onIncomingPackageHandled = { incomingPackageUri.value = null },
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        captureEnginePackageIntent(intent)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        incomingPackageUri.value?.let { outState.putString(pendingPackageStateKey, it.toString()) }
        super.onSaveInstanceState(outState)
    }

    @Suppress("DEPRECATION")
    private fun captureEnginePackageIntent(sourceIntent: Intent?) {
        val incoming = sourceIntent ?: return
        val uri = when (incoming.action) {
            Intent.ACTION_SEND -> incoming.getParcelableExtra(Intent.EXTRA_STREAM) as? Uri
                ?: incoming.clipData?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.uri
            Intent.ACTION_VIEW -> incoming.data
            else -> null
        } ?: return

        // MIME is only a routing hint. The importer independently validates the
        // bounded JSON payload and its package type/version before creating data.
        val declaredMime = incoming.type
        val providerMime = runCatching { contentResolver.getType(uri) }.getOrNull()
        val displayName = runCatching {
            contentResolver.query(
                uri,
                arrayOf(OpenableColumns.DISPLAY_NAME),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) {
                    cursor.getString(cursor.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME))
                } else null
            }
        }.getOrNull() ?: uri.lastPathSegment
        val acceptedMime = EngineProjectIntentContract.accepts(
            action = incoming.action,
            declaredMime = declaredMime,
            providerMime = providerMime,
            uriScheme = uri.scheme,
            uriDisplayName = displayName,
        )
        if (acceptedMime) incomingPackageUri.value = uri
    }

    override fun onResume() {
        super.onResume()
        // Masuk kembali ke aplikasi: reset flag berhenti manual dan nyalakan ulang service.
        if (StudioSettings.isRuntimeUserStopped()) {
            StudioSettings.setRuntimeUserStopped(false)
            startRuntimeService()
        }
        val userStopped = StudioSettings.isRuntimeUserStopped()
        if (LinuxRuntimeManager.isReady.value && !userStopped) {
            Thread {
                LinuxRuntimeManager.ensureServerRunning(applicationContext)
            }.start()
        }
    }

    private fun startRuntimeService() {
        val intent = Intent(this, StudioForegroundService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent)
        } else {
            startService(intent)
        }
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }
}
