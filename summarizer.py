"""
YouTube Summarizer MCP Server

Exposes a YouTube transcript as tools, resources, and a prompt.
Agents can fetch raw text, search by keyword, get timestamped output,
or pull transcript stats — all without the YouTube Data API.

Run:  mcp run summarizer.py
"""

import re
import logging
from fastmcp import FastMCP
from youtube_transcript_api import YouTubeTranscriptApi

# ── logging ───────────────────────────────────────────────────────────────────
# File only — MCP uses stdout for protocol messages, so console logging
# would corrupt the transport.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("youtube_mcp_server.log", encoding="utf-8")],
)
log = logging.getLogger("summarizer")

# ── server ───────────────────────────────────────────────────────────────────
mcp = FastMCP("YouTube Summarizer")


# ── helpers ───────────────────────────────────────────────────────────────────

def extract_video_id(url: str) -> str | None:
    """Pull the 11-char YouTube video ID from common URL formats."""
    m = re.search(r"(?:v=|\/shorts\/|\/embed\/|\/v\/|youtu\.be\/)([\w-]{11})", url)
    return m.group(1) if m else None


def _snippets(video_id: str) -> list | None:
    """Return the raw snippet list, or None on error."""
    try:
        return list(YouTubeTranscriptApi().fetch(video_id))
    except Exception as e:
        log.error("fetch failed for %s: %s", video_id, e)
        return None


def _secs(seconds: float) -> str:
    """Format seconds as MM:SS or H:MM:SS."""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ── tools ────────────────────────────────────────────────────────────────────

@mcp.tool()
def get_youtube_transcript(video_url: str) -> str:
    """
    Fetch the full plain-text transcript of a YouTube video.
    Best for agents that want all text at once.
    """
    video_id = extract_video_id(video_url)
    if not video_id:
        return "Error: Invalid YouTube URL."
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."
    log.info("transcript fetched: %s (%d snippets)", video_id, len(snippets))
    return " ".join(s.text for s in snippets)


@mcp.tool()
def search_transcript(video_url: str, keyword: str) -> str:
    """
    Search inside a video transcript and return matching lines with timestamps.
    Case-insensitive. Helpful when an agent needs to find a specific topic.
    """
    video_id = extract_video_id(video_url)
    if not video_id:
        return "Error: Invalid YouTube URL."
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."

    kw = keyword.lower()
    matches = [s for s in snippets if kw in s.text.lower()]
    if not matches:
        return f"No matches found for \"{keyword}\"."

    lines = [f"[{_secs(s.start)}] {s.text.strip()}" for s in matches]
    log.info("search '%s' in %s: %d hits", keyword, video_id, len(matches))
    return "\n".join(lines)


@mcp.tool()
def get_timestamped_transcript(video_url: str) -> str:
    """
    Return the full transcript with [MM:SS] timestamps on each line.
    Useful when an agent needs to cite specific moments in the video.
    """
    video_id = extract_video_id(video_url)
    if not video_id:
        return "Error: Invalid YouTube URL."
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."

    lines = [f"[{_secs(s.start)}] {s.text.strip()}" for s in snippets]
    log.info("timestamped transcript fetched: %s", video_id)
    return "\n".join(lines)


# ── resources ────────────────────────────────────────────────────────────────

@mcp.resource("youtube://transcript/{video_id}")
def transcript_resource(video_id: str) -> str:
    """Full plain-text transcript for any video."""
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."
    return " ".join(s.text for s in snippets)


@mcp.resource("youtube://transcript/{video_id}/segments")
def transcript_segments_resource(video_id: str) -> str:
    """Full transcript as timed segments — one line per snippet with timestamp."""
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."
    return "\n".join(
        f"[{_secs(s.start)}] {s.text.strip()}" for s in snippets
    )


@mcp.resource("youtube://transcript/{video_id}/stats")
def transcript_stats_resource(video_id: str) -> str:
    """
    Transcript statistics: word count, reading time, duration, language info.
    Agents can read this first to decide whether the transcript is worth processing.
    """
    snippets = _snippets(video_id)
    if snippets is None:
        return "Error: Could not retrieve transcript."

    total_chars = sum(len(s.text) for s in snippets)
    total_words = sum(len(s.text.split()) for s in snippets)
    last = snippets[-1]
    duration_secs = last.start + last.duration
    # rough: 238 words/min avg reading speed
    reading_time_min = total_words / 238

    lines = [
        f"Video ID:        {video_id}",
        f"Snippets:        {len(snippets)}",
        f"Total words:     {total_words:,}",
        f"Total chars:     {total_chars:,}",
        f"Duration:        {_secs(duration_secs)}",
        f"Reading time:    {reading_time_min:.1f} min",
    ]
    log.info("stats fetched: %s (%d words)", video_id, total_words)
    return "\n".join(lines)


# ── prompt ───────────────────────────────────────────────────────────────────

@mcp.prompt()
def summarize_video(video_url: str, format_style: str = "bullet points") -> str:
    """Generate a prompt template that asks an LLM to summarize a video."""
    video_id = extract_video_id(video_url)
    if not video_id:
        return "Error: Invalid YouTube URL."

    log.info("summarize prompt built for %s (%s)", video_id, format_style)
    return (
        "You are a research assistant. "
        f"Please look at the transcript resource at: youtube://transcript/{video_id}\n\n"
        "Provide a comprehensive, high-density summary of the material. "
        f"Deliver your final response strictly using {format_style}."
    )


if __name__ == "__main__":
    log.info("YouTube Summarizer MCP server starting")
    mcp.run()
