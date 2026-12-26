#!/usr/bin/env python3
# MovieBoxWatch Trending Scraper
# Diagnostics are written to both the terminal (GitHub Actions logs) and scraper_debug.log.
# This script only selects streams that the API marks as available and non-VIP-locked.

import json
import logging
import os
import re
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import unquote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "scraper_debug.log"
OUTPUT_DIR = BASE_DIR

CONFIG = {
    "base_domain": "https://movieboxwatch.com",
    "api_domain": "https://h5-api.aoneroom.com",
    # Optional: set MOVIEBOX_JWT as an environment variable.
    # Never commit a real token/cookie to GitHub.
    "jwt_token": os.getenv("MOVIEBOX_JWT", ""),
    "ranking_id": "5692654647815587592",
    "ranking_path": "/ranking-list/yfPrzpXpwM6",
    "start_page": 1,
    "per_page": 20,
    "delay_seconds": 0.8,
    "cooldown_every_pages": 10,
    "cooldown_seconds": 8,
    "output_file": OUTPUT_DIR / "trending.json",
    "timeout": 25,
}

RANKING_API = CONFIG["api_domain"].rstrip("/") + "/wefeed-h5api-bff/ranking-list/content"
PLAY_API = CONFIG["base_domain"].rstrip("/") + "/wefeed-h5api-bff/subject/play"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


def setup_logging():
    logger = logging.getLogger("moviebox_scraper")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger


log = setup_logging()


def build_session():
    s = requests.Session()
    retries = Retry(
        total=3,
        connect=3,
        read=2,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
    )
    adapter = HTTPAdapter(max_retries=retries)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    s.headers.update({"User-Agent": USER_AGENT})
    return s


session = build_session()


def clean_token(value):
    if not value:
        return ""
    return unquote(str(value)).strip().strip('"').strip("'")


def get_token(fallback=""):
    cookie_token = (
        session.cookies.get("mb_auth_token")
        or session.cookies.get("mb_token")
        or ""
    )
    return clean_token(cookie_token or fallback or CONFIG["jwt_token"])


def base_headers(referer=""):
    return {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9,bn;q=0.8",
        "Origin": CONFIG["base_domain"],
        "Referer": referer or CONFIG["base_domain"].rstrip("/") + "/",
        "User-Agent": USER_AGENT,
    }


def auth_headers(token="", referer=""):
    headers = base_headers(referer)
    if token:
        headers["Authorization"] = "Bearer " + clean_token(token)
    return headers


def safe_error_body(response, limit=350):
    """Return a short response excerpt without printing credentials or signed URLs."""
    try:
        body = response.text[:2000]
        body = re.sub(r"(?i)(authorization|cookie|token|signcookie)\\s*[:=]\\s*[^,\\s]+",
                      r"\\1=[REDACTED]", body)
        body = re.sub(r"https?://[^\\s\"']+", "[URL_REDACTED]", body)
        return body[:limit].replace("\\n", " ")
    except Exception:
        return "<response body unavailable>"


def fetch_initial_token():
    url = (
        CONFIG["base_domain"].rstrip("/")
        + CONFIG["ranking_path"]
        + "?id="
        + CONFIG["ranking_id"]
    )
    log.info("Opening ranking page to initialize session.")
    try:
        response = session.get(
            url, headers=base_headers(), timeout=CONFIG["timeout"]
        )
        log.info("Initial page HTTP status: %s", response.status_code)
        token = get_token()
        log.info("Session token cookie present: %s", bool(token))
        return token
    except requests.RequestException as exc:
        log.exception("Initial page request failed: %s", exc)
        return ""


