import requests
import json
import time
import re
import os

CONFIG = {
    'base_domain': 'https://movieboxwatch.com',
    'api_domain': 'https://h5-api.aoneroom.com',
    'ranking_id': '5692654647815587592',
    'category_name': 'Cinema',
    'jwt_token': '',
    'output_file': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'traanding.json'),
    'start_page': 1,
    'per_page': 20,
    'delay_ms': 800,
    'cooldown_every_pages': 10,
    'cooldown_seconds': 8
}

CONFIG['ranking_api'] = f"{CONFIG['api_domain']}/wefeed-h5api-bff/ranking-list/content"
CONFIG['play_api'] = f"{CONFIG['api_domain']}/wefeed-h5api-bff/subject/play"

session = requests.Session()

def get_stealth_headers(token="", referer=""):
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9,bn;q=0.8',
        'Origin': CONFIG['base_domain'],
        'Referer': referer if referer else f"{CONFIG['base_domain']}/",
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"'
    }
    if token:
        headers['Authorization'] = f"Bearer {token}"
    return headers

def fetch_initial_token_and_cookie():
    url = f"{CONFIG['base_domain']}/ranking-list/yfPrzpXpwM6?id={CONFIG['ranking_id']}"
    headers = get_stealth_headers()
    try:
        session.get(url, headers=headers, timeout=15, verify=False)
        token = session.cookies.get('mb_auth_token') or session.cookies.get('mb_token') or ""
        return token
    except Exception as e:
        print(f"Error fetching initial token: {e}")
        return ""

def request_ranking_api(page):
    url = f"{CONFIG['ranking_api']}?id={CONFIG['ranking_id']}&page={page}&perPage={CONFIG['per_page']}"
    referer = f"{CONFIG['base_domain']}/ranking-list/yfPrzpXpwM6?id={CONFIG['ranking_id']}"
    headers = get_stealth_headers(CONFIG['jwt_token'], referer)
    try:
        response = session.get(url, headers=headers, timeout=20, verify=False)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"[HTTP {response.status_code}] Failed to fetch page {page}")
    except Exception as e:
        print(f"Error requesting ranking API: {e}")
    return None

def fetch_movie_stream_exact(movie_id, title, se, ep, fallback_token, detail_path):
    if not detail_path:
        detail_path = re.sub(r'[^A-Za-z0-9-]+', '-', title).strip('-').lower() or "detail"

    target_url = f"{CONFIG['base_domain']}/detail/{detail_path}"
    browser_headers = {
        'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'accept-language': 'en-US,en;q=0.9',
        'upgrade-insecure-requests': '1',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'
    }

    try:
        session.get(target_url, headers=browser_headers, timeout=15, verify=False)
    except Exception:
        pass

    token = session.cookies.get('mb_auth_token') or session.cookies.get('mb_token') or fallback_token
    play_api_url = f"{CONFIG['play_api']}?subjectId={movie_id}&se={se}&ep={ep}&detailPath={detail_path}&streamSignType=1&supportCodecs%5Bh264%5D=1"
    api_headers = get_stealth_headers(token, target_url)

    try:
        play_response = session.get(play_api_url, headers=api_headers, timeout=15, verify=False)
        if play_response.status_code != 200:
            return None

        data = play_response.json()
        if not isinstance(data.get('data'), dict):
            return None

        final_url = None
        quality = None
        stream_type = 'm3u8'
        sign_cookie = ''

        streams = data['data'].get('streams')
        if streams:
            mp4_list = {int(st.get('resolutions', 0)): st for st in streams if st.get('url')}
            if mp4_list:
                best_res = sorted(mp4_list.keys(), reverse=True)[0]
                best_mp4 = mp4_list[best_res]
                quality = f"{best_res}P"
                final_url = best_mp4['url']
                stream_type = 'mp4'
                sign_cookie = best_mp4.get('signCookie', '')

        elif data['data'].get('dash') and data['data']['dash'][0].get('url'):
            quality = 'DASH'
            final_url = data['data']['dash'][0]['url']
            stream_type = 'dash'
            sign_cookie = data['data']['dash'][0].get('signCookie', '')

        if not final_url:
            return None

        return {
            'url': final_url,
            'quality': quality or 'HD',
            'streamType': stream_type,
            'signCookie': sign_cookie
        }
    except Exception:
        return None

