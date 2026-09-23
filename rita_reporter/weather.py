"""What the conditions were while the competition was being shot.

Archery is shot outdoors and wind is the single largest environmental influence
on a score, so a report that discusses a bad day without mentioning a 22 km/h
crosswind is missing the explanation. This module supplies the conditions; it
does not interpret them - `narrative.py` does that, and deliberately hedges,
because weather is context and never proof.

**There was no weather code in this project before this module.** Nothing is
being reused here, contrary to what one might assume from the rest of the
reporting stack.

Two rules govern everything below.

*Venues are resolved from a gazetteer, never geocoded blind.* The venue strings
in this archive are free text typed by different people - `Jagatpura Archery
Range , Jaipur Rajasthan` and `JAGATPURA ARCHERY RANGE, JAIPUR, RAJASTHAN` are
the same range - and a geocoder handed those would happily return somewhere
plausible and wrong. An unrecognised venue yields no weather at all, which is
the honest outcome.

*Weather is never invented.* No estimate, no seasonal average, no nearest-city
substitution. If the fetch fails, the report says conditions were unavailable
and every section that would have used them omits the environmental line.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean

from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Conditions", "DayWeather", "resolve_venue", "fetch_weather",
           "SHOOTING_START", "SHOOTING_END"]

#: Competition hours. Indian national events run roughly 08:00 to 17:00 local,
#: and averaging the whole 24 hours would fold in a calm, cold night that
#: nobody shot in.
SHOOTING_START = 8
SHOOTING_END = 17

_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
_TIMEZONE = "Asia/Kolkata"
_CACHE = Path("Logs/state/weather_cache.json")

#: Venues this archive actually contains, resolved to the city they are in.
#: Keys are matched as substrings against a case-folded venue string, longest
#: first, so `jagatpura` wins over `jaipur` when both appear.
#:
#: Coordinates are the venue's own where the venue is a specific identifiable
#: ground, and the city centre otherwise. Adding a venue is a one-line edit;
#: an unknown venue is reported as unknown rather than guessed.
_GAZETTEER: dict[str, tuple[str, float, float]] = {
    "jagatpura":        ("Jagatpura, Jaipur", 26.7853, 75.8420),
    "poornima":         ("Jaipur", 26.8380, 75.6500),
    "jaipur":           ("Jaipur", 26.9124, 75.7873),
    "sonipat":          ("Sonipat", 28.9931, 77.0151),
    "yamuna sports":    ("Yamuna Sports Complex, Delhi", 28.6692, 77.2900),
    "delhi":            ("Delhi", 28.6139, 77.2090),
    "kolkata":          ("Kolkata", 22.5726, 88.3639),
    "bolpur":           ("Bolpur", 23.6693, 87.6900),
    "army sports":      ("Army Sports Institute, Pune", 18.5089, 73.8553),
    "pune":             ("Pune", 18.5204, 73.8567),
    "ambaji":           ("Ambaji", 24.3333, 72.8500),
    "nadiad":           ("Nadiad", 22.6939, 72.8618),
    "dehradun":         ("Dehradun", 30.3165, 78.0322),
    "guwahati":         ("Guwahati", 26.1445, 91.7362),
    "ernakulam":        ("Ernakulam", 9.9816, 76.2999),
    "bhopal":           ("Bhopal", 23.2599, 77.4126),
    "raipur":           ("Raipur", 21.2514, 81.6296),
    "patiala":          ("Patiala", 30.3398, 76.3869),
    "bhagalpur":        ("Bhagalpur", 25.2425, 86.9842),
    "jamshedpur":       ("Jamshedpur", 22.8046, 86.2029),
    "puri":             ("Puri", 19.8135, 85.8312),
    "lucknow":          ("Lucknow", 26.8467, 80.9462),
    "indora":           ("Indora, Himachal Pradesh", 32.0500, 75.8833),
    "sundernagar":      ("Sundernagar, Mandi", 31.5333, 76.8833),
    "vijayawada":       ("Vijayawada", 16.5062, 80.6480),
    "itanagar":         ("Itanagar", 27.0844, 93.6053),
    "begumpet":         ("Hyderabad", 17.4520, 78.4670),
    "hyderabad":        ("Hyderabad", 17.3850, 78.4867),
    # The geocoder's first Indian "Katra" is in Muzaffarpur, Bihar.
    "katra":            ("Katra, Jammu & Kashmir", 32.9917, 74.9320),
}


@dataclass(slots=True)
class DayWeather:
    """One competition day, averaged over shooting hours only."""

    day: date
    temperature_c: float | None
    humidity_pct: float | None
    wind_kmh: float | None
    wind_gust_kmh: float | None
    wind_direction: str
    rain_mm: float | None
    hours: int = 0

    @property
    def wind_band(self) -> str:
        """Plain words for a wind speed, on the scale that matters to archery."""
        if self.wind_kmh is None:
            return "unknown"
        if self.wind_kmh < 8:
            return "light"
        if self.wind_kmh < 16:
            return "moderate"
        if self.wind_kmh < 25:
            return "strong"
        return "severe"


@dataclass(slots=True)
class Conditions:
    """The competition's weather, or a clear statement that there is none."""

    venue: str
    place: str = ""
    latitude: float | None = None
    longitude: float | None = None
    days: list[DayWeather] = None            # type: ignore[assignment]
    error: str = ""

    def __post_init__(self) -> None:
        if self.days is None:
            self.days = []

    @property
    def available(self) -> bool:
        return bool(self.days) and not self.error

    def _avg(self, attribute: str) -> float | None:
        values = [getattr(d, attribute) for d in self.days
                  if getattr(d, attribute) is not None]
        return round(mean(values), 1) if values else None

    @property
    def mean_temperature(self) -> float | None:
        return self._avg("temperature_c")

    @property
    def mean_humidity(self) -> float | None:
        return self._avg("humidity_pct")

    @property
    def mean_wind(self) -> float | None:
        return self._avg("wind_kmh")

    @property
    def peak_gust(self) -> float | None:
        gusts = [d.wind_gust_kmh for d in self.days if d.wind_gust_kmh is not None]
        return max(gusts) if gusts else None

    @property
    def total_rain(self) -> float | None:
        rain = [d.rain_mm for d in self.days if d.rain_mm is not None]
        return round(sum(rain), 1) if rain else None

    @property
    def wind_band(self) -> str:
        winds = [d for d in self.days if d.wind_kmh is not None]
        if not winds:
            return "unknown"
        return max(winds, key=lambda d: d.wind_kmh or 0).wind_band

    @property
    def summary(self) -> str:
        """One sentence, or an honest statement of absence."""
        if not self.available:
            return (f"Conditions for {self.venue or 'this venue'} were not "
                    f"available{': ' + self.error if self.error else ''}.")
        parts = []
        if self.mean_temperature is not None:
            parts.append(f"{self.mean_temperature:.0f}°C")
        if self.mean_humidity is not None:
            parts.append(f"{self.mean_humidity:.0f}% humidity")
        if self.mean_wind is not None:
            parts.append(f"{self.mean_wind:.0f} km/h {self.wind_band} wind")
        if self.total_rain:
            parts.append(f"{self.total_rain:.1f} mm rain")
        window = f"{SHOOTING_START:02d}:00-{SHOOTING_END:02d}:00"
        return (f"{self.place}, averaged over shooting hours ({window}): "
                + ", ".join(parts) + ".")


