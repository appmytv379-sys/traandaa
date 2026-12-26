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

CONFIG['ranking_api'] = f"{CONFIG['api_domain']}/wefeed-h5api-bff/ranking-list/content"
CONFIG['play_api'] = f"{CONFIG['base_domain']}/wefeed-h5api-bff/subject/play"

session = requests.Session()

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
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"'
    }
    if token:
        headers['Authorization'] = f"Bearer {clean_token(token)}"
    return headers

def fetch_initial_token_and_cookie():
    url = f"{CONFIG['base_domain']}/ranking-list/yfPrzpXpwM6?id=5692654647815587592"
    headers = get_stealth_headers()
    try:
        session.get(url, headers=headers, timeout=15, verify=False)
        token = session.cookies.get('mb_auth_token') or session.cookies.get('mb_token') or ""
        return clean_token(token)
    except Exception as e:
        print(f"Error fetching initial token: {e}")
        return ""

def request_ranking_api(ranking_id, page):
    url = f"{CONFIG['ranking_api']}?id={ranking_id}&page={page}&perPage={CONFIG['per_page']}"
    referer = f"{CONFIG['base_domain']}/ranking-list/yfPrzpXpwM6?id={ranking_id}"
    headers = get_stealth_headers(CONFIG['jwt_token'], referer)
    try:
        response = session.get(url, headers=headers, timeout=20, verify=False)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"[HTTP {response.status_code}] Failed to fetch page {page} for ID {ranking_id}")
    except Exception as e:
        print(f"Error requesting ranking API: {e}")
    return None

def fetch_movie_stream_exact(movie_id, title, se, ep, fallback_token, detail_path):
    if not detail_path:
        detail_path = re.sub(r'[^A-Za-z0-9-]+', '-', title).strip('-').lower() or "detail"

    target_url = f"{CONFIG['base_domain']}/movies/{detail_path}?id={movie_id}&type=/movie/detail&detailSe={se}&detailEp={ep}&lang=en"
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

    token = clean_token(session.cookies.get('mb_auth_token') or session.cookies.get('mb_token') or fallback_token)
    play_api_url = f"{CONFIG['play_api']}?subjectId={movie_id}&se={se}&ep={ep}&detailPath={detail_path}&streamSignType=1&supportCodecs%5Bh264%5D=1"
    
    api_headers = {
        'accept': 'application/json',
        'accept-language': 'en-US,en;q=0.9',
        'origin': CONFIG['base_domain'],
        'referer': target_url,
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-origin',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'x-client-info': '{"timezone":"Asia/Dhaka"}',
        'x-fetc-url': 'h5sec',
        'x-fetch-thief': 'everyday',
        'x-no-high-risk-restrict': '1',
        'x-request-lang': 'en',
        'x-vip-restrict': '1'
    }
    if token:
        api_headers['authorization'] = f"Bearer {token}"

    try:
        play_response = session.get(play_api_url, headers=api_headers, timeout=15, verify=False)
        if play_response.status_code != 200:
            print(f" [HTTP {play_response.status_code}: {play_response.text[:100]}] ", end="", flush=True)
            return None

        data = play_response.json()
        if not isinstance(data.get('data'), dict):
            print(f" [API Msg: {data.get('message')} | Code: {data.get('code')}] ", end="", flush=True)
            return None

        streams = data['data'].get('streams', [])
        dash = data['data'].get('dash', [])

        if not streams and not dash:
            print(f" [Empty Streams | vipLocked: {data['data'].get('vipLocked')}] ", end="", flush=True)
            return None

        final_url = None
        quality = None
        stream_type = 'm3u8'
        sign_cookie = ''

        # Priority MP4 (Safe resolution parsing)
        if streams:
            mp4_list = {}
            for st in streams:
                if st.get('url'):
                    res_str = str(st.get('resolutions', '')).strip()
                    res_num = int(res_str) if res_str.isdigit() else 0
                    mp4_list[res_num] = st

            if mp4_list:
                best_res = sorted(mp4_list.keys(), reverse=True)[0]
                best_mp4 = mp4_list[best_res]
                quality = f"{best_res}P" if best_res > 0 else "HD"
                final_url = best_mp4['url']
                stream_type = 'mp4'
                sign_cookie = best_mp4.get('signCookie', '')

        # Fallback DASH
        if not final_url and dash and dash[0].get('url'):
            quality = 'DASH'
            final_url = dash[0]['url']
            stream_type = 'dash'
            sign_cookie = dash[0].get('signCookie', '')

        if not final_url:
            print(f" [No playable URL | raw: {str(streams)[:100]}] ", end="", flush=True)
            return None

        return {
            'url': final_url,
            'quality': quality or 'HD',
            'streamType': stream_type,
            'signCookie': sign_cookie
        }
    except Exception as e:
        print(f" [Exception: {e}] ", end="", flush=True)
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

def format_to_desired_json(movie, stream_info, category_name):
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
        "category": category_name,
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
            "referer": f"{CONFIG['base_domain']}/",
            "origin": CONFIG['base_domain'],
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "cookie": str(stream_info.get('signCookie', '') if stream_info else ''),
            "sec-ch-ua-platform": "Windows",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "cross-site"
        }
    }

def scrape_ranking_list(item_config):
    ranking_id = item_config['id']
    category_name = item_config['category']
    output_file = item_config['output_file']

    print(f"\n====================================================")
    print(f" Category: {category_name} | ID: {ranking_id}")
    print(f" Output  : {os.path.basename(output_file)}")
    print(f"====================================================", flush=True)

    all_movies = []
    movies_map = {}
    seen_in_this_run = set()

    if os.path.exists(output_file):
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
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
        print(f"\n[{category_name} - PAGE {page}] Fetching ranking list...", flush=True)
        response = request_ranking_api(ranking_id, page)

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
                formatted = format_to_desired_json(movie, stream_info, category_name)
                all_movies.append(formatted)
                movies_map[str(mid)] = len(all_movies) - 1
                print(f"[Success! {formatted['resolution']}]", flush=True)

        if processed_this_page == 0:
            print("[Loop Detected] Server is returning duplicate pages. Ending scrape for this category.", flush=True)
            break

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(all_movies, f, ensure_ascii=False, indent=4)

        has_more = raw_data.get('hasMore', True) if isinstance(raw_data, dict) else True
        if not has_more:
            print(f"[FINISHED] Reached last page for {category_name}.", flush=True)
            break

        pages_scraped_in_batch += 1
        if CONFIG['cooldown_every_pages'] > 0 and (pages_scraped_in_batch % CONFIG['cooldown_every_pages'] == 0):
            print(f"\n[Break] Pausing for {CONFIG['cooldown_seconds']} seconds...", flush=True)
            time.sleep(CONFIG['cooldown_seconds'])
        else:
            time.sleep(CONFIG['delay_ms'] / 1000.0)

        page += 1

    print(f"[DONE] {category_name} -> Total movies saved: {len(all_movies)} ({output_file})", flush=True)

if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()

    auto_token = fetch_initial_token_and_cookie()
    if auto_token:
        CONFIG['jwt_token'] = auto_token
        print("[SUCCESS] Automatically fetched latest JWT token!", flush=True)
    else:
        print("[WARNING] No initial JWT token found, continuing with session cookies.", flush=True)

    for item_config in CONFIG['ranking_lists']:
        scrape_ranking_list(item_config)

    print("\n[ALL COMPLETED] All ranking lists have been processed.")
