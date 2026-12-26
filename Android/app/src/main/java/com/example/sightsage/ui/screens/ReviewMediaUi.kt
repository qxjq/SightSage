package com.example.sightsage.ui.screens

import android.content.Context
import android.graphics.BitmapFactory
import android.net.Uri
import android.provider.OpenableColumns
import android.widget.MediaController
import android.widget.VideoView
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.example.sightsage.domain.model.ReviewDraftMedia
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

const val MAX_REVIEW_ATTACHMENTS = 6

private data class ViewerItem(
    val source: String,
    val mediaType: String,
    val title: String
)

@Composable
fun AttachmentPickerCard(
    title: String,
    hint: String,
    count: Int,
    onPick: () -> Unit
) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onPick),
        color = Color(0xFFF4FAF7),
        shape = RoundedCornerShape(18.dp)
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Surface(
                modifier = Modifier.size(40.dp),
                shape = CircleShape,
                color = Color.White
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(Icons.Default.AttachFile, contentDescription = null, tint = Color(0xFF1E7A57))
                }
            }
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(title, fontWeight = FontWeight.Bold)
                Text(
                    text = hint,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                text = "$count/$MAX_REVIEW_ATTACHMENTS",
                color = Color(0xFF1E7A57),
                fontWeight = FontWeight.Bold
            )
        }
    }
}

@Composable
fun DraftMediaStrip(
    title: String,
    items: List<ReviewDraftMedia>,
    imageLabel: String,
    videoLabel: String,
    onRemove: (ReviewDraftMedia) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(
            text = title,
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold
        )
        LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            items(items, key = { it.uri }) { media ->
                DraftMediaCard(
                    media = media,
                    imageLabel = imageLabel,
                    videoLabel = videoLabel,
                    onRemove = { onRemove(media) }
                )
            }
        }
    }
}

@Composable
fun ReviewAttachments(
    sectionLabel: String,
    imageLabel: String,
    videoLabel: String,
    imageUrls: List<String>,
    videoUrls: List<String>
) {
    var viewer by remember { mutableStateOf<ViewerItem?>(null) }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            text = sectionLabel,
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontWeight = FontWeight.SemiBold
        )
        LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            items(imageUrls, key = { it }) { url ->
                ImageAttachmentCard(
                    source = url,
                    label = imageLabel,
                    onClick = { viewer = ViewerItem(url, ReviewDraftMedia.IMAGE, imageLabel) }
                )
            }
            items(videoUrls, key = { it }) { url ->
                VideoAttachmentCard(
                    label = videoLabel,
                    onClick = { viewer = ViewerItem(url, ReviewDraftMedia.VIDEO, videoLabel) }
                )
            }
        }
    }

    viewer?.let { item ->
        MediaViewerDialog(item = item, onDismiss = { viewer = null })
    }
}

@Composable
private fun DraftMediaCard(
    media: ReviewDraftMedia,
    imageLabel: String,
    videoLabel: String,
    onRemove: () -> Unit
) {
    var viewer by remember { mutableStateOf<ViewerItem?>(null) }

    Box {
        if (media.isImage) {
            ImageAttachmentCard(
                source = media.uri,
                label = imageLabel,
                onClick = { viewer = ViewerItem(media.uri, ReviewDraftMedia.IMAGE, media.displayName) }
            )
        } else {
            VideoAttachmentCard(
                label = media.displayName.ifBlank { videoLabel },
                onClick = { viewer = ViewerItem(media.uri, ReviewDraftMedia.VIDEO, media.displayName) }
            )
        }

        IconButton(
            onClick = onRemove,
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(6.dp)
                .size(28.dp)
                .background(Color.Black.copy(alpha = 0.55f), CircleShape)
        ) {
            Icon(Icons.Default.Close, contentDescription = null, tint = Color.White, modifier = Modifier.size(16.dp))
        }
    }

    viewer?.let { item ->
        MediaViewerDialog(item = item, onDismiss = { viewer = null })
    }
}

@Composable
private fun ImageAttachmentCard(
    source: String,
    label: String,
    onClick: () -> Unit
) {
    ElevatedCard(
        modifier = Modifier
            .width(156.dp)
            .height(116.dp)
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = Color(0xFFF3F6F4))
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            ReviewImage(
                source = source,
                modifier = Modifier.fillMaxSize(),
                contentScale = ContentScale.Crop
            )
            Surface(
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .padding(8.dp),
                shape = RoundedCornerShape(999.dp),
                color = Color.Black.copy(alpha = 0.45f)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Icon(Icons.Default.Image, contentDescription = null, tint = Color.White, modifier = Modifier.size(14.dp))
                    Text(label, color = Color.White, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}

@Composable
private fun VideoAttachmentCard(
    label: String,
    onClick: () -> Unit
) {
    ElevatedCard(
        modifier = Modifier
            .width(156.dp)
            .height(116.dp)
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = Color(0xFF0F1E1A))
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Brush.linearGradient(listOf(Color(0xFF18372D), Color(0xFF0F1E1A))))
                .padding(12.dp)
        ) {
            Column(
                modifier = Modifier.align(Alignment.CenterStart),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Surface(
                    modifier = Modifier.size(34.dp),
                    shape = CircleShape,
                    color = Color.White.copy(alpha = 0.16f)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(Icons.Default.PlayArrow, contentDescription = null, tint = Color.White)
                    }
                }
                Text(
                    text = label,
                    color = Color.White,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    style = MaterialTheme.typography.labelLarge
                )
            }
            Icon(
                Icons.Default.Videocam,
                contentDescription = null,
                tint = Color.White.copy(alpha = 0.85f),
                modifier = Modifier.align(Alignment.TopEnd)
            )
        }
    }
}