def resolve_venue(venue: str) -> tuple[str, float, float] | None:
    """Look a venue up in the gazetteer. `None` means unknown, not zero."""
    if not venue:
        return None
    text = " ".join(venue.lower().replace(",", " ").split())
    for key in sorted(_GAZETTEER, key=len, reverse=True):
        if key in text:
            return _GAZETTEER[key]
    return None


#: Open-Meteo's geocoder, used only when the gazetteer has no entry.
_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

#: Parts of a venue string that name no place and should not be looked up.
_NOT_A_PLACE = re.compile(
    r"^(stadium|ground|grounds|range|complex|academy|university|institute|"
    r"college|school|club|centre|center|field|sai|ncoe)$", re.IGNORECASE)


def _place_candidates(venue: str) -> list[str]:
    """The parts of a venue worth asking a geocoder about, best first.

    A venue reads "Mohan Kumar Mangalam Stadium, Bokaro, Jharkhand": the
    stadium is too specific to be found, the state too broad to be useful, and
    the city in the middle is the one that answers. So the second-to-last part
    is tried first, then the rest from the right, and the state last of all.
    """
    parts = [p.strip() for p in venue.split(",") if p.strip()]
    if not parts:
        return []
    if len(parts) == 1:
        return parts
    ordered = [parts[-2], *reversed(parts[:-2]), parts[-1]]
    return [p for p in ordered
            if len(p) > 2 and not _NOT_A_PLACE.match(p)]


