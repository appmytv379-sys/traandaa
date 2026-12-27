import requests
import json
import time
import re
import os
from urllib.parse import unquote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG = {
    'base_domain': 'https://movieboxwatch.com',
    'api_domain': 'https://h5-api.aoneroom.com',
    'play_api_domain': 'https://api.tollyboxbd.fun',
    'jwt_token': '',
    'start_page': 1,
    'per_page': 20,
    'delay_ms': 800,
    'cooldown_every_pages': 10,
    'cooldown_seconds': 8,

    'ranking_lists': [
        {
            'id': '5692654647815587592',
            'category': 'Trending',
            'output_file': os.path.join(BASE_DIR, 'trending.json')
        },
        {
            'id': '3343007159239034280',
            'category': 'TOP Movies',
            'output_file': os.path.join(BASE_DIR, 'top_movies.json')
        },
        {
            'id': '6144409817256968824',
            'category': 'New Bengali',
            'output_file': os.path.join(BASE_DIR, 'new_bengali.json')
        },
        {
            'id': '3926022815467587728',
            'category': 'Fantastic Adventure Journey',
            'output_file': os.path.join(BASE_DIR, 'fantastic_adventure_journey.json')
        },
        {
            'id': '4635476890789234888',
            'category': 'One-Person Army Action',
            'output_file': os.path.join(BASE_DIR, 'one_person_army_action.json')
        },
        {
            'id': '7980544539113259704',
            'category': 'Indian Comedy Movies',
            'output_file': os.path.join(BASE_DIR, 'indian_comedy_movies.json')
        },
        {
            'id': '79489258091955560',
            'category': 'Adventure Unfolded',
            'output_file': os.path.join(BASE_DIR, 'adventure_unfolded.json')
        },
        {
            'id': '3599860175605233504',
            'category': 'Indian Horror Movies',
            'output_file': os.path.join(BASE_DIR, 'indian_horror_movies.json')
        },
        {
            'id': '5944287463219888688',
            'category': 'Horror Meets Humor',
            'output_file': os.path.join(BASE_DIR, 'horror_meets_humor.json')
        },
        {
            'id': '3131393992252948904',
            'category': 'Thrills and Crimes',
            'output_file': os.path.join(BASE_DIR, 'thrills_and_crimes.json')
        },
        {
            'id': '896410179733012848',
            'category': 'Super Hero',
            'output_file': os.path.join(BASE_DIR, 'super_hero.json')
        },
        {
            'id': '8001493900840125768',
            'category': 'Sci-Fi Future',
            'output_file': os.path.join(BASE_DIR, 'sci_fi_future.json')
        },
        {
            'id': '8151385393116628944',
            'category': 'Bollywood Love Stories',
            'output_file': os.path.join(BASE_DIR, 'bollywood_love_stories.json')
        }
    ]
}

CONFIG['ranking_api'] = (
    f"{CONFIG['api_domain']}/wefeed-h5api-bff/ranking-list/content"
)

CONFIG['play_api'] = (
    f"{CONFIG['play_api_domain']}/api/play"
)

session = requests.Session()


# =========================================================
# TOKEN AND HEADERS
# =========================================================

def clean_token(token):
    if not token:
        return ""

    return unquote(str(token)).strip('"').strip("'")


def get_stealth_headers(token="", referer=""):
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9,bn;q=0.8',
        'Origin': CONFIG['base_domain'],
        'Referer': referer if referer else f"{CONFIG['base_domain']}/",
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/125.0.0.0 Safari/537.36'
        ),
        'sec-ch-ua': (
            '"Google Chrome";v="125", "Chromium";v="125", '
            '"Not.A/Brand";v="24"'
        ),
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"'
    }

    if token:
        headers['Authorization'] = f"Bearer {clean_token(token)}"

    return headers


def fetch_initial_token_and_cookie():
    url = (
        f"{CONFIG['base_domain']}/ranking-list/"
        f"yfPrzpXpwM6?id=5692654647815587592"
    )

    headers = get_stealth_headers()

    try:
        session.get(
            url,
            headers=headers,
            timeout=15
        )

        token = (
            session.cookies.get('mb_auth_token')
            or session.cookies.get('mb_token')
            or ""
        )

        return clean_token(token)

    except Exception as e:
        print(f"Error fetching initial token: {e}")
        return ""


# =========================================================
# TRAILER FILTER
# =========================================================

