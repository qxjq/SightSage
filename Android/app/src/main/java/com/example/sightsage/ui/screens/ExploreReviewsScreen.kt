@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.example.sightsage.ui.screens

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.sightsage.domain.model.Review
import com.example.sightsage.domain.model.ReviewDraftMedia
import com.example.sightsage.presentation.state.AppUiState
import com.example.sightsage.presentation.strings.AppStrings
import com.example.sightsage.ui.components.PageScaffold
import com.example.sightsage.ui.components.ScreenBackground

@Composable
fun ExploreReviewsScreen(
    onMenuClick: () -> Unit,
    bottomBar: @Composable () -> Unit,
    uiState: AppUiState,
    currentLang: String,
    strings: AppStrings,
    onScopeChange: (String) -> Unit,
    onPeriodChange: (String) -> Unit,
    onQueryChange: (String) -> Unit,
    onRefresh: () -> Unit,
    onAddReview: (title: String, content: String, rating: Int, media: List<ReviewDraftMedia>) -> Unit,
    onDeleteReview: (Int) -> Unit,
    onLikeReview: (Int) -> Unit,
    onClearError: () -> Unit
) {
    var showAddScreen by remember { mutableStateOf(false) }
    val labels = remember(currentLang) { ReviewScreenLabels.forLanguage(currentLang) }

    LaunchedEffect(uiState.reviewScope, uiState.reviewQuery, uiState.reviewPeriod, uiState.accountPhone) {
        if (uiState.accountPhone.isNotBlank()) {
            onRefresh()
        }
    }

    if (showAddScreen) {
        AddReviewScreen(
            labels = labels,
            strings = strings,
            bottomBar = bottomBar,
            onBack = { showAddScreen = false },
            onAdd = { rating, title, content, media ->
                onAddReview(title.trim(), content.trim(), rating, media)
                showAddScreen = false
            }
        )
        return
    }

    PageScaffold(title = strings.reviewsTab, onMenuClick = onMenuClick, bottomBar = bottomBar) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            Box(modifier = Modifier.fillMaxSize()) {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(top = padding.calculateTopPadding()),
                    contentPadding = PaddingValues(
                        start = 16.dp,
                        end = 16.dp,
                        top = 10.dp,
                        bottom = padding.calculateBottomPadding() + 96.dp
                    ),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    item {
                        SearchAndFilterCard(
                            labels = labels,
                            query = uiState.reviewQuery,
                            period = uiState.reviewPeriod,
                            onQueryChange = {
                                onClearError()
                                onQueryChange(it)
                            },
                            onPeriodChange = {
                                onClearError()
                                onPeriodChange(it)
                            }
                        )
                    }

                    item {
                        TravelHeroCard(
                            labels = labels,
                            scope = uiState.reviewScope,
                            onScopeChange = {
                                onClearError()
                                onScopeChange(it)
                            }
                        )
                    }

                    if (!uiState.reviewsErrorMessage.isNullOrBlank()) {
                        item {
                            Surface(
                                shape = RoundedCornerShape(18.dp),
                                color = MaterialTheme.colorScheme.error.copy(alpha = 0.10f)
                            ) {
                                Text(
                                    text = uiState.reviewsErrorMessage.orEmpty(),
                                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                                    color = MaterialTheme.colorScheme.error
                                )
                            }
                        }
                    }

                    item {
                        SectionHeader(
                            title = if (uiState.reviewScope == "mine") labels.myReviews else labels.popularReviews,
                            subtitle = when (uiState.reviewPeriod) {
                                "day" -> labels.today
                                "week" -> labels.thisWeek
                                else -> labels.allTime
                            }
                        )
                    }

                    if (uiState.reviewsLoading) {
                        item { LoadingCard(labels = labels) }
                    } else if (uiState.reviews.isEmpty()) {
                        item { EmptyReviewsCard(scope = uiState.reviewScope, labels = labels) }
                    } else {
                        items(uiState.reviews, key = { it.id }) { review ->
                            ReviewCard(
                                review = review,
                                labels = labels,
                                isMine = review.userPhone == uiState.accountPhone,
                                onDelete = { onDeleteReview(review.id) },
                                onLike = { onLikeReview(review.id) }
                            )
                        }
                    }
                }

                Surface(
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(end = 18.dp, bottom = padding.calculateBottomPadding() + 14.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .clickable { showAddScreen = true },
                    color = Color(0xFF1E7A57),
                    shadowElevation = 10.dp
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 18.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Icon(Icons.Default.Add, contentDescription = null, tint = Color.White)
                        Text(labels.writeReview, color = Color.White, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}

@Composable
private fun TravelHeroCard(labels: ReviewScreenLabels, scope: String, onScopeChange: (String) -> Unit) {
    ElevatedCard(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(
                    Brush.verticalGradient(
                        listOf(Color(0xFFF4FAF7), Color(0xFFFFFFFF))
                    )
                )
                .padding(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(labels.heroTitle, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Text(
                labels.heroSubtitle,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                ScopeChip(label = labels.popularTab, selected = scope == "hot", onClick = { onScopeChange("hot") })
                ScopeChip(label = labels.myTab, selected = scope == "mine", onClick = { onScopeChange("mine") })
            }
        }
    }
}

@Composable
private fun SearchAndFilterCard(
    labels: ReviewScreenLabels,
    query: String,
    period: String,
    onQueryChange: (String) -> Unit,
    onPeriodChange: (String) -> Unit
) {
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = onQueryChange,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text(labels.searchPlaceholder) },
                singleLine = true,
                shape = RoundedCornerShape(18.dp),
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = Color(0xFF1E7A57),
                    unfocusedBorderColor = Color(0xFF4F8F77),
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface
                )
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                PeriodChip(label = labels.today, selected = period == "day", onClick = { onPeriodChange("day") })
                PeriodChip(label = labels.thisWeek, selected = period == "week", onClick = { onPeriodChange("week") })
                PeriodChip(label = labels.all, selected = period == "all", onClick = { onPeriodChange("all") })
            }
        }
    }
}