def extract_trailer_url(trailer_data):
    if not trailer_data:
        return ""
    if isinstance(trailer_data, str) and trailer_data.startswith('http'):
        return trailer_data
    if isinstance(trailer_data, dict):
        if isinstance(trailer_data.get('videoAddress'), dict) and trailer_data['videoAddress'].get('url'):
            return trailer_data['videoAddress']['url']
        return trailer_data.get('url') or trailer_data.get('videoUrl') or ""
    return ""

def format_to_desired_json(movie, stream_info, config):
    release_date = str(movie.get('releaseDate') or movie.get('year') or '')
    year_match = re.search(r'(\d{4})', release_date)
    year = year_match.group(1) if year_match else ''

    raw_title = str(movie.get('title') or movie.get('name') or 'Unknown')
    clean_title = re.sub(r'\[.*?\]', '', raw_title).strip()
    clean_title = re.sub(r'\s+', ' ', clean_title)
    title_with_year = f"{clean_title} ({year})" if year and f"({year})" not in clean_title else clean_title

    raw_genres = movie.get('genre') or movie.get('genres') or movie.get('categories') or ["Unknown"]
    if isinstance(raw_genres, str):
        raw_genres = raw_genres.split(',')
    genres = [g.strip() for g in raw_genres if g.strip()] or ["Unknown"]

    director = 'Unknown'
    staff_list = movie.get('staffList', [])
    if isinstance(staff_list, list) and staff_list:
        directors = [s['name'] for s in staff_list if str(s.get('staffType')) == '2' and s.get('name')]
        director = ', '.join(directors) if directors else staff_list[0].get('name', 'Unknown')

    trailer_url = extract_trailer_url(movie.get('trailer') or movie.get('trailerUrl'))
    storyline = str(movie.get('description') or movie.get('brief') or 'No storyline available.').strip()

    cover_data = movie.get('cover', '')
    poster_url = cover_data.get('url', '') if isinstance(cover_data, dict) else (cover_data if isinstance(cover_data, str) else '')

    return {
        "id": str(movie.get('subjectId') or movie.get('id') or ''),
        "title": title_with_year,
        "director": director,
        "releaseDate": release_date,
        "category": config.get('category_name', 'Unknown'),
        "genre": genres,
        "language": str(movie.get('language') or movie.get('corner') or 'Unknown'),
        "imdbRating": str(movie.get('imdbRatingValue') or movie.get('score') or movie.get('rating') or '0.0'),
        "imdbVotes": int(movie.get('imdbRatingCount') or movie.get('votes') or 0),
        "storyline": storyline,
        "posterUrl": poster_url,
        "sliderUrl": poster_url,
        "sliderStatus": "on",
        "streamUrl": str(stream_info.get('url', '') if stream_info else ''),
        "downUrl": str(stream_info.get('url', '') if stream_info else ''),
        "downStatus": "on",
        "status": "active",
        "premium": bool(movie.get('isVip')),
        "triler": trailer_url,
        "quality": "HD",
        "resolution": str(stream_info.get('quality', 'HD') if stream_info else 'HD'),
        "streamType": str(stream_info.get('streamType', 'm3u8') if stream_info else 'm3u8'),
        "headers": {
            "referer": f"{config['base_domain']}/",
            "origin": config['base_domain'],
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "cookie": str(stream_info.get('signCookie', '') if stream_info else ''),
            "sec-ch-ua-platform": "Windows",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "cross-site"
        }
    }