def request_ranking_page(ranking_id, page):
    params = {
        "id": ranking_id,
        "page": page,
        "perPage": CONFIG["per_page"],
    }
    referer = (
        CONFIG["base_domain"].rstrip("/")
        + CONFIG["ranking_path"]
        + "?id="
        + ranking_id
    )
    token = get_token()
    try:
        response = session.get(
            RANKING_API,
            params=params,
            headers=auth_headers(token, referer),
            timeout=CONFIG["timeout"],
        )
        log.info(
            "Ranking API page=%s HTTP=%s final_url=%s",
            page, response.status_code, response.url.split("?")[0],
        )
        if response.status_code != 200:
            log.error("Ranking API error body: %s", safe_error_body(response))
            return None
        try:
            payload = response.json()
        except ValueError:
            log.exception("Ranking API returned invalid JSON.")
            log.debug("Ranking response excerpt: %s", safe_error_body(response))
            return None

        if not isinstance(payload, dict):
            log.error("Unexpected ranking response type: %s", type(payload).__name__)
            return None
        if payload.get("code") not in (None, 0, "0"):
            log.error(
                "Ranking API application error: code=%s message=%s",
                payload.get("code"), payload.get("message"),
            )
        return payload
    except requests.RequestException as exc:
        log.exception("Ranking request failed (page %s): %s", page, exc)
        return None


def extract_trailer_url(value):
    if isinstance(value, str):
        return value if value.startswith("http") else ""
    if isinstance(value, dict):
        video_address = value.get("videoAddress")
        if isinstance(video_address, dict) and video_address.get("url"):
            return video_address["url"]
        return value.get("url") or value.get("videoUrl") or ""
    return ""


def is_trailer_url(url, known_trailer=""):
    if not url:
        return True
    if "macdn.aoneroom.com/other/" in url.lower():
        return True
    if known_trailer and url.split("?")[0] == known_trailer.split("?")[0]:
        return True
    return False