@Composable
private fun ScopeChip(label: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .clickable(onClick = onClick),
        color = if (selected) Color(0xFF1E7A57) else MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(999.dp),
        border = androidx.compose.foundation.BorderStroke(
            1.dp,
            if (selected) Color(0xFF1E7A57) else MaterialTheme.colorScheme.outline.copy(alpha = 0.25f)
        )
    ) {
        Text(
            text = label,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 9.dp),
            color = if (selected) Color.White else MaterialTheme.colorScheme.onSurface,
            fontWeight = FontWeight.SemiBold
        )
    }
}

@Composable
private fun PeriodChip(label: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .clickable(onClick = onClick),
        color = if (selected) Color(0xFFE3F3EB) else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f),
        shape = RoundedCornerShape(999.dp)
    ) {
        Text(
            text = label,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
            color = if (selected) Color(0xFF1E7A57) else MaterialTheme.colorScheme.onSurfaceVariant,
            fontWeight = FontWeight.SemiBold
        )
    }
}

@Composable
private fun SectionHeader(title: String, subtitle: String) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun LoadingCard(labels: ReviewScreenLabels) {
    Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface) {
        Text(
            text = labels.loading,
            modifier = Modifier.padding(18.dp),
            style = MaterialTheme.typography.bodyMedium
        )
    }
}

