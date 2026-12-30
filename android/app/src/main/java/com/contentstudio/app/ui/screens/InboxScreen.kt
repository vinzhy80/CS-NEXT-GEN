package com.contentstudio.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowForward
import androidx.compose.material.icons.outlined.CheckCircleOutline
import androidx.compose.material.icons.outlined.HourglassTop
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.ChatController
import com.contentstudio.app.ui.theme.StudioPalette

@Composable
fun InboxScreen(onOpenCopilot: () -> Unit) {
    val colors = StudioPalette.current
    val messages by ChatController.messages.collectAsState()
    val runningSessionIds by ChatController.runningSessionIds.collectAsState()
    val activeSessionId by ChatController.activeSessionId.collectAsState()
    val lastError by ChatController.errorMessage.collectAsState()
    val pending = messages.mapIndexedNotNull { index, message ->
        val plan = message.actionPlan
        if (plan?.status == "pending") index to plan else null
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(colors.bg)
            .padding(horizontal = 18.dp),
    ) {
        Text(
            "Inbox",
            color = colors.textPrimary,
            fontSize = 23.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(top = 20.dp),
        )
        Text(
            "Persetujuan dan pekerjaan yang membutuhkan perhatian",
            color = colors.textMuted,
            fontSize = 12.sp,
            modifier = Modifier.padding(top = 3.dp, bottom = 20.dp),
        )

        if (pending.isNotEmpty()) {
            Text(
                "MENUNGGU PERSETUJUAN · PERCAKAPAN AKTIF",
                color = colors.textMuted,
                fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = 0.7.sp,
            )
            pending.forEach { (_, plan) ->
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 10.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .background(colors.surface)
                        .clickable(onClick = onOpenCopilot)
                        .padding(13.dp),
                    verticalArrangement = Arrangement.spacedBy(7.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Outlined.HourglassTop, contentDescription = null, tint = colors.accent, modifier = Modifier.size(16.dp))
                        Text(
                            plan.title.ifBlank { "Rencana tindakan" },
                            color = colors.textPrimary,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.weight(1f).padding(start = 8.dp),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Icon(Icons.Outlined.ArrowForward, contentDescription = "Buka Copilot", tint = colors.textMuted, modifier = Modifier.size(15.dp))
                    }
                    if (plan.goal.isNotBlank()) {
                        Text(plan.goal, color = colors.textSecondary, fontSize = 11.sp, lineHeight = 16.sp)
                    }
                    Text(
                        "${plan.steps.size} langkah · Buka Copilot untuk meninjau dan menyetujui",
                        color = colors.textMuted,
                        fontSize = 10.sp,
                    )
                }
            }
        } else {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp, bottom = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Outlined.CheckCircleOutline, contentDescription = null, tint = colors.successText, modifier = Modifier.size(19.dp))
                Text(
                    "Tidak ada persetujuan tertunda pada percakapan aktif.",
                    color = colors.textSecondary,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(start = 9.dp),
                )
            }
        }

        if (runningSessionIds.isNotEmpty()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 12.dp)
                    .clip(RoundedCornerShape(11.dp))
                    .background(colors.surface)
                    .clickable(onClick = onOpenCopilot)
                    .padding(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(Modifier.size(7.dp).clip(CircleShape).background(colors.successText))
                Column(modifier = Modifier.weight(1f).padding(start = 9.dp)) {
                    Text("AI sedang bekerja", color = colors.textPrimary, fontSize = 12.sp, fontWeight = FontWeight.Medium)
                    Text("${runningSessionIds.size} sesi berjalan", color = colors.textMuted, fontSize = 10.sp, modifier = Modifier.padding(top = 2.dp))
                }
                Icon(Icons.Outlined.ArrowForward, contentDescription = "Buka Copilot", tint = colors.textMuted, modifier = Modifier.size(15.dp))
            }
        }

        if (!lastError.isNullOrBlank()) {
            Text(
                "PERLU DIPERIKSA",
                color = colors.dangerText,
                fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = 0.7.sp,
                modifier = Modifier.padding(top = 22.dp, bottom = 8.dp),
            )
            Text(
                lastError.orEmpty(),
                color = colors.textSecondary,
                fontSize = 11.sp,
                lineHeight = 16.sp,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(colors.dangerBg)
                    .clickable(onClick = onOpenCopilot)
                    .padding(12.dp),
            )
        }

        if (activeSessionId.isBlank() && pending.isEmpty() && runningSessionIds.isEmpty()) {
            Spacer(Modifier.weight(1f))
            Text(
                "Inbox menampilkan persetujuan dari percakapan aktif. Buka Copilot untuk melanjutkan pekerjaan.",
                color = colors.textMuted,
                fontSize = 11.sp,
                lineHeight = 16.sp,
                modifier = Modifier.padding(bottom = 22.dp),
            )
        }
    }
}