@Composable
private fun MediaViewerDialog(
    item: ViewerItem,
    onDismiss: () -> Unit
) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false)
    ) {
        Surface(
            modifier = Modifier
                .fillMaxSize()
                .padding(20.dp),
            shape = RoundedCornerShape(24.dp),
            color = MaterialTheme.colorScheme.surface
        ) {
            Box(modifier = Modifier.fillMaxSize()) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(18.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text(
                        text = item.title,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold
                    )
                    if (item.mediaType == ReviewDraftMedia.IMAGE) {
                        ReviewImage(
                            source = item.source,
                            modifier = Modifier
                                .fillMaxWidth()
                                .weight(1f),
                            contentScale = ContentScale.Fit
                        )
                    } else {
                        VideoPlayer(
                            source = item.source,
                            modifier = Modifier
                                .fillMaxWidth()
                                .weight(1f)
                        )
                    }
                }
                IconButton(
                    onClick = onDismiss,
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(12.dp)
                        .background(Color.Black.copy(alpha = 0.08f), CircleShape)
                ) {
                    Icon(Icons.Default.Close, contentDescription = null)
                }
            }
        }
    }
}

@Composable
private fun ReviewImage(
    source: String,
    modifier: Modifier = Modifier,
    contentScale: ContentScale
) {
    val context = LocalContext.current
    val image by produceState<ImageBitmap?>(initialValue = null, key1 = source) {
        value = loadImageBitmap(context, source)
    }

    if (image != null) {
        Image(
            bitmap = image!!,
            contentDescription = null,
            modifier = modifier,
            contentScale = contentScale
        )
    } else {
        Box(
            modifier = modifier.background(Color(0xFFE7EEEA)),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                Icons.Default.Image,
                contentDescription = null,
                tint = Color(0xFF4F8F77),
                modifier = Modifier.size(26.dp)
            )
        }
    }
}

@Composable
private fun VideoPlayer(
    source: String,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    AndroidView(
        modifier = modifier,
        factory = {
            VideoView(context).apply {
                setMediaController(MediaController(context))
                tag = source
                setVideoURI(Uri.parse(source))
                setOnPreparedListener { mediaPlayer ->
                    mediaPlayer.isLooping = true
                    start()
                }
            }
        },
        update = { videoView ->
            if (videoView.tag != source) {
                videoView.tag = source
                videoView.setVideoURI(Uri.parse(source))
                videoView.start()
            }
        }
    )
}

private suspend fun loadImageBitmap(context: Context, source: String): ImageBitmap? = withContext(Dispatchers.IO) {
    runCatching {
        when {
            source.startsWith("http://") || source.startsWith("https://") -> {
                val connection = (URL(source).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 10_000
                    readTimeout = 10_000
                }
                try {
                    connection.inputStream.use { input ->
                        BitmapFactory.decodeStream(input)?.asImageBitmap()
                    }
                } finally {
                    connection.disconnect()
                }
            }

            else -> {
                context.contentResolver.openInputStream(Uri.parse(source))?.use { input ->
                    BitmapFactory.decodeStream(input)?.asImageBitmap()
                }
            }
        }
    }.getOrNull()
}

fun Context.toReviewDraftMedia(uri: Uri): ReviewDraftMedia? {
    val mimeType = contentResolver.getType(uri).orEmpty()
    val displayName = resolveDisplayName(uri)
    val lowerName = displayName.lowercase(Locale.US)
    val mediaType = when {
        mimeType.startsWith("image/") -> ReviewDraftMedia.IMAGE
        mimeType.startsWith("video/") -> ReviewDraftMedia.VIDEO
        lowerName.endsWith(".jpg") || lowerName.endsWith(".jpeg") || lowerName.endsWith(".png") ||
            lowerName.endsWith(".webp") || lowerName.endsWith(".gif") -> ReviewDraftMedia.IMAGE
        lowerName.endsWith(".mp4") || lowerName.endsWith(".mov") || lowerName.endsWith(".mkv") ||
            lowerName.endsWith(".webm") -> ReviewDraftMedia.VIDEO
        else -> return null
    }
    return ReviewDraftMedia(
        uri = uri.toString(),
        mimeType = mimeType,
        displayName = displayName,
        mediaType = mediaType
    )
}

private fun Context.resolveDisplayName(uri: Uri): String {
    val projection = arrayOf(OpenableColumns.DISPLAY_NAME)
    contentResolver.query(uri, projection, null, null, null)?.use { cursor ->
        val nameIndex = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
        if (nameIndex >= 0 && cursor.moveToFirst()) {
            return cursor.getString(nameIndex).orEmpty().ifBlank { "attachment" }
        }
    }
    return uri.lastPathSegment?.substringAfterLast('/')?.ifBlank { "attachment" } ?: "attachment"
}