if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()

    auto_token = fetch_initial_token_and_cookie()
    if auto_token:
        CONFIG['jwt_token'] = auto_token
        print("[SUCCESS] Automatically fetched latest JWT token!", flush=True)
    else:
        print("[WARNING] No initial JWT token found, continuing with session cookies.", flush=True)

    all_movies = []
    movies_map = {}
    seen_in_this_run = set()

    if os.path.exists(CONFIG['output_file']):
        try:
            with open(CONFIG['output_file'], 'r', encoding='utf-8') as f:
                existing = json.load(f)
                if isinstance(existing, list):
                    all_movies = existing
                    for idx, m in enumerate(all_movies):
                        if m.get('id'):
                            movies_map[str(m['id'])] = idx
            print(f"[INFO] Found {len(all_movies)} existing movies. Links will be refreshed.", flush=True)
        except Exception as e:
            print(f"[WARNING] Could not read existing JSON: {e}")

    page = CONFIG['start_page']
    pages_scraped_in_batch = 0

    while True:
        print(f"\n[PAGE {page}] Fetching ranking list...", flush=True)
        response = request_ranking_api(page)

        if not response:
            print("[STOP] API Connection issue.", flush=True)
            break

        raw_data = response.get('data', {})
        items = []
        if isinstance(raw_data, dict):
            items = raw_data.get('subjectList') or raw_data.get('list') or raw_data.get('items') or []
        elif isinstance(raw_data, list):
            items = raw_data

        if not isinstance(items, list) or len(items) == 0:
            print("[FINISHED] No more movies available!", flush=True)
            break

        print(f" -> Found: {len(items)} items.", flush=True)
        processed_this_page = 0

        for movie in items:
            if not isinstance(movie, dict):
                continue

            mid = str(movie.get('subjectId') or movie.get('id') or '')
            title = movie.get('title') or movie.get('name') or 'Unknown'
            detail_path = movie.get('detailPath', '')

            if not mid or mid in seen_in_this_run:
                continue

            type_val = str(movie.get('subjectType', 1))
            ep_count = int(movie.get('episodeCount') or movie.get('curEpisode') or movie.get('totalEpisodes') or 1)

            if type_val == '2' and ep_count > 1:
                print(f"   SKIP {title} [Multi-Episode Series]", flush=True)
                continue

            seen_in_this_run.add(mid)
            processed_this_page += 1

            se = int(movie.get('season', 0))
            if se <= 0:
                se = 1 if type_val == '2' else 0
            ep = int(movie.get('curEpisode', 0))
            if ep <= 0:
                ep = 1 if type_val == '2' else 0

            is_existing = str(mid) in movies_map
            action = "Refreshing" if is_existing else "Fetching"
            print(f"   * {title} [{action}]... ", end="", flush=True)

            stream_info = fetch_movie_stream_exact(mid, title, se, ep, CONFIG['jwt_token'], detail_path)

            if not stream_info or not stream_info.get('url'):
                print("[No Link - Skipped]", flush=True)
                continue

            if is_existing:
                idx = movies_map[str(mid)]
                all_movies[idx]['streamUrl'] = stream_info['url']
                all_movies[idx]['downUrl'] = stream_info['url']
                all_movies[idx]['resolution'] = stream_info.get('quality', 'HD')
                all_movies[idx]['streamType'] = stream_info.get('streamType', 'm3u8')
                if 'headers' not in all_movies[idx]:
                    all_movies[idx]['headers'] = {}
                all_movies[idx]['headers']['cookie'] = stream_info.get('signCookie', '')
                print("[Success - Refreshed]", flush=True)
            else:
                formatted = format_to_desired_json(movie, stream_info, CONFIG)
                all_movies.append(formatted)
                movies_map[str(mid)] = len(all_movies) - 1
                print(f"[Success! {formatted['resolution']}]", flush=True)

        if processed_this_page == 0:
            print("[Loop Detected] Server is returning duplicate pages. Ending scrape.", flush=True)
            break

        with open(CONFIG['output_file'], 'w', encoding='utf-8') as f:
            json.dump(all_movies, f, ensure_ascii=False, indent=4)

        has_more = raw_data.get('hasMore', True) if isinstance(raw_data, dict) else True
        if not has_more:
            print("[FINISHED] Reached last page.", flush=True)
            break

        pages_scraped_in_batch += 1
        if CONFIG['cooldown_every_pages'] > 0 and (pages_scraped_in_batch % CONFIG['cooldown_every_pages'] == 0):
            print(f"\n[Break] Pausing for {CONFIG['cooldown_seconds']} seconds...", flush=True)
            time.sleep(CONFIG['cooldown_seconds'])
        else:
            time.sleep(CONFIG['delay_ms'] / 1000.0)

        page += 1

    print(f"\n[FINISHED] Total movies saved: {len(all_movies)}")
    print(f"File location: {CONFIG['output_file']}")
