import json
from datetime import datetime, timezone
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET

import yt_dlp

CHANNEL_URL = "https://www.youtube.com/@dkrapria/videos"
SECONDARY_CHANNEL_URL = "https://www.youtube.com/channel/UCokS_ORFCf6Ql_LBAFF1Ohg/videos"
SECONDARY_CHANNEL_CREDIT = "DkRapria Originals"
RSS_CHANNEL_IDS = {
    "DkRapria": "UCaruxZeR-k2RgO1qzvzdOhQ",
    "SunoDk": "UCokS_ORFCf6Ql_LBAFF1Ohg",
}
OUT = Path("latest-songs.json")
MAX_RESULTS = 40
MAX_SONGS = 8

# Keep devotional releases in the separate Bhakti Songs section.
DEVOTIONAL_TERMS = (
    "bhajan", "bhakti", "devotional", "mantra", "jaap", "jap", "chalisa",
    "aarti", "arti", "stotra", "kavach", "kirtan", "vrat", "katha",
    "shiv", "shiva", "mahakal", "mahadev", "bhole", "krishna", "radha",
    "hanuman", "bajrang", "mata", "devi", "durga", "santoshi", "ganesh",
    "ganesha", "shani", "surya", "vishnu", "laxmi", "lakshmi",
    "brihaspati", "ram ji", "ram naam", "sita", "geeta", "gita",
    "meditation", "relax music", "sukh dhund", "marzi rab", "rab ki",
    "sab dekh raha", "सब देख रहा", "वो सब देख रहा", "sukh ko dhoondhan", "sukh dhoondhan", "balak bana de",
    "ri maa", "pooja", "puja", "jagran"
)
KNOWN_DEVOTIONAL_IDS = {"IBhqbDGe8a8", "pKo-YZtCPqo", "XtZwYw7i_4k"}
EXCLUDED_VIDEO_IDS = {"HcmJWReEnrA"}
EXCLUDED_TITLE_TERMS = ()

# Verified releases that may not be returned consistently by the channel extractor.
# Preserve only direct platform URLs confirmed for each exact recording.
MANUAL_RELEASES = {
    "ivQeQKEF6qs": {
        "title": "Aurat Hone Ka Dard Part 2 Main Begunah Thi",
        "displayTitle": "औरत होने का दर्द 💔 | Part 2 – मैं बेगुनाह थी",
        "url": "https://music.youtube.com/watch?v=ivQeQKEF6qs",
        "thumbnail": "https://i.ytimg.com/vi/ivQeQKEF6qs/hqdefault.jpg",
        "published": "2026-11-05T00:00:00Z",
        "releaseDate": "2026-11-06",
        "duration": "5:19",
        "isrc": "INSN12635952",
        "genre": "Hindi Sad Song",
        "language": "Hindi",
        "artist": "DkRapria",
        "platforms": {
            "youtubeMusic": "https://music.youtube.com/watch?v=ivQeQKEF6qs",
            "youtube": "https://www.youtube.com/watch?v=ivQeQKEF6qs",
            "appleMusic": "https://music.apple.com/in/album/aurat-hone-ka-dard-part-2-main-begunah-thi/6830467425?i=6830467426",
            "soundcloud": "https://soundcloud.com/dkrapria/aurat-hone-ka-dard-part-2-main",
            "deezer": "https://www.deezer.com/us/track/4389723821",
            "spotify": "https://open.spotify.com/track/4VAvqD6MfgmLwBh14R8sRR",
            "amazonMusic": "https://music.amazon.com/tracks/B0HQ7C8VFS",
            "songdew": "https://songdew.com/songs/aurat-hone-ka-dard-part-2-main-begunah-thi-148784",
            "gaana": "https://gaana.com/song/aurat-hone-ka-dard-part-2-main-begunah-thi"
        }
    }
}


ATOM_NS = "{http://www.w3.org/2005/Atom}"
YOUTUBE_NS = "{http://www.youtube.com/xml/schemas/2015}"
MEDIA_NS = "{http://search.yahoo.com/mrss/}"