@Composable
private fun EmptyReviewsCard(scope: String, labels: ReviewScreenLabels) {
    ElevatedCard(
        shape = RoundedCornerShape(22.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(22.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                text = if (scope == "mine") labels.emptyMineTitle else labels.emptyHotTitle,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold
            )
            Text(
                text = if (scope == "mine") labels.emptyMineDesc else labels.emptyHotDesc,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun AddReviewScreen(
    labels: ReviewScreenLabels,
    strings: AppStrings,
    bottomBar: @Composable () -> Unit,
    onBack: () -> Unit,
    onAdd: (rating: Int, title: String, content: String, media: List<ReviewDraftMedia>) -> Unit
) {
    val context = LocalContext.current
    var rating by remember { mutableIntStateOf(5) }
    var title by rememberSaveable { mutableStateOf("") }
    var content by rememberSaveable { mutableStateOf("") }
    var selectedMedia by remember { mutableStateOf(emptyList<ReviewDraftMedia>()) }
    val scrollState = rememberScrollState()
    val pickerLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        selectedMedia = (selectedMedia + uris.mapNotNull { context.toReviewDraftMedia(it) })
            .distinctBy { it.uri }
            .take(MAX_REVIEW_ATTACHMENTS)
    }

    PageScaffold(title = strings.addReviewTitle, onMenuClick = onBack, bottomBar = bottomBar) { padding ->
        ScreenBackground(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(top = padding.calculateTopPadding())
                    .verticalScroll(scrollState)
                    .padding(horizontal = 16.dp, vertical = 16.dp)
                    .padding(bottom = padding.calculateBottomPadding() + 8.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                ElevatedCard(
                    shape = RoundedCornerShape(24.dp),
                    colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
                ) {
                    Column(
                        modifier = Modifier.padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        Text(labels.addTitle, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Text(labels.addSubtitle, color = MaterialTheme.colorScheme.onSurfaceVariant)

                        Row(
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            (1..5).forEach { index ->
                                val selected = index <= rating
                                Surface(
                                    modifier = Modifier
                                        .size(40.dp)
                                        .clip(CircleShape)
                                        .clickable { rating = index },
                                    shape = CircleShape,
                                    color = if (selected) Color(0xFFFFF3D6) else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)
                                ) {
                                    Box(contentAlignment = Alignment.Center) {
                                        Text(if (selected) "\u2605" else "\u2606", color = Color(0xFFFFB200), fontSize = 18.sp)
                                    }
                                }
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("$rating/5", fontWeight = FontWeight.Bold)
                        }

                        OutlinedTextField(
                            value = title,
                            onValueChange = { if (it.length <= 60) title = it },
                            label = { Text(labels.titleField) },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(16.dp)
                        )

                        OutlinedTextField(
                            value = content,
                            onValueChange = { if (it.length <= 600) content = it },
                            label = { Text(labels.contentField) },
                            modifier = Modifier.fillMaxWidth(),
                            minLines = 5,
                            shape = RoundedCornerShape(16.dp)
                        )

                        AttachmentPickerCard(
                            title = labels.attachmentsTitle,
                            hint = labels.attachmentsHint,
                            count = selectedMedia.size,
                            onPick = { pickerLauncher.launch(arrayOf("image/*", "video/*")) }
                        )

                        if (selectedMedia.isNotEmpty()) {
                            DraftMediaStrip(
                                title = labels.selectedMedia,
                                items = selectedMedia,
                                imageLabel = labels.imageLabel,
                                videoLabel = labels.videoLabel,
                                onRemove = { media ->
                                    selectedMedia = selectedMedia.filterNot { item -> item.uri == media.uri }
                                }
                            )
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            TextButton(onClick = onBack, modifier = Modifier.weight(1f)) {
                                Text(labels.cancel)
                            }
                            Button(
                                onClick = {
                                    if (title.isNotBlank() && content.isNotBlank()) {
                                        onAdd(rating, title, content, selectedMedia)
                                    }
                                },
                                enabled = title.isNotBlank() && content.isNotBlank(),
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(16.dp)
                            ) {
                                Text(labels.post)
                            }
                        }
                    }
                }
            }
        }
    }
}

private data class ReviewScreenLabels(
    val heroTitle: String,
    val heroSubtitle: String,
    val popularTab: String,
    val myTab: String,
    val searchPlaceholder: String,
    val popularReviews: String,
    val myReviews: String,
    val today: String,
    val thisWeek: String,
    val all: String,
    val allTime: String,
    val writeReview: String,
    val loading: String,
    val emptyHotTitle: String,
    val emptyHotDesc: String,
    val emptyMineTitle: String,
    val emptyMineDesc: String,
    val addTitle: String,
    val addSubtitle: String,
    val titleField: String,
    val contentField: String,
    val attachmentsTitle: String = "\u4e0a\u4f20\u56fe\u7247/\u89c6\u9891",
    val attachmentsHint: String = "\u652f\u6301\u9009\u62e9\u56fe\u7247\u6216\u89c6\u9891\uff0c\u6700\u591a 6 \u4e2a\u9644\u4ef6\u3002",
    val selectedMedia: String = "\u5df2\u9009\u9644\u4ef6",
    val attachmentsSection: String = "\u9644\u4ef6",
    val imageLabel: String = "\u56fe\u7247",
    val videoLabel: String = "\u89c6\u9891",
    val cancel: String,
    val post: String,
    val myReviewBadge: String,
    val travelerBadge: String,
    val matchLabel: String,
    val deleteTitle: String,
    val deleteMessage: String,
    val deleteAction: String,
) {
    companion object {
        fun forLanguage(language: String): ReviewScreenLabels {
            return if (language == "zh") {
                ReviewScreenLabels(
                    heroTitle = "旅行评价广场",
                    heroSubtitle = "先搜索最相关的游玩体验，再查看今日、本周和热门评价。",
                    popularTab = "热门评价",
                    myTab = "我的评价",
                    searchPlaceholder = "搜索最相符的评论、标题或游客",
                    popularReviews = "热门评价",
                    myReviews = "我的评价",
                    today = "今日",
                    thisWeek = "本周",
                    all = "全部",
                    allTime = "全部时间",
                    writeReview = "写评价",
                    loading = "正在加载评价...",
                    emptyHotTitle = "暂时没有匹配的评价",
                    emptyHotDesc = "可以换一个关键词，或者切换时间范围继续查看。",
                    emptyMineTitle = "你还没有发布评价",
                    emptyMineDesc = "分享路线建议、拍照点和餐饮体验，让下一位游客少走弯路。",
                    addTitle = "分享你的旅行感受",
                    addSubtitle = "写下值得打卡的景点、避坑建议和沿途体验，帮助更多游客做决定。",
                    titleField = "标题",
                    contentField = "评价内容",
                    cancel = "取消",
                    post = "发布",
                    myReviewBadge = "我的评价",
                    travelerBadge = "游客点评",
                    matchLabel = "匹配关键词",
                    deleteTitle = "删除这条评价？",
                    deleteMessage = "删除后，这条评价将不再出现在公开列表中。",
                    deleteAction = "删除"
                )
            } else {
                ReviewScreenLabels(
                    heroTitle = "Travel Review Hub",
                    heroSubtitle = "Search first, then browse what travelers are discussing today, this week, or overall.",
                    popularTab = "Popular",
                    myTab = "My Reviews",
                    searchPlaceholder = "Search matching reviews, titles, or travelers",
                    popularReviews = "Popular Reviews",
                    myReviews = "My Reviews",
                    today = "Today",
                    thisWeek = "This Week",
                    all = "All",
                    allTime = "All Time",
                    writeReview = "Write Review",
                    loading = "Loading reviews...",
                    emptyHotTitle = "No matching reviews were found.",
                    emptyHotDesc = "Try a different keyword or switch the time filter.",
                    emptyMineTitle = "You have not posted any reviews yet.",
                    emptyMineDesc = "Share your route tips, photo spots, and dining experiences.",
                    addTitle = "Share your travel notes",
                    addSubtitle = "Tell others what was worth visiting, what to avoid, and add photos or videos for context.",
                    titleField = "Title",
                    contentField = "Review",
                    attachmentsTitle = "Upload photos/videos",
                    attachmentsHint = "Pick images or videos, up to 6 attachments.",
                    selectedMedia = "Selected Media",
                    attachmentsSection = "Attachments",
                    imageLabel = "Image",
                    videoLabel = "Video",
                    cancel = "Cancel",
                    post = "Post",
                    myReviewBadge = "My Review",
                    travelerBadge = "Traveler Note",
                    matchLabel = "Best match",
                    deleteTitle = "Delete this review?",
                    deleteMessage = "This action removes it from the public review list.",
                    deleteAction = "Delete"
                )
            }
        }
    }
}

@Composable
private fun ReviewCard(
    review: Review,
    labels: ReviewScreenLabels,
    isMine: Boolean,
    onDelete: () -> Unit,
    onLike: () -> Unit
) {
    var showConfirmDelete by remember { mutableStateOf(false) }

    ElevatedCard(
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.elevatedCardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .size(46.dp)
                        .clip(CircleShape)
                        .background(Brush.linearGradient(listOf(Color(0xFFE5F3EA), Color(0xFFD4ECDD))))
                ) {
                    Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                        Text(review.userName.take(1).uppercase(), fontWeight = FontWeight.Black, color = Color(0xFF1E7A57))
                    }
                }
                Spacer(modifier = Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(review.userName, fontWeight = FontWeight.Bold)
                    Text(
                        review.createdAt.take(10),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (isMine) {
                    IconButton(onClick = { showConfirmDelete = true }) {
                        Icon(
                            Icons.Default.Delete,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.error.copy(alpha = 0.75f)
                        )
                    }
                }
            }

            Text(review.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
            Text(
                review.content,
                style = MaterialTheme.typography.bodyMedium,
                maxLines = 4,
                overflow = TextOverflow.Ellipsis
            )

            if (review.imageUrls.isNotEmpty() || review.videoUrls.isNotEmpty()) {
                ReviewAttachments(
                    sectionLabel = labels.attachmentsSection,
                    imageLabel = labels.imageLabel,
                    videoLabel = labels.videoLabel,
                    imageUrls = review.imageUrls,
                    videoUrls = review.videoUrls
                )
            }

            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("\u2605".repeat(review.rating), color = Color(0xFFFFB200), fontSize = 14.sp)
                Surface(
                    shape = RoundedCornerShape(999.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)
                ) {
                    Text(
                        text = if (isMine) labels.myReviewBadge else labels.travelerBadge,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        style = MaterialTheme.typography.labelMedium
                    )
                }
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .clickable(onClick = onLike),
                    shape = RoundedCornerShape(999.dp),
                    color = Color(0xFFFFF0F0)
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Icon(
                            Icons.Default.Favorite,
                            contentDescription = null,
                            tint = Color(0xFFD84C5A),
                            modifier = Modifier.size(18.dp)
                        )
                        Text("${review.likes}", color = Color(0xFFD84C5A), fontWeight = FontWeight.Bold)
                    }
                }
                Spacer(modifier = Modifier.weight(1f))
                Text(
                    text = "${labels.matchLabel}: ${review.title.take(24)}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }

    if (showConfirmDelete) {
        AlertDialog(
            onDismissRequest = { showConfirmDelete = false },
            title = { Text(labels.deleteTitle) },
            text = { Text(labels.deleteMessage) },
            confirmButton = {
                TextButton(onClick = {
                    onDelete()
                    showConfirmDelete = false
                }) {
                    Text(labels.deleteAction, color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(onClick = { showConfirmDelete = false }) {
                    Text(labels.cancel)
                }
            }
        )
    }
}
