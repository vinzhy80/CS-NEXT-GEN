package com.contentstudio.app.ui.fresh

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Movie
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Workspaces
import androidx.compose.material3.Divider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Ink = Color(0xFF111315)
private val Panel = Color(0xFF1A1D20)
private val Line = Color(0xFF303438)
private val Muted = Color(0xFF92999F)
private val Paper = Color(0xFFE9ECEE)

private data class ChatLine(val text: String, val fromUser: Boolean)

@Composable
fun FreshStudioApp() {
    MaterialTheme(colorScheme = darkColorScheme(
        background = Ink, surface = Panel, primary = Paper,
        onBackground = Paper, onSurface = Paper, onPrimary = Ink
    )) {
        var destination by remember { mutableStateOf(1) }
        Scaffold(
            containerColor = Ink,
            bottomBar = {
                NavigationBar(containerColor = Panel, contentColor = Paper) {
                    NavigationBarItem(
                        selected = destination == 0,
                        onClick = { destination = 0 },
                        icon = { Icon(Icons.Outlined.Workspaces, contentDescription = "Workspace") },
                        label = { Text("Workspace") }
                    )
                    NavigationBarItem(
                        selected = destination == 1,
                        onClick = { destination = 1 },
                        icon = { Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = "Conversation") },
                        label = { Text("Conversation") }
                    )
                    NavigationBarItem(
                        selected = destination == 2,
                        onClick = { destination = 2 },
                        icon = { Icon(Icons.Outlined.Movie, contentDescription = "Studio") },
                        label = { Text("Studio") }
                    )
                }
            }
        ) { padding ->
            when (destination) {
                0 -> WorkspaceScreen(Modifier.padding(padding))
                1 -> ConversationScreen(Modifier.padding(padding))
                else -> StudioScreen(Modifier.padding(padding))
            }
        }
    }
}

@Composable
private fun TopBar(title: String, detail: String) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 16.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, color = Paper, fontSize = 21.sp, fontWeight = FontWeight.SemiBold)
            Text(detail, color = Muted, fontSize = 12.sp)
        }
        IconButton(onClick = {}) { Icon(Icons.Outlined.Settings, "Settings", tint = Muted) }
    }
}

@Composable
private fun ConversationScreen(modifier: Modifier = Modifier) {
    val messages = remember { mutableStateListOf<ChatLine>() }
    var draft by remember { mutableStateOf("") }
    Column(modifier.fillMaxSize().background(Ink)) {
        TopBar("Conversation", "Ruang kerja bersama AI")
        Divider(color = Line)
        Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Outlined.AutoAwesome, null, tint = Muted, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(8.dp))
            Text("AI runtime belum tersambung", color = Muted, fontSize = 12.sp)
        }
        if (messages.isEmpty()) {
            Column(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 24.dp), verticalArrangement = Arrangement.Center) {
                Text("Mulai dari hasil yang ingin dibuat.", color = Paper, fontSize = 27.sp, lineHeight = 34.sp, fontWeight = FontWeight.Medium)
                Spacer(Modifier.height(12.dp))
                Text("Ceritakan ide, unggah referensi, atau jelaskan bahan yang sudah ada. Tahapan produksi akan mengikuti kebutuhan konten—bukan formulir yang kaku.", color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
                Spacer(Modifier.height(24.dp))
                Surface(color = Panel, shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp)) {
                        Text("PREVIEW", color = Muted, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.4.sp)
                        Spacer(Modifier.height(10.dp))
                        Box(Modifier.fillMaxWidth().height(116.dp).background(Color(0xFF24292D), RoundedCornerShape(10.dp)), contentAlignment = Alignment.Center) {
                            Text("Area preview konten", color = Muted, fontSize = 13.sp)
                        }
                        Spacer(Modifier.height(10.dp))
                        Text("Preview akan muncul saat materi atau hasil produksi tersedia.", color = Muted, fontSize = 12.sp)
                    }
                }
            }
        } else {
            LazyColumn(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(messages) { message ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (message.fromUser) Arrangement.End else Arrangement.Start) {
                        Surface(color = if (message.fromUser) Color(0xFF30363A) else Panel, shape = RoundedCornerShape(16.dp)) {
                            Text(message.text, Modifier.padding(14.dp), color = Paper, fontSize = 14.sp)
                        }
                    }
                }
            }
        }
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)
                .background(Panel, RoundedCornerShape(22.dp)).padding(start = 16.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(Icons.Outlined.Add, "Tambah bahan", tint = Muted)
            Spacer(Modifier.width(10.dp))
            BasicTextField(
                value = draft, onValueChange = { draft = it },
                modifier = Modifier.weight(1f),
                textStyle = androidx.compose.ui.text.TextStyle(color = Paper, fontSize = 14.sp),
                decorationBox = { inner ->
                    if (draft.isEmpty()) Text("Tulis ide atau instruksi…", color = Muted, fontSize = 14.sp)
                    inner()
                }
            )
            IconButton(onClick = { if (draft.isNotBlank()) { messages.add(ChatLine(draft.trim(), true)); draft = "" } }) {
                Icon(Icons.Outlined.Send, "Kirim", tint = Paper)
            }
        }
    }
}

@Composable
private fun WorkspaceScreen(modifier: Modifier = Modifier) {
    Column(modifier.fillMaxSize().background(Ink)) {
        TopBar("Workspace", "Identitas dan arah kreatif")
        Divider(color = Line)
        Column(Modifier.padding(20.dp)) {
            Text("Core DNA", color = Paper, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text("Identitas, niche, audiens, positioning, prinsip editorial, dan batasan. Perubahan membutuhkan persetujuan.", color = Muted, fontSize = 13.sp, lineHeight = 20.sp)
            Spacer(Modifier.height(24.dp))
            Text("Creative DNA", color = Paper, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text("Preferensi kreatif berkembang dari arahan dan referensi tanpa mengunci variasi konten.", color = Muted, fontSize = 13.sp, lineHeight = 20.sp)
        }
    }
}

@Composable
private fun StudioScreen(modifier: Modifier = Modifier) {
    Column(modifier.fillMaxSize().background(Ink)) {
        TopBar("Studio", "Ruang visual dan penyuntingan")
        Divider(color = Line)
        Column(Modifier.fillMaxSize().padding(20.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(Icons.Outlined.Movie, null, tint = Muted, modifier = Modifier.size(36.dp))
            Spacer(Modifier.height(12.dp))
            Text("Editor engine belum terhubung", color = Paper, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text("Timeline dan render akan diaktifkan melalui Concat. Tidak ada editor pengganti atau hasil render palsu.", color = Muted, fontSize = 13.sp, lineHeight = 20.sp)
        }
    }
}