def get_rss_entries(channel_id: str) -> list[dict]:
    """Read YouTube RSS metadata so recent full-song uploads survive yt-dlp bot checks."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            root = ET.fromstring(response.read())
        rss_entries = []
        for entry in root.findall(f"{ATOM_NS}entry"):
            video_id = entry.findtext(f"{YOUTUBE_NS}videoId")
            title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
            published = entry.findtext(f"{ATOM_NS}published") or ""
            media_group = entry.find(f"{MEDIA_NS}group")
            description = (
                media_group.findtext(f"{MEDIA_NS}description", default="")
                if media_group is not None else ""
            )
            thumbnail_element = (
                media_group.find(f"{MEDIA_NS}thumbnail")
                if media_group is not None else None
            )
            thumbnail = (
                thumbnail_element.get("url", "")
                if thumbnail_element is not None else ""
            )
            if video_id and title:
                rss_entries.append({
                    "id": video_id,
                    "title": title,
                    "published": published,
                    "description": description,
                    "thumbnail": thumbnail,
                })
        return rss_entries
    except Exception as error:
        print(f"Could not read YouTube RSS entries for {channel_id}: {error}")
        return []


def is_devotional(title, video_id):
    normalized = title.casefold()
    return video_id in KNOWN_DEVOTIONAL_IDS or any(
        term in normalized for term in DEVOTIONAL_TERMS
    )


def get_published(entry):
    upload_date = entry.get("upload_date")
    if upload_date and len(str(upload_date)) == 8:
        date = str(upload_date)
        return f"{date[:4]}-{date[4:6]}-{date[6:8]}T00:00:00Z"
    timestamp = entry.get("timestamp")
    if timestamp:
        try:
            return datetime.fromtimestamp(float(timestamp), timezone.utc).isoformat()
        except (TypeError, ValueError, OverflowError):
            pass
    return ""


def get_thumbnail(entry, video_id, previous):
    thumbnail = entry.get("thumbnail")
    if isinstance(thumbnail, list):
        thumbnail = next(
            (item.get("url") for item in reversed(thumbnail)
             if isinstance(item, dict) and item.get("url")),
            "",
        )
    return thumbnail or previous.get("thumbnail") or (
        f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    )


def load_previous():
    if not OUT.exists():
        return {}
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        entries = data.get("songs", []) if isinstance(data, dict) else []
        return {
            (item.get("videoId") or f"__platform_only__:{item.get('title', '')}"): item
            for item in entries
            if isinstance(item, dict) and (
                (item.get("videoId") and item.get("videoId") not in EXCLUDED_VIDEO_IDS)
                or (
                    not item.get("videoId")
                    and item.get("title")
                    and isinstance(item.get("platforms"), dict)
                    and item.get("platforms")
                )
            )
        }
    except (OSError, json.JSONDecodeError):
        return {}


def main():
    previous_by_id = load_previous()
    rss_entries_by_channel = {
        name: get_rss_entries(channel_id)
        for name, channel_id in RSS_CHANNEL_IDS.items()
    }
    rss_published_by_channel = {
        name: {
            item["id"]: item["published"]
            for item in items
            if item.get("id") and item.get("published")
        }
        for name, items in rss_entries_by_channel.items()
    }
    options = {
        "extract_flat": "in_playlist",
        "playlistend": MAX_RESULTS,
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "socket_timeout": 30,
        "retries": 3,
        "extractor_retries": 3,
    }
    detail_options = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "socket_timeout": 12,
        "retries": 1,
        "extractor_retries": 1,
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        channel = None
        try:
            channel = ydl.extract_info(CHANNEL_URL, download=False)
        except Exception as error:
            print(f"Could not read DkRapria channel with yt-dlp: {error}")
        secondary_channel = None
        try:
            secondary_channel = ydl.extract_info(
                SECONDARY_CHANNEL_URL, download=False
            )
        except Exception as error:
            print(f"Could not read SunoDk channel: {error}")

    if not channel and not rss_entries_by_channel.get("DkRapria"):
        raise RuntimeError(
            "Could not read the DkRapria channel or its public RSS feed. "
            "Keeping the previous website feed unchanged."
        )

    # Include only non-devotional SunoDk uploads whose title explicitly credits
    # DkRapria. This keeps unrelated channel videos out of the artist feed.
    entries = [
        (entry, "DkRapria", False)
        for entry in ((channel.get("entries") or []) if channel else [])
        if entry
    ]
    if secondary_channel:
        entries.extend(
            (entry, "SunoDk", True)
            for entry in (secondary_channel.get("entries") or [])
            if entry
        )

    # RSS fallback adds only titled uploads whose description contains explicit
    # song credits. Hashtag-only Shorts and unrelated SunoDk uploads stay out.
    existing_video_ids = {
        (entry.get("id") or "").strip()
        for entry, _, _ in entries
        if entry and entry.get("id")
    }
    for source_channel, is_secondary in (("DkRapria", False), ("SunoDk", True)):
        for rss_entry in rss_entries_by_channel.get(source_channel, []):
            video_id = (rss_entry.get("id") or "").strip()
            title = (rss_entry.get("title") or "").strip()
            description = rss_entry.get("description") or ""
            if not video_id or not title or video_id in existing_video_ids:
                continue
            clean_title = title.split("#", 1)[0].strip(" |·-")
            description_lower = description.casefold()
            has_song_credits = (
                "song credits" in description_lower
                or "song:" in description_lower
            )
            if len(clean_title) < 5 or not has_song_credits:
                continue
            if is_secondary and "dkrapria originals" not in (
                title + " " + description
            ).casefold():
                continue
            if is_devotional(title, video_id):
                continue
            entries.append(({
                "id": video_id,
                "title": title,
                "thumbnail": rss_entry.get("thumbnail"),
            }, source_channel, is_secondary))
            existing_video_ids.add(video_id)

    candidates = []
    seen_video_ids = set()
    for entry, source_channel, is_secondary in entries:
        title = (entry.get("title") or "").strip()
        video_id = (entry.get("id") or "").strip()
        if (not title or not video_id or video_id in seen_video_ids
                or video_id in EXCLUDED_VIDEO_IDS
                or any(term in title.casefold() for term in EXCLUDED_TITLE_TERMS)):
            continue
        seen_video_ids.add(video_id)

        if is_secondary and "dkrapria originals" not in title.casefold():
            continue
        if is_devotional(title, video_id):
            continue

        previous = previous_by_id.get(video_id, {})
        published = (
            get_published(entry)
            or rss_published_by_channel.get(source_channel, {}).get(video_id)
            or previous.get("published", "")
        )
        candidates.append({
            "entry": entry,
            "source_channel": source_channel,
            "video_id": video_id,
            "title": title,
            "previous": previous,
            "published": published,
        })

    # Flat playlist entries sometimes omit upload_date. Enrich the newest
    # eligible candidates from each channel before sorting the combined feed.
    per_channel_counts = {}
    with yt_dlp.YoutubeDL(detail_options) as detail_ydl:
        for candidate in candidates:
            source_channel = candidate["source_channel"]
            per_channel_counts[source_channel] = (
                per_channel_counts.get(source_channel, 0) + 1
            )
            needs_duration = (
                not candidate["entry"].get("duration")
                and not candidate["previous"].get("duration")
            )
            if per_channel_counts[source_channel] > MAX_SONGS:
                continue
            if candidate["published"] and not needs_duration:
                continue
            try:
                details = detail_ydl.extract_info(
                    f"https://www.youtube.com/watch?v={candidate['video_id']}",
                    download=False,
                )
                if details:
                    candidate["published"] = (
                        get_published(details)
                        or rss_published_by_channel.get(source_channel, {}).get(candidate["video_id"])
                        or candidate["published"]
                    )
                    if details.get("duration"):
                        candidate["entry"]["duration"] = details["duration"]
            except Exception as error:
                print(
                    f"Could not read upload date for "
                    f"{candidate['video_id']}: {error}"
                )

    candidates.sort(
        key=lambda item: (
            item["previous"].get("releaseDate")
            or item["published"]
            or ""
        ),
        reverse=True,
    )
    songs = []

    for candidate in candidates[:MAX_SONGS]:
        entry = candidate["entry"]
        source_channel = candidate["source_channel"]
        video_id = candidate["video_id"]
        title = candidate["title"]
        previous = candidate["previous"]
        published = candidate["published"]

        # A channel video ID is a direct YouTube URL, not proof of a
        # matching YouTube Music track. Preserve only manually verified
        # YouTube Music watch URLs; never synthesize them from video IDs.
        platforms = (
            dict(previous.get("platforms", {}))
            if isinstance(previous.get("platforms"), dict)
            else {}
        )
        youtube_url = f"https://www.youtube.com/watch?v={video_id}"
        platforms["youtube"] = youtube_url

        music_url = platforms.get("youtubeMusic")
        if not isinstance(music_url, str) or not music_url.startswith(
            "https://music.youtube.com/watch?v="
        ):
            music_url = ""

        primary_url = music_url or platforms["youtube"]
        song = dict(previous)
        song.update({
            "title": title,
            "videoId": video_id,
            "url": primary_url,
            "thumbnail": get_thumbnail(entry, video_id, previous),
            "published": published,
        })

        duration = entry.get("duration")
        if duration and not song.get("duration"):
            try:
                total_seconds = int(float(duration))
                song["duration"] = (
                    f"{total_seconds // 60}:{total_seconds % 60:02d}"
                )
            except (TypeError, ValueError, OverflowError):
                pass

        if source_channel == "SunoDk":
            song["artist"] = SECONDARY_CHANNEL_CREDIT
            song["sourceChannel"] = "SunoDk"
            song.setdefault("genre", "Hindi Original Song")
            song.setdefault("language", "Hindi")
        else:
            song.pop("artist", None)
            song.pop("sourceChannel", None)

        song["platforms"] = platforms
        songs.append(song)

    # If the secondary channel is temporarily unavailable, retain previously
    # verified SunoDk uploads rather than silently dropping them from the feed.
    present_ids = {song.get("videoId") for song in songs}
    for video_id, previous in previous_by_id.items():
        if previous.get("sourceChannel") == "SunoDk" and video_id not in present_ids:
            songs.append(previous)
            present_ids.add(video_id)

    # Retain verified distributor releases even when their Topic/channel upload
    # is not returned by the two channel feeds. Manual metadata overrides stale data.
    for video_id, metadata in MANUAL_RELEASES.items():
        manual_song = dict(previous_by_id.get(video_id, {}))
        manual_song.update(metadata)
        manual_song["videoId"] = video_id
        manual_song["platforms"] = dict(metadata["platforms"])
        manual_song["url"] = (
            manual_song["platforms"].get("youtubeMusic")
            or manual_song["platforms"].get("youtube")
            or ""
        )
        songs = [song for song in songs if song.get("videoId") != video_id]
        songs.append(manual_song)

    # Retain verified distributor-only singles that have no channel video ID.
    # Their direct platform links remain available without inventing a video ID.
    for key, previous in previous_by_id.items():
        if not key.startswith("__platform_only__:"):
            continue
        title = previous.get("title")
        if title and not any(song.get("title") == title for song in songs):
            songs.append(previous)

    if not songs:
        raise RuntimeError(
            "The channel was read, but no eligible songs were found. "
            "Keeping the previous website feed unchanged."
        )

    # Prefer verified distributor release dates; fall back to the YouTube upload date.
    songs.sort(key=lambda item: item.get("releaseDate") or item.get("published") or "", reverse=True)
    payload = {
        "source": "DkRapria official YouTube channel + SunoDk uploads credited to DkRapria Originals + verified distributor releases",
        "channelUrl": CHANNEL_URL,
        "sourceChannels": [CHANNEL_URL, SECONDARY_CHANNEL_URL],
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "songs": songs[:MAX_SONGS],
    }

    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {len(payload['songs'])} latest non-devotional releases.")


if __name__ == "__main__":
    main()