def is_trailer_url(url, known_trailer=""):
    if not url:
        return True

    lower_url = url.lower()

    # Never use this CDN path as a real movie stream.
    if "macdn.aoneroom.com/other/" in lower_url:
        return True

    # Do not use the known trailer as the movie stream.
    if known_trailer:
        if url.split('?')[0] == known_trailer.split('?')[0]:
            return True

    return False


# =========================================================
# RANKING API
# =========================================================

def request_ranking_api(ranking_id, page):

    url = (
        f"{CONFIG['ranking_api']}?"
        f"id={ranking_id}&"
        f"page={page}&"
        f"perPage={CONFIG['per_page']}"
    )

    referer = (
        f"{CONFIG['base_domain']}/ranking-list/"
        f"yfPrzpXpwM6?id={ranking_id}"
    )

    headers = get_stealth_headers(
        CONFIG['jwt_token'],
        referer
    )

    try:
        response = session.get(
            url,
            headers=headers,
            timeout=20
        )

        if response.status_code == 200:
            return response.json()

        print(
            f"[HTTP {response.status_code}] "
            f"Failed to fetch page {page} for ID {ranking_id}"
        )

    except Exception as e:
        print(f"Error requesting ranking API: {e}")

    return None


# =========================================================
# NEW TOLLYBOX PLAY API
# =========================================================

def fetch_movie_stream_exact(
    movie_id,
    title,
    se,
    ep,
    fallback_token,
    detail_path,
    known_trailer=""
):

    if not detail_path:
        detail_path = (
            re.sub(r'[^A-Za-z0-9-]+', '-', title)
            .strip('-')
            .lower() or "detail"
        )

    params = {
        'id': str(movie_id),
        'detailPath': detail_path,
        'se': se,
        'ep': ep,
        'format': ''
    }

    api_headers = {
        'Accept': 'application/json',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': f"{CONFIG['base_domain']}/",
        'Origin': CONFIG['base_domain'],
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/161.0.8219.4 Safari/537.36'
        )
    }

    try:
        response = session.get(
            CONFIG['play_api'],
            params=params,
            headers=api_headers,
            timeout=30
        )

        if response.status_code != 200:
            print(
                f"[Play API HTTP {response.status_code}] "
                f"{response.text[:150]}"
            )
            return None

        data = response.json()

        if not isinstance(data, dict):
            print("[Invalid Play API response]")
            return None

        if data.get('isDecoy') is True:
            print("[Decoy result - skipped]")
            return None

        qualities = data.get('allQualities') or []

        if not isinstance(qualities, list):
            qualities = []

        def valid_stream_url(url):
            if not isinstance(url, str) or not url:
                return False

            if not url.startswith('https://'):
                return False

            if is_trailer_url(url, known_trailer):
                return False

            return True

        def get_resolution_number(resolution):
            match = re.search(r'(\d+)', str(resolution or ''))

            if match:
                return int(match.group(1))

            return 0

        def is_playable(item):
            cdn_check = item.get('cdnCheck') or {}

            return (
                isinstance(cdn_check, dict)
                and cdn_check.get('playable') is True
            )

        # -------------------------------------------------
        # FIND ALL PLAYABLE MP4
        # -------------------------------------------------

        mp4_list = []

        for item in qualities:

            if not isinstance(item, dict):
                continue

            if str(item.get('streamType', '')).lower() != 'mp4':
                continue

            if item.get('vipLocked') is True:
                continue

            url = item.get('url', '')

            if not valid_stream_url(url):
                continue

            if not is_playable(item):
                continue

            resolution_number = get_resolution_number(
                item.get('resolution')
            )

            mp4_list.append((resolution_number, item))

        # -------------------------------------------------
        # SELECT HIGHEST QUALITY MP4
        # -------------------------------------------------

        if mp4_list:

            mp4_list.sort(
                key=lambda x: x[0],
                reverse=True
            )

            best = mp4_list[0][1]

            stream_headers = dict(
                data.get('headers') or {}
            )

            cookie_value = best.get('cookie', '')

            print(
                f"[MP4 {best.get('resolution', 'HD')}]",
                end="",
                flush=True
            )

            return {
                'url': best['url'],
                'quality': best.get('resolution', 'HD'),
                'streamType': 'mp4',
                'signCookie': cookie_value,
                'headers': stream_headers,
                'trailer': extract_trailer_url(data.get('trailer'))
            }

        # -------------------------------------------------
        # FALLBACK TO PLAYABLE DASH
        # -------------------------------------------------

        dash_list = []

        for item in qualities:

            if not isinstance(item, dict):
                continue

            if str(item.get('streamType', '')).lower() != 'dash':
                continue

            if item.get('vipLocked') is True:
                continue

            url = item.get('url', '')

            if not valid_stream_url(url):
                continue

            if not is_playable(item):
                continue

            resolution_number = get_resolution_number(
                item.get('resolution')
            )

            dash_list.append((resolution_number, item))

        if dash_list:

            dash_list.sort(
                key=lambda x: x[0],
                reverse=True
            )

            best = dash_list[0][1]

            stream_headers = dict(
                data.get('headers') or {}
            )

            auth_name = best.get('signHeaderKey', '')
            auth_value = best.get('cookie', '')

            if auth_name and auth_value:
                stream_headers[auth_name] = auth_value

            print(
                f"[DASH {best.get('resolution', 'HD')}]",
                end="",
                flush=True
            )

            return {
                'url': best['url'],
                'quality': best.get('resolution', 'HD'),
                'streamType': 'dash',
                'signCookie': auth_value,
                'headers': stream_headers,
                'trailer': extract_trailer_url(data.get('trailer'))
            }

        print("[No playable MP4/DASH]", end="", flush=True)
        return None

    except Exception as e:
        print(f"[Play API Exception: {e}]", end="", flush=True)
        return None


