"""Fetch public English captions for video analysis."""

import logging
import os
import time

from requests import Session
from requests.exceptions import ConnectionError, RetryError, Timeout
from youtube_transcript_api import (
    AgeRestricted,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeTranscriptApi,
)
from youtube_transcript_api.proxies import (
    GenericProxyConfig,
    ProxyConfig,
    WebshareProxyConfig,
)

logger = logging.getLogger(__name__)


class _TranscriptSession(Session):
    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", (5, 12))
        # Explicit proxy settings should win over a host-wide HTTPS_PROXY.
        kwargs.setdefault("proxies", self.proxies.copy())
        return super().request(method, url, **kwargs)


def _proxy_attempts() -> tuple[ProxyConfig | None, ...]:
    username = os.getenv("WEBSHARE_USERNAME", "").strip()
    password = os.getenv("WEBSHARE_PASSWORD")
    if username and password:
        # The unrestricted pool frequently triggers YouTube's bot check.
        country = os.getenv("WEBSHARE_COUNTRY", "GB").strip()
        general = WebshareProxyConfig(username, password)
        preferred = general
        # Preserve filters already included in a Webshare username.
        if country and "-" not in username.removesuffix("-rotate"):
            preferred = WebshareProxyConfig(
                username, password, filter_ip_locations=[country]
            )
        return preferred, preferred, general, general

    proxy_url = os.getenv("PROXY_URL", "").strip()
    proxy = GenericProxyConfig(https_url=proxy_url) if proxy_url else None
    return proxy, proxy


def _download(video_id: str, proxy: ProxyConfig | None) -> str:
    # Apply the proxy to the session so the library won't rotate mid-fetch
    # or run nested retries. A fresh session also isolates concurrent jobs.
    with _TranscriptSession() as session:
        if proxy:
            session.proxies.update(proxy.to_requests_dict())
        client = YouTubeTranscriptApi(http_client=session)
        fetched = client.fetch(video_id, languages=["en"])
        return " ".join(snippet.text for snippet in fetched)


def fetch_transcript(video_id: str) -> str:
    """Retry the entire download, including the final caption request."""
    attempts = _proxy_attempts()
    for attempt, proxy in enumerate(attempts, start=1):
        try:
            return _download(video_id, proxy)
        except TranscriptsDisabled as exc:
            raise RuntimeError(
                "This video has no captions/subtitles available."
            ) from exc
        except NoTranscriptFound as exc:
            raise RuntimeError("No English transcript found for this video.") from exc
        except AgeRestricted as exc:
            raise RuntimeError(
                "YouTube requires sign-in to view this age-restricted video."
            ) from exc
        except (VideoUnavailable, VideoUnplayable) as exc:
            raise RuntimeError(
                "This video is unavailable. Check that it is public and playable."
            ) from exc
        except (RequestBlocked, ConnectionError, Timeout, RetryError) as exc:
            # IpBlocked (HTTP 429) is a subclass of RequestBlocked.
            logger.warning(
                "Transcript attempt %d/%d via %s failed (%s)",
                attempt,
                len(attempts),
                type(proxy).__name__ if proxy else "direct",
                type(exc).__name__,
            )
            if attempt < len(attempts):
                time.sleep(0.5 * 2 ** (attempt - 1))
                continue
            message = (
                "YouTube is temporarily blocking transcript requests. Please try again in a few minutes."
                if isinstance(exc, RequestBlocked)
                else "Could not connect to YouTube. Please try again shortly."
            )
            raise RuntimeError(message) from exc
        except Exception as exc:
            # Network exceptions can include credentials or signed caption URLs.
            logger.warning("Transcript retrieval failed (%s)", type(exc).__name__)
            raise RuntimeError(
                "Could not retrieve the YouTube transcript. Please try again later."
            ) from exc
