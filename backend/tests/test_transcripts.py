import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from requests import Response, Session
from requests.exceptions import ProxyError

from app.services.summarizer import VideoSummarizer
from app.services.transcripts import fetch_transcript

VIDEO_ID = "UceVAUQfJmU"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}&t=927s"
WEBSHARE = {"WEBSHARE_USERNAME": "user-rotate", "WEBSHARE_PASSWORD": "secret"}


def response(body, status=200):
    result = Response()
    result.status_code = status
    result._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    return result


def watch():
    return response('{"INNERTUBE_API_KEY":"test-key"}')


def player(language="en"):
    track = {
        "languageCode": language,
        "name": {"runs": [{"text": language}]},
        "baseUrl": "https://www.youtube.com/api/timedtext",
    }
    return response(
        {
            "playabilityStatus": {"status": "OK"},
            "captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [track]}},
        }
    )


class TranscriptTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.sleep = self.enterContext(patch("app.services.transcripts.time.sleep"))
        self.send = self.enterContext(patch.object(Session, "send", autospec=True))

    def test_timestamped_url_recovers_from_player_block_and_caption_rate_limit(self):
        os.environ.update(WEBSHARE)
        blocked = response(
            {
                "playabilityStatus": {
                    "status": "LOGIN_REQUIRED",
                    "reason": "Sign in to confirm you’re not a bot",
                }
            }
        )
        self.send.side_effect = [
            watch(),
            blocked,
            watch(),
            player(),
            response("", 429),
            watch(),
            player(),
            response(
                '<transcript><text start="0">Hello</text><text start="1">world</text></transcript>'
            ),
        ]
        with (
            self.assertLogs("app.services.transcripts") as logs,
            patch("app.services.summarizer.httpx.get") as metadata,
        ):
            metadata.return_value.json.return_value = {
                "title": "Test video",
                "author_name": "Test",
            }
            metadata.return_value.status_code = 200
            result = VideoSummarizer().analyze(URL)

        self.assertEqual(result.transcript, "Hello world")
        self.assertEqual(result.video.url, URL)
        self.assertEqual(self.sleep.call_count, 2)
        calls = self.send.call_args_list
        self.assertEqual(json.loads(calls[1].args[1].body)["videoId"], VIDEO_ID)
        sessions = [call.args[0] for call in calls]
        self.assertEqual(len(set(sessions)), 3)
        self.assertEqual(
            sessions, [sessions[0]] * 2 + [sessions[2]] * 3 + [sessions[5]] * 3
        )
        users = [urlsplit(call.kwargs["proxies"]["https"]).username for call in calls]
        self.assertEqual(users, ["user-GB-rotate"] * 5 + ["user-rotate"] * 3)
        self.assertTrue(all(call.kwargs["timeout"] for call in calls))
        self.assertNotIn("secret", str(logs.output))

    def test_webshare_location_is_configurable_and_takes_priority(self):
        os.environ.update(
            WEBSHARE,
            PROXY_URL="http://other.invalid",
            HTTPS_PROXY="http://host.invalid",
        )
        for username, country, expected in [
            ("user-rotate", "ie", "user-IE-rotate"),
            ("user", "", "user-rotate"),
            ("user-US-rotate", "ie", "user-US-rotate"),
        ]:
            with self.subTest(username=username, country=country):
                os.environ.update(WEBSHARE_USERNAME=username, WEBSHARE_COUNTRY=country)
                self.send.side_effect = [
                    watch(),
                    player(),
                    response('<transcript><text start="0">Hi</text></transcript>'),
                ]
                self.assertEqual(fetch_transcript(VIDEO_ID), "Hi")
                proxy = self.send.call_args.kwargs["proxies"]["https"]
                self.assertEqual(urlsplit(proxy).username, expected)
                self.sleep.assert_not_called()

    def test_permanent_block_is_bounded_and_has_no_deployment_instructions(self):
        self.send.return_value = response("", 429)
        with (
            self.assertLogs("app.services.transcripts"),
            self.assertRaisesRegex(RuntimeError, "try again") as err,
        ):
            fetch_transcript(VIDEO_ID)
        self.assertEqual(self.send.call_count, 2)
        self.assertFalse(self.send.call_args.kwargs["proxies"])
        self.assertNotIn("PROXY_URL", str(err.exception))

    def test_proxy_connection_errors_never_leak_credentials_or_fall_back_to_direct(
        self,
    ):
        os.environ["PROXY_URL"] = "http://user:secret@proxy.invalid"
        self.send.side_effect = ProxyError(os.environ["PROXY_URL"])
        with (
            self.assertLogs("app.services.transcripts") as logs,
            self.assertRaises(RuntimeError) as err,
        ):
            fetch_transcript(VIDEO_ID)
        self.assertEqual(self.send.call_count, 2)
        for call in self.send.call_args_list:
            self.assertEqual(call.kwargs["proxies"]["https"], os.environ["PROXY_URL"])
        self.assertNotIn("secret", str(err.exception))
        self.assertNotIn("secret", str(logs.output))

    def test_unavailable_captions_are_not_retried(self):
        for data, message in [
            (response({"playabilityStatus": {"status": "OK"}}), "no captions"),
            (player("fr"), "No English transcript"),
            (
                response(
                    {
                        "playabilityStatus": {
                            "status": "UNPLAYABLE",
                            "reason": "Video blocked",
                        }
                    }
                ),
                "unavailable",
            ),
        ]:
            with self.subTest(message=message):
                self.send.side_effect = [watch(), data]
                with self.assertRaisesRegex(RuntimeError, message):
                    fetch_transcript(VIDEO_ID)
                self.sleep.assert_not_called()