def fetch_movie_stream(movie_id, title, season, episode, detail_path,
                       known_trailer="", fallback_token=""):
    if not detail_path:
        detail_path = re.sub(r"[^A-Za-z0-9-]+", "-", title).strip("-").lower()
    if not detail_path:
        log.warning("No detailPath for movie id=%s title=%s", movie_id, title)
        return None

    detail_url = (
        f"{CONFIG['base_domain'].rstrip('/')}/movies/{detail_path}"
        f"?id={movie_id}&type=/movie/detail&detailSe={season}&detailEp={episode}&lang=en"
    )
    try:
        page_response = session.get(
            detail_url,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": CONFIG["base_domain"].rstrip("/") + "/",
                "User-Agent": USER_AGENT,
            },
            timeout=CONFIG["timeout"],
        )
        log.debug(
            "Player page title=%s HTTP=%s",
            title, page_response.status_code,
        )
    except requests.RequestException as exc:
        log.warning("Player page request failed for %s: %s", title, exc)

    token = get_token(fallback_token)
    params = {
        "subjectId": str(movie_id),
        "se": season,
        "ep": episode,
        "detailPath": detail_path,
        "streamSignType": 1,
        "supportCodecs[h264]": 1,
    }
    headers = auth_headers(token, detail_url)
    headers.update({
        "Accept": "application/json",
        "x-client-info": '{"timezone":"Asia/Dhaka"}',
        "x-fetc-url": "h5sec",
        "x-fetch-thief": "everyday",
        "x-no-high-risk-restrict": "1",
        "x-request-lang": "en",
        "x-vip-restrict": "1",
    })

    try:
        response = session.get(
            PLAY_API,
            params=params,
            headers=headers,
            timeout=CONFIG["timeout"],
        )
        log.info(
            "Play API title=%s HTTP=%s",
            title, response.status_code,
        )
        if response.status_code != 200:
            log.error(
                "Play API HTTP failure for %s: %s",
                title, safe_error_body(response),
            )
            return None

        try:
            payload = response.json()
        except ValueError:
            log.exception("Play API returned invalid JSON for %s", title)
            log.debug("Play API response excerpt: %s", safe_error_body(response))
            return None

        if not isinstance(payload, dict):
            log.error("Unexpected Play API JSON type for %s: %s",
                      title, type(payload).__name__)
            return None

        log.debug(
            "Play API application status title=%s code=%s message=%s",
            title, payload.get("code"), payload.get("message"),
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            log.error(
                "Play API has no data object for %s (code=%s message=%s)",
                title, payload.get("code"), payload.get("message"),
            )
            return None

        streams = data.get("streams") or []
        dash = data.get("dash") or []
        log.info(
            "Stream inventory title=%s streams=%d dash=%d hasResource=%s "
            "apiVipLocked=%s maxResolution=%s",
            title,
            len(streams) if isinstance(streams, list) else -1,
            len(dash) if isinstance(dash, list) else -1,
            data.get("hasResource"),
            data.get("vipLocked"),
            (data.get("playConfig") or {}).get("maxResolution")
            if isinstance(data.get("playConfig"), dict) else "unknown",
        )

        # Select any API-provided, non-empty and unlocked MP4 URL.
        # Some API responses omit/rename the resolution field; that must not
        # cause an otherwise valid playable URL to be discarded.
        available_mp4 = []
        if isinstance(streams, list):
            for item in streams:
                if not isinstance(item, dict):
                    continue
                resolution_value = (
                    item.get("resolutions") or item.get("resolution")
                    or item.get("quality") or ""
                )
                resolution = str(resolution_value).strip()
                url = item.get("url") or ""
                locked = bool(item.get("vipLocked", False))
                format_name = str(item.get("format") or "MP4").upper()
                log.info(
                    "  Stream candidate title=%s format=%s resolution=%s "
                    "url_present=%s vipLocked=%s fields=%s",
                    title, format_name, resolution, bool(url), locked,
                    ",".join(sorted(item.keys())),
                )
                if locked or not url or is_trailer_url(url, known_trailer):
                    continue
                if format_name != "MP4":
                    continue
                # Missing/non-numeric resolution is allowed; numeric entries
                # are preferred when choosing among multiple available MP4s.
                score_match = re.search(r"\d+", resolution)
                score = int(score_match.group()) if score_match else 0
                available_mp4.append((score, item, resolution))

        if available_mp4:
            _, best, resolution = max(available_mp4, key=lambda pair: pair[0])
            quality = f"{resolution}P" if resolution.isdigit() else "Unknown"
            log.info("Selected available MP4 title=%s quality=%s", title, quality)
            return {
                "url": best["url"],
                "quality": quality,
                "streamType": "mp4",
                "signCookie": best.get("signCookie", ""),
            }

        # Do not use DASH entries marked VIP-locked.
        if isinstance(dash, list):
            for item in dash:
                if not isinstance(item, dict):
                    continue
                locked = bool(item.get("vipLocked", False))
                has_url = bool(item.get("url"))
                log.info(
                    "  DASH candidate title=%s url_present=%s vipLocked=%s",
                    title, has_url, locked,
                )
                if not locked and has_url and not is_trailer_url(item["url"], known_trailer):
                    log.info("Selected available DASH stream for %s", title)
                    return {
                        "url": item["url"],
                        "quality": str(item.get("resolutions") or "DASH"),
                        "streamType": "dash",
                        "signCookie": item.get("signCookie", ""),
                    }

        log.warning(
            "No usable unlocked stream for %s. API hasResource=%s vipLocked=%s. "
            "Locked/empty URLs are not treated as playable.",
            title, data.get("hasResource"), data.get("vipLocked"),
        )
        return None

    except requests.RequestException as exc:
        log.exception("Play API request failed for %s: %s", title, exc)
        return None
    except Exception:
        log.error("Unexpected stream parsing error for %s:\n%s",
                  title, traceback.format_exc())
        return None


def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def format_movie(movie, stream_info, category):
    release_date = str(movie.get("releaseDate") or movie.get("year") or "")
    year_match = re.search(r"(\d{4})", release_date)
    year = year_match.group(1) if year_match else ""

    raw_title = str(movie.get("title") or movie.get("name") or "Unknown")
    clean_title = re.sub(r"\s+", " ", raw_title).strip()
    title = f"{clean_title} ({year})" if year and f"({year})" not in clean_title else clean_title

    raw_genres = movie.get("genre") or movie.get("genres") or movie.get("categories") or ["Unknown"]
    if isinstance(raw_genres, str):
        raw_genres = raw_genres.split(",")
    if not isinstance(raw_genres, list):
        raw_genres = ["Unknown"]
    genres = [str(g).strip() for g in raw_genres if str(g).strip()] or ["Unknown"]

    staff = movie.get("staffList") or []
    directors = []
    if isinstance(staff, list):
        directors = [
            item.get("name") for item in staff
            if isinstance(item, dict)
            and str(item.get("staffType")) == "2"
            and item.get("name")
        ]
    director = ", ".join(directors) if directors else "Unknown"

    cover = movie.get("cover") or ""
    poster = cover.get("url", "") if isinstance(cover, dict) else (
        cover if isinstance(cover, str) else ""
    )
    stream_url = stream_info["url"]

    return {
        "id": str(movie.get("subjectId") or movie.get("id") or ""),
        "title": title,
        "director": director,
        "releaseDate": release_date,
        "category": category,
        "genre": genres,
        "language": str(movie.get("language") or movie.get("corner") or "Unknown"),
        "imdbRating": str(movie.get("imdbRatingValue") or movie.get("score") or movie.get("rating") or "0.0"),
        "imdbVotes": safe_int(movie.get("imdbRatingCount") or movie.get("votes")),
        "storyline": str(movie.get("description") or movie.get("brief") or "No storyline available.").strip(),
        "posterUrl": poster,
        "sliderUrl": poster,
        "sliderStatus": "on",
        "streamUrl": stream_url,
        "downUrl": stream_url,
        "downStatus": "on",
        "status": "active",
        "premium": bool(movie.get("isVip")),
        "triler": extract_trailer_url(movie.get("trailer") or movie.get("trailerUrl")),
        "quality": stream_info.get("quality", "unknown"),
        "resolution": stream_info.get("quality", "unknown"),
        "streamType": stream_info.get("streamType", "unknown"),
        "headers": {
            "referer": CONFIG["base_domain"].rstrip("/") + "/",
            "origin": CONFIG["base_domain"],
            "user_agent": USER_AGENT,
            "cookie": stream_info.get("signCookie", ""),
            "sec-ch-ua-platform": "Windows",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "cross-site",
        },
    }


def load_existing(path):
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if isinstance(data, list):
            return data
        log.warning("Existing output JSON is not a list; starting a new list.")
    except Exception:
        log.exception("Could not read existing output JSON; starting a new list.")
    return []


def save_json(path, movies):
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(movies, file, ensure_ascii=False, indent=4)
    temp_path.replace(path)
    log.info("Saved %d records to %s", len(movies), path)


def scrape():
    output_file = Path(CONFIG["output_file"])
    movies = load_existing(output_file)
    movie_index = {
        str(item.get("id")): index
        for index, item in enumerate(movies)
        if isinstance(item, dict) and item.get("id")
    }
    seen_ids = set()
    stats = {"seen": 0, "saved": 0, "no_stream": 0, "skipped_series": 0, "errors": 0}

    log.info("Starting scraper. Output=%s existing_records=%d", output_file, len(movies))
    token = fetch_initial_token()
    if token:
        log.info("Session token found (value intentionally hidden).")
    else:
        log.warning(
            "No session token cookie found. Requests will rely on session cookies "
            "or MOVIEBOX_JWT if configured."
        )

    page = CONFIG["start_page"]
    pages_in_batch = 0

    while True:
        log.info("Fetching ranking page %d", page)
        response = request_ranking_page(CONFIG["ranking_id"], page)
        if not response:
            log.error("Stopping: ranking API request failed on page %d.", page)
            stats["errors"] += 1
            break

        raw_data = response.get("data") or {}
        if isinstance(raw_data, dict):
            items = (
                raw_data.get("subjectList")
                or raw_data.get("list")
                or raw_data.get("items")
                or []
            )
        elif isinstance(raw_data, list):
            items = raw_data
        else:
            items = []

        if not isinstance(items, list) or not items:
            log.info("No ranking items returned; finished.")
            break

        log.info("Page %d returned %d items.", page, len(items))
        processed = 0

        for movie in items:
            if not isinstance(movie, dict):
                log.warning("Skipping malformed ranking item (not an object).")
                continue

            movie_id = str(movie.get("subjectId") or movie.get("id") or "")
            title = str(movie.get("title") or movie.get("name") or "Unknown")
            if not movie_id or movie_id in seen_ids:
                continue

            subject_type = str(movie.get("subjectType", 1))
            episode_count = safe_int(
                movie.get("episodeCount") or movie.get("curEpisode")
                or movie.get("totalEpisodes") or 1,
                1,
            )
            if subject_type == "2" and episode_count > 1:
                log.info("Skipping multi-episode series: %s", title)
                stats["skipped_series"] += 1
                seen_ids.add(movie_id)
                continue

            seen_ids.add(movie_id)
            processed += 1
            stats["seen"] += 1

            season = safe_int(movie.get("season"), 0)
            episode = safe_int(movie.get("curEpisode"), 0)
            if subject_type == "2":
                season = season if season > 0 else 1
                episode = episode if episode > 0 else 1
            else:
                season, episode = 0, 0

            detail_path = str(movie.get("detailPath") or "")
            trailer = extract_trailer_url(movie.get("trailer") or movie.get("trailerUrl"))
            action = "refresh" if movie_id in movie_index else "new"
            log.info("Movie: %s | id=%s | action=%s", title, movie_id, action)

            stream = fetch_movie_stream(
                movie_id, title, season, episode, detail_path,
                trailer, token,
            )
            if not stream:
                stats["no_stream"] += 1
                log.warning("No available stream; keeping existing record unchanged: %s", title)
                continue

            if movie_id in movie_index:
                index = movie_index[movie_id]
                old = movies[index]
                old.update(format_movie(movie, stream, "Trending"))
                log.info("Updated existing movie: %s (%s)", title, stream["quality"])
            else:
                formatted = format_movie(movie, stream, "Trending")
                movies.append(formatted)
                movie_index[movie_id] = len(movies) - 1
                log.info("Added movie: %s (%s)", title, stream["quality"])
            stats["saved"] += 1

        # Save after each page, including pages where streams were unavailable.
        save_json(output_file, movies)

        if processed == 0:
            log.warning(
                "No new movie items processed on page %d; stopping to avoid an infinite loop.",
                page,
            )
            break

        has_more = raw_data.get("hasMore", True) if isinstance(raw_data, dict) else True
        if has_more is False:
            log.info("Server reports there are no more pages.")
            break

        page += 1
        pages_in_batch += 1
        if (
            CONFIG["cooldown_every_pages"] > 0
            and pages_in_batch % CONFIG["cooldown_every_pages"] == 0
        ):
            log.info("Cooldown: sleeping %s seconds.", CONFIG["cooldown_seconds"])
            time.sleep(CONFIG["cooldown_seconds"])
        else:
            time.sleep(CONFIG["delay_seconds"])

    log.info(
        "Finished. Stats=%s | output=%s | log=%s",
        json.dumps(stats, ensure_ascii=False),
        output_file,
        LOG_FILE,
    )
    if stats["errors"]:
        log.error("Completed with %d error(s). Check scraper_debug.log.", stats["errors"])


if __name__ == "__main__":
    try:
        scrape()
    except KeyboardInterrupt:
        log.warning("Stopped by user (Ctrl+C).")
        raise SystemExit(130)
    except Exception:
        log.critical("Fatal unhandled error:\n%s", traceback.format_exc())
        raise SystemExit(1)
