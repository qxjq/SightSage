"""tools.weather"""
from __future__ import annotations

import httpx

# ── Shared imports, constants, and base types ──
from ._common import *
from ..amap_client import AmapServiceClient


class WeatherTool:
    name = "weather_tool"

    WEATHER_CODES = {
        0: "晴",
        1: "大体晴朗",
        2: "局部多云",
        3: "阴",
        45: "有雾",
        48: "雾凇",
        51: "毛毛雨",
        53: "小雨",
        61: "小雨",
        63: "中雨",
        65: "大雨",
        71: "小雪",
        73: "中雪",
        75: "大雪",
        80: "阵雨",
        95: "雷雨",
    }

    def __init__(self) -> None:
        self.amap_service_client = AmapServiceClient()
        # 地理编码缓存：地名 → (lat, lng, display_name)  —— 城市坐标不变，永不过期
        self._geo_cache: dict[str, tuple[float, float, str]] = {}
        # 天气预报缓存：key → (data, expiry_timestamp), TTL 1 小时
        self._forecast_cache: dict[str, tuple[dict[str, Any], float]] = {}
        self._forecast_cache_ttl: float = 3600.0

    def run(
        self,
        location_status: LocationStatus,
        location: dict[str, Any] | str | None,
        date_hint: str = "",
    ) -> ToolResult:
        """查询天气。

        Args:
            location_status: GPS/定位状态
            location: 位置名称（dict 或字符串）
            date_hint: 日期提示，"" = 今天, "tomorrow" = 明天, "multi_day" = 近几天
        """
        display_name = self._display_name(location_status, location)
        # 修复：确保 display_name 反映用户指定的位置而非只显示当前 GPS
        if isinstance(location, str) and location.strip():
            display_name = location.strip()

        # 高德天气只返回当前天气，不支持下一天/多日预报。
        # 当用户明确请求明天/多日/昨天天气时，跳过 MCP 直接用 open-meteo。
        if not date_hint:
            mcp_payload = self.amap_service_client.weather(
                lat=location_status.lat,
                lng=location_status.lng,
                location_name=display_name,
            )
            if mcp_payload and str(mcp_payload.get("summary") or "").strip():
                summary = str(mcp_payload.get("summary") or "").strip()
                return ToolResult(
                    self.name,
                    True,
                    summary,
                    data=mcp_payload,
                    sources=[{"source": "amap_weather", "type": "weather", "attraction_name": display_name}],
                )

        try:
            if location_status.coord_text() and not (isinstance(location, str) and location.strip()):
                # 有 GPS 坐标且未指定其他位置 → 直接用 GPS 坐标
                lat = location_status.lat
                lng = location_status.lng
            else:
                # 查地理编码缓存
                geo_key = display_name or DEFAULT_CITY
                if geo_key in self._geo_cache:
                    lat, lng, display_name = self._geo_cache[geo_key]
                else:
                    geo = self._get_json(
                        "https://geocoding-api.open-meteo.com/v1/search",
                        {"name": display_name or DEFAULT_CITY, "count": 1, "language": "zh", "format": "json"},
                    )
                    items = geo.get("results") or []
                    if not items:
                        return ToolResult(self.name, False, f"没有找到「{display_name or DEFAULT_CITY}」的天气坐标。")
                    lat = items[0]["latitude"]
                    lng = items[0]["longitude"]
                    display_name = str(items[0].get("name") or display_name or DEFAULT_CITY)
                    self._geo_cache[geo_key] = (lat, lng, display_name)

            # 查预报缓存
            import time as _time
            cache_key = f"{lat:.3f}_{lng:.3f}_{date_hint}"
            now_ts = _time.time()
            if cache_key in self._forecast_cache:
                cached_data, expiry = self._forecast_cache[cache_key]
                if now_ts < expiry:
                    return ToolResult(
                        self.name, True, cached_data["summary"],
                        data=cached_data,
                        sources=[{"source": "open_meteo", "type": "weather", "attraction_name": display_name, "cached": True}],
                    )

            # 构建 forecast 参数：始终获取 current，按需获取 daily
            forecast_params: dict[str, Any] = {
                "latitude": lat,
                "longitude": lng,
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "timezone": "auto",
            }
            if date_hint in ("tomorrow", "multi_day", "yesterday"):
                forecast_params["daily"] = (
                    "temperature_2m_max,temperature_2m_min,weather_code,"
                    "precipitation_probability_max"
                )
                forecast_params["forecast_days"] = 3 if date_hint == "multi_day" else 2

            forecast = self._get_json(
                "https://api.open-meteo.com/v1/forecast",
                forecast_params,
            )

            # 当前天气
            current = forecast.get("current", {})
            code = int(current.get("weather_code") or 0)
            weather_text = self.WEATHER_CODES.get(code, "天气未知")
            temperature = current.get("temperature_2m")
            wind_speed = current.get("wind_speed_10m")
            advice = self._advice(code)

            # 构建 summary
            if date_hint == "tomorrow":
                summary = self._build_tomorrow_summary(
                    display_name, forecast, weather_text, temperature
                )
            elif date_hint == "multi_day":
                summary = self._build_multi_day_summary(
                    display_name, forecast, weather_text, temperature
                )
            elif date_hint == "yesterday":
                summary = self._build_yesterday_summary(
                    display_name, forecast, weather_text, temperature
                )
            else:
                summary = f"{display_name} 当前 {weather_text}，约 {temperature}°C。{advice}"

            result_data = {
                "summary": summary,
                "display_name": display_name,
                "weather_text": weather_text,
                "temperature_c": temperature,
                "wind_speed_kmh": wind_speed,
                "advice": advice,
                "location": display_name,
                "date_hint": date_hint,
            }
            # 写入预报缓存
            self._forecast_cache[cache_key] = (result_data, now_ts + self._forecast_cache_ttl)

            return ToolResult(
                self.name,
                True,
                summary,
                data=result_data,
                sources=[{"source": "open_meteo", "type": "weather", "attraction_name": display_name}],
            )
        except Exception:
            return ToolResult(self.name, False, "天气服务暂时不可用。")

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        full_url = f"{url}?{urllib.parse.urlencode(params)}"
        with httpx.Client(timeout=WEATHER_TIMEOUT_SECONDS, headers={"User-Agent": "SightSage/1.0"}) as client:
            response = client.get(full_url)
            response.raise_for_status()
            return response.json()

    def _display_name(self, location_status: LocationStatus, location: dict[str, Any] | str | None) -> str:
        if isinstance(location, dict):
            for key in ("poi", "name", "full_address", "address"):
                value = str(location.get(key) or "").strip()
                if value:
                    return value
        if isinstance(location, str) and location.strip() and "," not in location:
            return location.strip()
        return location_status.display_name or location_status.search_anchor or DEFAULT_CITY

    def _advice(self, code: int) -> str:
        if code in {51, 53, 61, 63, 65, 80, 95}:
            return "有降水风险，建议带伞。"
        if code in {71, 73, 75}:
            return "有降雪风险，注意保暖和路面湿滑。"
        if code in {45, 48}:
            return "能见度可能受影响，出行时注意安全。"
        return "整体适合出行，出发前可再确认一次实时变化。"

    def _build_tomorrow_summary(
        self,
        display_name: str,
        forecast: dict[str, Any],
        current_weather: str,
        current_temp: float | None,
    ) -> str:
        """构建明天天气摘要。"""
        daily = forecast.get("daily", {})
        times = daily.get("time", [])
        codes = daily.get("weather_code", [])
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])
        precip = daily.get("precipitation_probability_max", [])

        if len(times) < 2 or len(codes) < 2:
            # 无明天数据，回退到当前天气
            return f"{display_name} 当前 {current_weather}，约 {current_temp}°C。{self._advice(int(current_temp or 0))}"

        tomorrow_code = int(codes[1]) if len(codes) > 1 else 0
        tomorrow_weather = self.WEATHER_CODES.get(tomorrow_code, "天气未知")
        tomorrow_max = temps_max[1] if len(temps_max) > 1 else None
        tomorrow_min = temps_min[1] if len(temps_min) > 1 else None
        tomorrow_precip = precip[1] if len(precip) > 1 else None

        parts = [f"{display_name} 明天（{times[1]}）{tomorrow_weather}"]
        if tomorrow_max is not None and tomorrow_min is not None:
            parts.append(f"气温 {tomorrow_min:.0f}°C ~ {tomorrow_max:.0f}°C")
        if tomorrow_precip is not None:
            parts.append(f"降水概率 {tomorrow_precip:.0f}%")
        parts.append(self._advice(tomorrow_code))
        return "，".join(parts) + "。"

    def _build_multi_day_summary(
        self,
        display_name: str,
        forecast: dict[str, Any],
        current_weather: str,
        current_temp: float | None,
    ) -> str:
        """构建近几天天气摘要。"""
        daily = forecast.get("daily", {})
        times = daily.get("time", [])
        codes = daily.get("weather_code", [])
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])
        precip = daily.get("precipitation_probability_max", [])

        if not times:
            return f"{display_name} 当前 {current_weather}，约 {current_temp}°C。{self._advice(int(current_temp or 0))}"

        day_lines = []
        day_labels = ["今天", "明天", "后天"]
        for i in range(min(len(times), len(day_labels))):
            if i >= len(codes):
                break
            wcode = int(codes[i]) if i < len(codes) else 0
            wtext = self.WEATHER_CODES.get(wcode, "未知")
            tmax = temps_max[i] if i < len(temps_max) else None
            tmin = temps_min[i] if i < len(temps_min) else None
            pr = precip[i] if i < len(precip) else None

            line = f"{day_labels[i]} {wtext}"
            if tmax is not None and tmin is not None:
                line += f" {tmin:.0f}~{tmax:.0f}°C"
            if pr is not None:
                line += f" 降水{pr:.0f}%"
            day_lines.append(line)

        overall_advice = self._advice(int(codes[0]) if codes else 0)
        return f"{display_name} 近几天天气：{'；'.join(day_lines)}。{overall_advice}"

    def _build_yesterday_summary(
        self,
        display_name: str,
        forecast: dict[str, Any],
        current_weather: str,
        current_temp: float | None,
    ) -> str:
        """构建昨天天气摘要（open-meteo 免费版不支持历史数据，给今天的作为参考）。"""
        daily = forecast.get("daily", {})
        times = daily.get("time", [])
        codes = daily.get("weather_code", [])
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])

        # 尝试给今天天气作为参考
        if times and codes:
            today_code = int(codes[0]) if codes else 0
            today_weather = self.WEATHER_CODES.get(today_code, "未知")
            today_max = temps_max[0] if temps_max else None
            today_min = temps_min[0] if temps_min else None
            parts = [f"无法获取{display_name}昨天的精确天气数据"]
            if today_max is not None and today_min is not None:
                parts.append(f"今天（{times[0]}）{today_weather} {today_min:.0f}~{today_max:.0f}°C 供参考")
            parts.append(self._advice(today_code))
            return f"{display_name}，{'，'.join(parts)}。"
        return f"{display_name}，无法获取昨天的天气数据。建议查看天气预报 App 的历史记录。"



