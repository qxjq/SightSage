package com.example.sightsage.ui.model

import androidx.compose.ui.graphics.Color

data class Attraction(
    val id: String,
    val name: String,
    val city: String,
    val tag: String,
    val description: String,
    val rating: String,
    val duration: String,
    val glyph: String,
    val startColor: Color,
    val endColor: Color
)

data class ItineraryDay(
    val day: String,
    val title: String,
    val spots: List<Attraction>
)

object AttractionCatalog {
    val guilin = listOf(
        Attraction(
            id = "elephant-trunk",
            name = "象鼻山",
            city = "桂林",
            tag = "城市地标",
            description = "桂林山水的城徽，在漓江与桃花江交汇处看一场日落。",
            rating = "4.8",
            duration = "1.5 小时",
            glyph = "象",
            startColor = Color(0xFF315E4B),
            endColor = Color(0xFF83A78F)
        ),
        Attraction(
            id = "li-river",
            name = "漓江",
            city = "桂林",
            tag = "山水",
            description = "从桂林到阳朔的百里画廊，竹筏与青山倒影相映成趣。",
            rating = "4.9",
            duration = "4 小时",
            glyph = "漓",
            startColor = Color(0xFF2E5972),
            endColor = Color(0xFF7FB6C5)
        ),
        Attraction(
            id = "west-street",
            name = "阳朔西街",
            city = "阳朔",
            tag = "夜游",
            description = "青石板路、桂花糕与街角音乐，适合慢慢逛的夜色小城。",
            rating = "4.6",
            duration = "2 小时",
            glyph = "街",
            startColor = Color(0xFF8B5B46),
            endColor = Color(0xFFD5A477)
        ),
        Attraction(
            id = "longji",
            name = "龙脊梯田",
            city = "桂林",
            tag = "自然",
            description = "层层叠叠的梯田从山脚盘绕到云端，四季都有不同颜色。",
            rating = "4.7",
            duration = "半天",
            glyph = "梯",
            startColor = Color(0xFF536A3C),
            endColor = Color(0xFFB1BC72)
        ),
        Attraction(
            id = "prince-city",
            name = "靖江王城",
            city = "桂林",
            tag = "人文",
            description = "藏在城市中心的明代王府，登独秀峰俯瞰桂林城。",
            rating = "4.5",
            duration = "2 小时",
            glyph = "城",
            startColor = Color(0xFF6C4A3D),
            endColor = Color(0xFFB68A6E)
        ),
        Attraction(
            id = "two-rivers",
            name = "两江四湖",
            city = "桂林",
            tag = "夜游",
            description = "乘船穿过日月双塔与古城水巷，感受灯火里的桂林。",
            rating = "4.6",
            duration = "1.5 小时",
            glyph = "湖",
            startColor = Color(0xFF3C506F),
            endColor = Color(0xFF8FAAC8)
        )
    )

    val national = listOf(
        Attraction(
            id = "west-lake",
            name = "杭州西湖",
            city = "杭州",
            tag = "人文",
            description = "苏堤春晓、断桥残雪，湖山与城市温柔相拥。",
            rating = "4.9",
            duration = "半天",
            glyph = "湖",
            startColor = Color(0xFF426B58),
            endColor = Color(0xFFA3C3AF)
        ),
        Attraction(
            id = "grand-tang",
            name = "大唐不夜城",
            city = "西安",
            tag = "夜游",
            description = "灯火璀璨的盛唐街区，适合穿着汉服慢慢夜游。",
            rating = "4.7",
            duration = "3 小时",
            glyph = "唐",
            startColor = Color(0xFF7B3F37),
            endColor = Color(0xFFD18A62)
        ),
        Attraction(
            id = "kuanzhai",
            name = "宽窄巷子",
            city = "成都",
            tag = "美食",
            description = "盖碗茶、川剧与老成都院落，在巷子里消磨一个下午。",
            rating = "4.6",
            duration = "2 小时",
            glyph = "巷",
            startColor = Color(0xFF6A503D),
            endColor = Color(0xFFC9A47A)
        ),
        Attraction(
            id = "forbidden-city",
            name = "北京故宫",
            city = "北京",
            tag = "人文",
            description = "红墙金瓦与六百年宫城，第一次来北京一定要走一遍。",
            rating = "4.9",
            duration = "半天",
            glyph = "宫",
            startColor = Color(0xFF733D38),
            endColor = Color(0xFFC98A6A)
        ),
        Attraction(
            id = "zhangjiajie",
            name = "张家界国家森林公园",
            city = "张家界",
            tag = "自然",
            description = "奇峰三千、秀水八百，云雾里的石柱像一幅立体山水画。",
            rating = "4.8",
            duration = "1 天",
            glyph = "峰",
            startColor = Color(0xFF3F5C49),
            endColor = Color(0xFF9BB39B)
        ),
        Attraction(
            id = "gulangyu",
            name = "鼓浪屿",
            city = "厦门",
            tag = "海岛",
            description = "老别墅、钢琴声与海风，适合把脚步放慢。",
            rating = "4.7",
            duration = "半天",
            glyph = "屿",
            startColor = Color(0xFF396B73),
            endColor = Color(0xFF93C4C0)
        )
    )

    val all: List<Attraction> = guilin + national

    val cities = listOf(
        "桂林" to Color(0xFF2F6B52),
        "阳朔" to Color(0xFF8B5B46),
        "杭州" to Color(0xFF426B58),
        "西安" to Color(0xFF7B3F37),
        "成都" to Color(0xFF6A503D),
        "北京" to Color(0xFF733D38)
    )

    val themes = listOf("全部", "山水", "人文", "夜游", "自然", "美食", "海岛")

    val itinerary = listOf(
        ItineraryDay(
            day = "Day 1",
            title = "桂林城徽与两江夜色",
            spots = listOf(guilin[0], guilin[4], guilin[5])
        ),
        ItineraryDay(
            day = "Day 2",
            title = "漓江山水到阳朔西街",
            spots = listOf(guilin[1], guilin[2])
        ),
        ItineraryDay(
            day = "Day 3",
            title = "龙脊梯田的云上时光",
            spots = listOf(guilin[3])
        )
    )

    val tips = listOf(
        "清晨的漓江容易起雾，想拍出水墨感建议 7:00 前出发。",
        "阳朔西街晚上更热闹，住宿可以选在西街外一条街，安静许多。",
        "龙脊梯田山路多，穿防滑鞋，预留半天时间慢慢走。"
    )

    val provinceCities: List<Pair<String, List<String>>> = listOf(
        "广西" to listOf("桂林", "阳朔"),
        "浙江" to listOf("杭州"),
        "陕西" to listOf("西安"),
        "四川" to listOf("成都"),
        "北京" to listOf("北京"),
        "湖南" to listOf("张家界"),
        "福建" to listOf("厦门")
    )

    fun provinceOf(city: String): String {
        return provinceCities.firstOrNull { (_, cities) -> city in cities }?.first ?: "其他"
    }
}