# =========================================================
# TRAILER EXTRACTION
# =========================================================

def extract_trailer_url(trailer_data):

    if not trailer_data:
        return ""

    if isinstance(trailer_data, str):
        if trailer_data.startswith('http'):
            return trailer_data

    if isinstance(trailer_data, dict):

        if (
            isinstance(trailer_data.get('videoAddress'), dict)
            and trailer_data['videoAddress'].get('url')
        ):
            return trailer_data['videoAddress']['url']

        return (
            trailer_data.get('url')
            or trailer_data.get('videoUrl')
            or ""
        )

    return ""


# =========================================================
# JSON FORMAT
# =========================================================

def format_to_desired_json(movie, stream_info, category_name):

    release_date = str(
        movie.get('releaseDate')
        or movie.get('year')
        or ''
    )

    year_match = re.search(r'(\d{4})', release_date)

    year = year_match.group(1) if year_match else ''

    raw_title = str(
        movie.get('title')
        or movie.get('name')
        or 'Unknown'
    )

    clean_title = re.sub(r'\[.*?\]', '', raw_title).strip()
    clean_title = re.sub(r'\s+', ' ', clean_title)

    title_with_year = (
        f"{clean_title} ({year})"
        if year and f"({year})" not in clean_title
        else clean_title
    )

    raw_genres = (
        movie.get('genre')
        or movie.get('genres')
        or movie.get('categories')
        or ["Unknown"]
    )

    if isinstance(raw_genres, str):
        raw_genres = raw_genres.split(',')

    genres = [
        g.strip()
        for g in raw_genres
        if isinstance(g, str) and g.strip()
    ] or ["Unknown"]

    director = 'Unknown'

    staff_list = movie.get('staffList', [])

    if isinstance(staff_list, list) and staff_list:

        directors = [
            s['name']
            for s in staff_list
            if (
                isinstance(s, dict)
                and str(s.get('staffType')) == '2'
                and s.get('name')
            )
        ]

        director = (
            ', '.join(directors)
            if directors
            else staff_list[0].get('name', 'Unknown')
        )

    trailer_url = extract_trailer_url(
        movie.get('trailer')
        or movie.get('trailerUrl')
    )

    storyline = str(
        movie.get('description')
        or movie.get('brief')
        or 'No storyline available.'
    ).strip()

    cover_data = movie.get('cover', '')

    if isinstance(cover_data, dict):
        poster_url = cover_data.get('url', '')
    elif isinstance(cover_data, str):
        poster_url = cover_data
    else:
        poster_url = ''

    stream_url = str(stream_info.get('url', ''))

    api_headers = dict(stream_info.get('headers') or {})

    # Keep the JSON header keys/capitalization exactly as requested.
    stream_headers = {
        "referer": api_headers.get('Referer', f"{CONFIG['base_domain']}/"),
        "origin": api_headers.get('Origin', CONFIG['base_domain']),
        "user_agent": api_headers.get(
            'User-Agent',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/161.0.8219.4 Safari/537.36'
        ),
        "cookie": str(stream_info.get('signCookie', '')),
        "sec-ch-ua-platform": "Windows",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    }

    if not trailer_url:
        trailer_url = stream_info.get('trailer', '')

    return {
        "id": str(
            movie.get('subjectId')
            or movie.get('id')
            or ''
        ),

        "title": title_with_year,
        "director": director,
        "releaseDate": release_date,
        "category": category_name,
        "genre": genres,

        "language": str(
            movie.get('language')
            or movie.get('corner')
            or 'Unknown'
        ),

        "imdbRating": str(
            movie.get('imdbRatingValue')
            or movie.get('score')
            or movie.get('rating')
            or '0.0'
        ),

        "imdbVotes": int(
            movie.get('imdbRatingCount')
            or movie.get('votes')
            or 0
        ),

        "storyline": storyline,

        "posterUrl": poster_url,
        "sliderUrl": poster_url,
        "sliderStatus": "on",

        "streamUrl": stream_url,
        "downUrl": stream_url,
        "downStatus": "on",

        "status": "active",
        "premium": bool(movie.get('isVip')),

        # Trailer remains independent from movie stream.
        "triler": trailer_url,

        "quality": "HD",
        "resolution": str(
            stream_info.get('quality', 'HD')
        ),

        "streamType": str(
            stream_info.get('streamType', 'mp4')
        ),

        "headers": stream_headers
    }


