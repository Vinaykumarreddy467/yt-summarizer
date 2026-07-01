import os
import re
import logging
from fastmcp import FastMCP
from youtube_transcript_api import YouTubeTranscriptApi

# =====================================================================
# 🪵 LOGGING CONFIGURATION
# =====================================================================
# We write exclusively to a physical file. 
# Crucial: Do NOT log to stdout (sys.stdout) because FastMCP uses stdout 

LOG_FILE_PATH = os.path.join(os.path.dirname(__file__), "youtube_mcp_server.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, encoding="utf-8")
    ]
)
logger = logging.getLogger("YouTubeSummarizer")

logger.info("Initializing YouTube Summarizer MCP Server...")

# Initialize FastMCP
mcp = FastMCP("YouTube Summarizer")


def extract_video_id(url: str) -> str:
    """Extract the 11-character YouTube video ID from various URL formats."""
    logger.debug(f"Attempting to extract ID from URL: {url}")
    pattern = r"(?:v=|\/shorts\/|\/embed\/|\/v\/|youtu\.be\/)([a-zA-Z0-9_-]{11})"
    match = re.search(pattern, url)
    
    if match:
        video_id = match.group(1)
        logger.info(f"Successfully extracted video ID: {video_id}")
        return video_id
        
    logger.warning(f"Failed to parse video ID from URL: {url}")
    return None


def fetch_transcript_text(video_id: str) -> str:
    """Helper function shared across Tools and Resources to fetch data."""
    logger.info(f"Initiating transcript fetch via API for ID: {video_id}")
    try:
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id)
        full_text = " ".join(snippet.text for snippet in transcript)
        
        logger.info(f"Successfully fetched transcript for ID: {video_id} ({len(full_text)} characters)")
        return full_text
        
    except Exception as e:
        error_msg = f"Error: Could not retrieve transcript.\nDetails: {str(e)}"
        logger.error(f"API Error fetching ID {video_id}: {str(e)}", exc_info=True)
        return error_msg


# =====================================================================
# 🛠️ TOOL IMPLEMENTATION
# =====================================================================
@mcp.tool()
def get_youtube_transcript(video_url: str) -> str:
    """Fetch the transcript of a YouTube video using its full URL."""
    logger.info(f"Tool executed: get_youtube_transcript requested for URL: {video_url}")
    video_id = extract_video_id(video_url)
    
    if not video_id:
        return "Error: Invalid YouTube URL."
        
    return fetch_transcript_text(video_id)


# =====================================================================
# 📚 RESOURCE IMPLEMENTATION
# =====================================================================
@mcp.resource("youtube://transcript/{video_id}")
def youtube_transcript_resource(video_id: str) -> str:
    """Read-only access to a specific YouTube video transcript via its 11-character video ID."""
    logger.info(f"Resource requested via URI match: youtube://transcript/{video_id}")
    return fetch_transcript_text(video_id)


# =====================================================================
# 📝 PROMPT IMPLEMENTATION
# =====================================================================
@mcp.prompt()
def summarize_video(video_url: str, format_style: str = "bullet points") -> str:
    """Generate a template instruction to extract key insights from a YouTube video."""
    logger.info(f"Prompt macro executed: summarize_video with style: {format_style}")
    video_id = extract_video_id(video_url)
    
    if not video_id:
        logger.warning("Prompt generation aborted due to invalid URL payload.")
        return "Error: Please provide a valid YouTube URL to build the summary prompt."
        
    logger.info(f"Prompt template built successfully for context resource: youtube://transcript/{video_id}")
    return f"""You are a research assistant. 
Please look at the transcript resource located at: youtube://transcript/{video_id}

Provide a comprehensive, high-density summary of the material.
Deliver your final response strictly using {format_style}."""


if __name__ == "__main__":
    logger.info("Starting up FastMCP process runtime...")
    mcp.run()
