
def format_to_desired_json(movie, stream_info, category_name):

    release_date = str(
        movie.get('releaseDate') or movie.get('year') or ''
    )

    year_match = re.search(r'(\d{4})', release_date)
    year = year_match.group(1) if year_match else ''

    raw_title = str(
        movie.get('title') or movie.get('name') or 'Unknown'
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
        g.strip() for g in raw_genres
        if isinstance(g, str) and g.strip()
    ] or ["Unknown"]

    director = 'Unknown'

    staff_list = movie.get('staffList', [])

    if isinstance(staff_list, list) and staff_list:

        directors = [
            s['name']
            for s in staff_list
            if isinstance(s, dict)
            and str(s.get('staffType')) == '2'
            and s.get('name')
        ]

        director = (
            ', '.join(directors)
            if directors
            else staff_list[0].get('name', 'Unknown')
        )

    trailer_url = extract_trailer_url(
        movie.get('trailer') or movie.get('trailerUrl')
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

    api_headers = stream_info.get('headers') or {}

    # Keep exact JSON header names and lowercase format.
    output_headers = {
        "referer": api_headers.get(
            "Referer",
            api_headers.get("referer", "https://movieboxwatch.com/")
        ),
        "origin": api_headers.get(
            "Origin",
            api_headers.get("origin", "https://movieboxwatch.com")
        ),
        "user_agent": api_headers.get(
            "User-Agent",
            api_headers.get(
                "user_agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/161.0.8219.4 Safari/537.36"
            )
        ),
        "cookie": str(stream_info.get('signCookie', '')),
        "sec-ch-ua-platform": "Windows",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    }

    return {
        "id": str(movie.get('subjectId') or movie.get('id') or ''),
        "title": title_with_year,
        "director": director,
        "releaseDate": release_date,
        "category": category_name,
        "genre": genres,
        "language": str(
            movie.get('language') or movie.get('corner') or 'Unknown'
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
        "triler": trailer_url,
        "quality": "HD",
        "resolution": str(stream_info.get('quality', 'HD')),
        "streamType": str(stream_info.get('streamType', 'mp4')),
        "headers": output_headers
    }