# =========================================================
# UPDATE EXISTING MOVIE
# =========================================================

def update_existing_movie(movie_data, stream_info):

    stream_url = stream_info['url']

    movie_data['streamUrl'] = stream_url
    movie_data['downUrl'] = stream_url

    movie_data['resolution'] = stream_info.get(
        'quality',
        'HD'
    )

    movie_data['streamType'] = stream_info.get(
        'streamType',
        'mp4'
    )

    api_headers = dict(stream_info.get('headers') or {})

    movie_data['headers'] = {
        "referer": api_headers.get('Referer', f"{CONFIG['base_domain']}/"),
        "origin": api_headers.get('Origin', CONFIG['base_domain']),
        "user_agent": api_headers.get(
            'User-Agent',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/161.0.8219.4 Safari/537.36'
        ),
        "cookie": str(stream_info.get('signCookie', '')),
        "sec-ch-ua-platform": "Windows",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    }

    return movie_data


# =========================================================
# RANKING SCRAPER
# =========================================================

def scrape_ranking_list(item_config):

    ranking_id = item_config['id']
    category_name = item_config['category']
    output_file = item_config['output_file']

    print("\n====================================================")
    print(f" Category: {category_name} | ID: {ranking_id}")
    print(f" Output  : {os.path.basename(output_file)}")
    print("====================================================", flush=True)

    all_movies = []
    movies_map = {}
    seen_in_this_run = set()

    # -----------------------------------------------------
    # LOAD EXISTING JSON
    # -----------------------------------------------------

    if os.path.exists(output_file):

        try:
            with open(
                output_file,
                'r',
                encoding='utf-8'
            ) as f:

                existing = json.load(f)

                if isinstance(existing, list):

                    all_movies = existing

                    for idx, movie in enumerate(all_movies):

                        if movie.get('id'):
                            movies_map[str(movie['id'])] = idx

            print(
                f"[INFO] Found {len(all_movies)} existing movies. "
                "Links will be refreshed.",
                flush=True
            )

        except Exception as e:
            print(f"[WARNING] Could not read existing JSON: {e}")

    page = CONFIG['start_page']
    pages_scraped_in_batch = 0

    # -----------------------------------------------------
    # PAGINATION
    # -----------------------------------------------------

    while True:

        print(
            f"\n[{category_name} - PAGE {page}] "
            "Fetching ranking list...",
            flush=True
        )

        response = request_ranking_api(
            ranking_id,
            page
        )

        if not response:
            print("[STOP] API Connection issue.", flush=True)
            break

        raw_data = response.get('data', {})

        items = []

        if isinstance(raw_data, dict):

            items = (
                raw_data.get('subjectList')
                or raw_data.get('list')
                or raw_data.get('items')
                or []
            )

        elif isinstance(raw_data, list):
            items = raw_data

        if not isinstance(items, list) or len(items) == 0:

            print("[FINISHED] No more movies available!", flush=True)
            break

        print(f" -> Found: {len(items)} items.", flush=True)

        processed_this_page = 0

        # -------------------------------------------------
        # PROCESS MOVIES
        # -------------------------------------------------

        for movie in items:

            if not isinstance(movie, dict):
                continue

            mid = str(
                movie.get('subjectId')
                or movie.get('id')
                or ''
            )

            title = (
                movie.get('title')
                or movie.get('name')
                or 'Unknown'
            )

            detail_path = movie.get('detailPath', '')

            if not mid or mid in seen_in_this_run:
                continue

            type_val = str(
                movie.get('subjectType', 1)
            )

            ep_count = int(
                movie.get('episodeCount')
                or movie.get('curEpisode')
                or movie.get('totalEpisodes')
                or 1
            )

            # Skip multi-episode series.
            if type_val == '2' and ep_count > 1:

                print(
                    f"   SKIP {title} [Multi-Episode Series]",
                    flush=True
                )

                continue

            seen_in_this_run.add(mid)
            processed_this_page += 1

            se = int(movie.get('season', 0) or 0)

            if se <= 0:
                se = 1 if type_val == '2' else 0

            ep = int(movie.get('curEpisode', 0) or 0)

            if ep <= 0:
                ep = 1 if type_val == '2' else 0

            known_trailer = extract_trailer_url(
                movie.get('trailer')
                or movie.get('trailerUrl')
            )

            is_existing = mid in movies_map

            action = (
                "Refreshing"
                if is_existing
                else "Fetching"
            )

            print(
                f"   * {title} [{action}]... ",
                end="",
                flush=True
            )

            # NEW PLAY API
            stream_info = fetch_movie_stream_exact(
                mid,
                title,
                se,
                ep,
                CONFIG['jwt_token'],
                detail_path,
                known_trailer
            )

            if not stream_info or not stream_info.get('url'):

                print("[No Link - Skipped]", flush=True)
                continue

            # -------------------------------------------------
            # UPDATE EXISTING MOVIE
            # -------------------------------------------------

            if is_existing:

                idx = movies_map[mid]

                all_movies[idx] = update_existing_movie(
                    all_movies[idx],
                    stream_info
                )

                print("[Success - Refreshed]", flush=True)

            # -------------------------------------------------
            # ADD NEW MOVIE
            # -------------------------------------------------

            else:

                formatted = format_to_desired_json(
                    movie,
                    stream_info,
                    category_name
                )

                all_movies.append(formatted)

                movies_map[mid] = len(all_movies) - 1

                print(
                    f"[Success! {formatted['resolution']}]",
                    flush=True
                )

        # -------------------------------------------------
        # LOOP DETECTION
        # -------------------------------------------------

        if processed_this_page == 0:

            print(
                "[Loop Detected] Server is returning duplicate "
                "pages. Ending scrape for this category.",
                flush=True
            )

            break

        # -------------------------------------------------
        # SAVE JSON
        # -------------------------------------------------

        try:

            with open(
                output_file,
                'w',
                encoding='utf-8'
            ) as f:

                json.dump(
                    all_movies,
                    f,
                    ensure_ascii=False,
                    indent=4
                )

        except Exception as e:

            print(f"[SAVE ERROR] {e}", flush=True)
            break

        # -------------------------------------------------
        # NEXT PAGE
        # -------------------------------------------------

        has_more = (
            raw_data.get('hasMore', True)
            if isinstance(raw_data, dict)
            else True
        )

        if not has_more:

            print(
                f"[FINISHED] Reached last page for {category_name}.",
                flush=True
            )

            break

        pages_scraped_in_batch += 1

        if (
            CONFIG['cooldown_every_pages'] > 0
            and pages_scraped_in_batch
            % CONFIG['cooldown_every_pages'] == 0
        ):

            print(
                f"\n[Break] Pausing for "
                f"{CONFIG['cooldown_seconds']} seconds...",
                flush=True
            )

            time.sleep(CONFIG['cooldown_seconds'])

        else:

            time.sleep(
                CONFIG['delay_ms'] / 1000.0
            )

        page += 1

    print(
        f"[DONE] {category_name} -> "
        f"Total movies saved: {len(all_movies)} "
        f"({output_file})",
        flush=True
    )


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":

    # Keep TLS verification enabled by default.
    # Disable only if you have a specific trusted reason.

    auto_token = fetch_initial_token_and_cookie()

    if auto_token:

        CONFIG['jwt_token'] = auto_token

        print(
            "[SUCCESS] Automatically fetched latest JWT token!",
            flush=True
        )

    else:

        print(
            "[WARNING] No initial JWT token found, "
            "continuing without JWT token.",
            flush=True
        )

    for item_config in CONFIG['ranking_lists']:

        try:
            scrape_ranking_list(item_config)

        except KeyboardInterrupt:

            print(
                "\n[STOPPED] User interrupted the scraper.",
                flush=True
            )

            break

        except Exception as e:

            print(
                f"\n[CATEGORY ERROR] "
                f"{item_config['category']}: {e}",
                flush=True
            )

    print(
        "\n[ALL COMPLETED] All ranking lists have been processed.",
        flush=True
    )