def geocode_place(venue: str, *, timeout: int = 20,
                  use_cache: bool = True) -> tuple[str, float, float] | None:
    """Locate a venue by its city, when the gazetteer does not know it.

    The gazetteer stays the authority: it is hand-checked, and it pins the
    exact shooting ground where that matters. This is the fallback for the
    venues nobody has added yet - Bokaro among them - and it asks for a named
    place rather than guessing at one, which is the distinction that makes it
    safe. Results are cached like the observations themselves.

    Restricted to India. Every competition in this archive is Indian, and
    "Bokaro" unqualified would otherwise be free to match anywhere.
    """
    cache = _load_cache() if use_cache else {}
    for name in _place_candidates(venue):
        key = f"geocode:{name.lower()}"
        hit = cache.get(key)
        if hit == "none":
            continue
        if isinstance(hit, list) and len(hit) == 3:
            return str(hit[0]), float(hit[1]), float(hit[2])

        query = urllib.parse.urlencode(
            {"name": name, "count": 5, "language": "en", "format": "json"})
        try:
            with urllib.request.urlopen(f"{_GEOCODE_URL}?{query}",
                                        timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:                            # noqa: BLE001
            logger.warning("Geocoding %r failed: %s", name, exc)
            continue

        for row in payload.get("results") or []:
            if row.get("country_code") != "IN":
                continue
            found = (str(row.get("name") or name),
                     float(row["latitude"]), float(row["longitude"]))
            if use_cache:
                cache[key] = list(found)
                _save_cache(cache)
            return found

        if use_cache:
            cache[key] = "none"
            _save_cache(cache)
    return None


def _load_cache() -> dict:
    try:
        return json.loads(_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    try:
        _CACHE.parent.mkdir(parents=True, exist_ok=True)
        _CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    except OSError as exc:                              # noqa: BLE001
        logger.warning("Could not write the weather cache: %s", exc)


def _direction(degrees: float) -> str:
    points = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
              "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return points[int((degrees % 360) / 22.5 + 0.5) % 16]


def fetch_weather(venue: str, start: date, end: date | None = None, *,
                  use_cache: bool = True, timeout: int = 20) -> Conditions:
    """Historical conditions over the shooting window, from Open-Meteo.

    The archive endpoint is free and needs no key. Results are cached on disk
    because history does not change, so a report re-run costs no request.

    Every failure path returns a `Conditions` carrying an `error` and no days.
    A report is still produced - without the environmental commentary - because
    a missing forecast is not a reason to withhold an athlete's results.
    """
    end = end or start
    resolved = resolve_venue(venue)
    if resolved is None:
        # The gazetteer pins the exact ground where somebody has checked one.
        # Where nobody has, the city is asked for by name - which is a lookup
        # and not a guess, and the place found is printed in the report so the
        # reader can see which one it was.
        resolved = geocode_place(venue, use_cache=use_cache, timeout=timeout)
    if resolved is None:
        return Conditions(venue=venue,
                          error=f"'{venue}' is not in the venue gazetteer and "
                                f"no place in it could be located, so no "
                                f"conditions are reported for it")

    place, latitude, longitude = resolved
    key = f"{latitude:.4f},{longitude:.4f},{start.isoformat()},{end.isoformat()}"
    cache = _load_cache() if use_cache else {}
    payload = cache.get(key)

    if payload is None:
        query = urllib.parse.urlencode({
            "latitude": latitude, "longitude": longitude,
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "hourly": ("temperature_2m,relative_humidity_2m,wind_speed_10m,"
                       "wind_gusts_10m,wind_direction_10m,precipitation"),
            "timezone": _TIMEZONE,
        })
        try:
            request = urllib.request.Request(
                f"{_ARCHIVE}?{query}",
                headers={"User-Agent": "archery-analysis/rita-reporter"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            return Conditions(venue=venue, place=place, latitude=latitude,
                              longitude=longitude,
                              error=f"the weather archive could not be reached "
                                    f"({type(exc).__name__})")
        if use_cache:
            cache[key] = payload
            _save_cache(cache)

    return _to_conditions(venue, place, latitude, longitude, payload)


def _to_conditions(venue: str, place: str, latitude: float, longitude: float,
                   payload: dict) -> Conditions:
    """Fold hourly readings into one row per day, shooting hours only."""
    hourly = payload.get("hourly") or {}
    stamps = hourly.get("time") or []
    if not stamps:
        return Conditions(venue=venue, place=place, latitude=latitude,
                          longitude=longitude,
                          error="the archive returned no readings for these dates")

    buckets: dict[str, dict[str, list[float]]] = {}
    fields = {"temperature_2m": "temp", "relative_humidity_2m": "humidity",
              "wind_speed_10m": "wind", "wind_gusts_10m": "gust",
              "wind_direction_10m": "bearing", "precipitation": "rain"}

    for index, stamp in enumerate(stamps):
        day, _, clock = stamp.partition("T")
        try:
            hour = int(clock[:2])
        except ValueError:
            continue
        if not SHOOTING_START <= hour <= SHOOTING_END:
            continue
        bucket = buckets.setdefault(day, {name: [] for name in fields.values()})
        for source, name in fields.items():
            series = hourly.get(source) or []
            if index < len(series) and series[index] is not None:
                bucket[name].append(float(series[index]))

    days: list[DayWeather] = []
    for day in sorted(buckets):
        bucket = buckets[day]
        days.append(DayWeather(
            day=date.fromisoformat(day),
            temperature_c=round(mean(bucket["temp"]), 1) if bucket["temp"] else None,
            humidity_pct=(round(mean(bucket["humidity"]), 1)
                          if bucket["humidity"] else None),
            wind_kmh=round(mean(bucket["wind"]), 1) if bucket["wind"] else None,
            wind_gust_kmh=round(max(bucket["gust"]), 1) if bucket["gust"] else None,
            wind_direction=(_direction(mean(bucket["bearing"]))
                            if bucket["bearing"] else ""),
            rain_mm=round(sum(bucket["rain"]), 1) if bucket["rain"] else None,
            hours=len(bucket["temp"]),
        ))

    return Conditions(venue=venue, place=place, latitude=latitude,
                      longitude=longitude, days=days)
