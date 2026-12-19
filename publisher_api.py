"""Google and Meta API calls for the scheduled Shorts uploader."""

import base64
import hashlib
import json
import re
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

YOUTUBE = "https://www.googleapis.com/youtube/v3"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = " ".join(
    f"https://www.googleapis.com/auth/{scope}" for scope in ("youtube.upload", "youtube.readonly")
)
META_PERMISSIONS = "pages_show_list, pages_read_engagement, pages_manage_posts"
INSTAGRAM_PERMISSIONS = "pages_show_list, pages_read_engagement, instagram_basic, instagram_content_publish"
META_VERSION = "v27.0"


class PublishError(Exception):
    pass


class ConnectionFailure(PublishError):
    pass


class APIError(PublishError):
    def __init__(self, status, payload):
        self.status = status
        debug = payload.get("debug_info")
        debug = debug if isinstance(debug, dict) else {}
        self.processing_failed = (
            status == 400 and str(debug.get("message", "")).strip().rstrip(".").casefold()
            == "request processing failed"
        )
        self.retry_upload = debug.get("retriable") is True or (
            debug.get("retriable") is not False and self.processing_failed
        )
        error = payload.get("error", {})
        self.subcode = error.get("error_subcode") if isinstance(error, dict) else None
        self.code = error.get("code") if isinstance(error, dict) else None
        self.transient = isinstance(error, dict) and error.get("is_transient") is True
        reason = error
        if isinstance(error, dict):
            details = error.get("errors") or []
            reason = details[0].get("reason") if details else error.get("error_subcode") or error.get("code")
            if self.code == 190:
                subcode = str(error.get("error_subcode", ""))
                code_label = f"error 190, subcode {subcode}" if re.fullmatch(r"[0-9]+", subcode) else "error 190"
                super().__init__(
                    f"Meta rejected the access token ({code_label})."
                )
                return
        suffix = f" ({reason})" if re.fullmatch(r"[a-zA-Z0-9_]+", str(reason or "")) else ""
        super().__init__(f"API returned HTTP {status}{suffix}.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def meta_upload_detail(payload, headers, token):
    """Keep Meta's diagnostic fields while omitting credentials and session URLs."""
    debug = payload.get("debug_info")
    error = payload.get("error")
    debug = debug if isinstance(debug, dict) else {}
    error = error if isinstance(error, dict) else {}
    message = debug.get("message") or error.get("error_user_msg") or error.get("message")
    parts = []
    if isinstance(debug.get("retriable"), bool):
        parts.append(f"Meta retriable={debug['retriable']}")
    if isinstance(message, str):
        if token:
            message = message.replace(token, "[redacted]")
        message = re.sub(r"https?://\S+", "[URL]", message)
        message = re.sub(r"(?i)\b(?:OAuth|Bearer)\s+[A-Za-z0-9._~-]{20,}", "[credential]", message)
        message = " ".join(message.split())[:400]
        if message:
            parts.append(message)
    trace = error.get("fbtrace_id") or headers.get("x-fb-request-id") or headers.get("x-fb-trace-id")
    if isinstance(trace, str) and trace != token and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", trace):
        parts.append(f"Meta trace {trace}")
    return " | ".join(parts)


def request(url, *, method="GET", query=None, form=None, body=None, headers=None, allow=(),
            instagram_upload=False):
    if query:
        url += "?" + urlencode(query)
    headers = dict(headers or {})
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode()
    req = Request(url, data=body, headers=headers, method=method)
    try:
        try:
            response = build_opener(NoRedirect()).open(req, timeout=90)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            try:
                payload = json.loads(raw) if raw else {}
            except (ValueError, UnicodeError):
                payload = {}
                if 200 <= response.code < 300:
                    raise PublishError("The API returned an unreadable response.") from None
            if not isinstance(payload, dict):
                raise PublishError("The API returned an unexpected response.")
            if (response.code not in allow and not 200 <= response.code < 300) or payload.get("error"):
                error = APIError(response.code, payload)
                if instagram_upload:
                    token = headers.get("Authorization", "").partition(" ")[2]
                    detail = meta_upload_detail(payload, response.headers, token)
                    error.args = (f"Instagram video upload failed. {error}" + (f" {detail}" if detail else ""),)
                raise error
            return response.code, response.headers, payload
    except (URLError, OSError) as error:
        raise ConnectionFailure(f"The API connection failed ({type(error).__name__}).") from None


def upload_url(url, host):
    parts = urlsplit(url or "")
    if parts.scheme != "https" or parts.netloc != host:
        raise PublishError("The platform did not return a valid upload session.")
    return url


def google_consent(client):
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path)
            query = parse_qs(path.query)
            if path.path != "/" or query.get("state") != [state]:
                self.send_error(400, "Invalid authorization callback")
                return
            result.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Authorization response received. Return to the uploader.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        redirect = f"http://127.0.0.1:{server.server_port}/"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client["client_id"], "redirect_uri": redirect, "response_type": "code",
            "scope": GOOGLE_SCOPES, "state": state, "access_type": "offline", "prompt": "consent",
            "code_challenge": challenge, "code_challenge_method": "S256",
        })
        if not webbrowser.open(url):
            print(f"Open this Google authorization link in your browser:\n{url}")
        deadline = time.monotonic() + 180
        while not result and time.monotonic() < deadline:
            server.handle_request()
    if not result.get("code"):
        raise PublishError("Google authorization was declined or timed out.")
    _, _, token = request(GOOGLE_TOKEN, method="POST", form={
        **client, "code": result["code"][0], "code_verifier": verifier,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    })
    if not token.get("refresh_token"):
        raise PublishError("Google did not grant offline access. Reconnect and grant both permissions.")
    return {**client, "refresh_token": token["refresh_token"]}


class YouTube:
    def __init__(self, credentials):
        self.credentials = credentials
        self.token = None
        self.expires = 0

    def auth(self):
        if time.monotonic() >= self.expires:
            try:
                _, _, data = request(GOOGLE_TOKEN, method="POST", form={
                    key: self.credentials[key] for key in ("client_id", "client_secret", "refresh_token")
                } | {"grant_type": "refresh_token"})
            except APIError as error:
                raise PublishError(f"Google sign-in could not be refreshed. Reconnect YouTube. {error}") from None
            if not data.get("access_token"):
                raise PublishError("Google did not return an access token.")
            self.token = data["access_token"]
            self.expires = time.monotonic() + max(0, int(data.get("expires_in", 3600)) - 60)
        return {"Authorization": f"Bearer {self.token}"}

    def channel(self):
        _, _, data = request(f"{YOUTUBE}/channels", query={"mine": "true", "part": "snippet"},
                             headers=self.auth())
        channels = data.get("items", [])
        if len(channels) != 1:
            raise PublishError("Google did not identify one channel. Sign in as the destination YouTube channel.")
        return {"id": channels[0]["id"], "name": channels[0]["snippet"]["title"]}

    def start(self, job):
        metadata = {
            "snippet": {
                "title": job["title"], "description": job["description"], "categoryId": "20",
            },
            "status": {"privacyStatus": "private", "publishAt": job["publish_at"],
                       "selfDeclaredMadeForKids": job["made_for_kids"]},
        }
        if job["tags"]:
            metadata["snippet"]["tags"] = job["tags"]
        _, headers, _ = request("https://www.googleapis.com/upload/youtube/v3/videos", method="POST",
                                query={"uploadType": "resumable", "part": "snippet,status"},
                                headers=self.auth() | {"Content-Type": "application/json; charset=UTF-8",
                                                       "X-Upload-Content-Type": "video/mp4",
                                                       "X-Upload-Content-Length": str(job["size"])},
                                body=json.dumps(metadata).encode())
        return upload_url(headers.get("Location"), "www.googleapis.com")

    def resume(self, session, size):
        code, headers, data = request(upload_url(session, "www.googleapis.com"), method="PUT", body=b"",
                                      headers=self.auth() | {"Content-Range": f"bytes */{size}"}, allow=(308,))
        if code != 308:
            return data.get("id"), size
        match = re.fullmatch(r"bytes=0-(\d+)", headers.get("Range", ""))
        return None, int(match[1]) + 1 if match else 0

    def send(self, session, stream, size, offset):
        if not 0 <= offset < size:
            raise PublishError("YouTube has the bytes and has not returned a video ID yet. Retry to check the session.")
        stream.seek(offset)
        _, _, data = request(upload_url(session, "www.googleapis.com"), method="PUT", body=stream,
                             headers=self.auth() | {"Content-Type": "video/mp4",
                                                    "Content-Length": str(size - offset),
                                                    "Content-Range": f"bytes {offset}-{size - 1}/{size}"})
        if not data.get("id"):
            raise PublishError("YouTube has not returned the video ID. Retry to check the session.")
        return data["id"]

    def video(self, video_id):
        _, _, data = request(f"{YOUTUBE}/videos",
                             query={"part": "status,processingDetails", "id": video_id}, headers=self.auth())
        return next(iter(data.get("items", [])), {})


class Facebook:
    def __init__(self, credentials):
        self.credentials = credentials
        self.token = credentials["token"]
        version = credentials.get("version", META_VERSION)
        if not re.fullmatch(r"v\d+\.\d+", version):
            raise PublishError("Enter a Meta API version in the form v27.0.")
        self.base = f"https://graph.facebook.com/{version}"

    def graph(self, path, *, query=None, form=None):
        _, _, data = request(f"{self.base}/{path}", method="POST" if form else "GET", query=query,
                             form=form, headers={"Authorization": f"Bearer {self.token}"})
        return data

    def pages(self):
        query = {"fields": "id,name,access_token,tasks", "limit": 100}
        while True:
            result = self.graph("me/accounts", query=query)
            yield from result.get("data", [])
            paging = result.get("paging", {})
            after = paging.get("cursors", {}).get("after")
            if not paging.get("next") or not after or after == query.get("after"):
                return
            query["after"] = after

    def page_by_id(self, page_id):
        page = self.graph(page_id, query={"fields": "id,name,access_token"})
        if not page.get("access_token"):
            raise PublishError(
                "Meta did not issue a token for this Page. Check that the app authorization includes this Page "
                "and that your Facebook profile has access to publish content."
            )
        identity = Facebook({"token": page["access_token"]}).graph("me", query={"fields": "id,name"})
        if str(identity.get("id")) != page_id or not identity.get("name"):
            raise PublishError("Meta did not confirm that the Page token belongs to the requested Page.")
        return {"id": page_id, "name": identity["name"], "access_token": page["access_token"]}

    def start(self):
        data = self.graph(f"{self.credentials['id']}/video_reels", form={"upload_phase": "start"})
        session = upload_url(data.get("upload_url"), "rupload.facebook.com")
        if not data.get("video_id"):
            raise PublishError("Meta did not return a Reel ID.")
        return str(data["video_id"]), session

    def send(self, session, stream, size, offset):
        if not 0 <= offset < size:
            raise PublishError("Facebook returned an unexpected upload offset. Check the Reel status before retrying.")
        stream.seek(offset)
        _, _, data = request(upload_url(session, "rupload.facebook.com"), method="POST", body=stream,
                             headers={"Authorization": f"OAuth {self.token}", "offset": str(offset),
                                      "file_size": str(size), "Content-Length": str(size - offset),
                                      "Content-Type": "application/octet-stream"})
        if not data.get("success"):
            raise PublishError("Meta has not confirmed the file upload yet.")

    def finish(self, video_id, job, timestamp):
        result = self.graph(f"{self.credentials['id']}/video_reels", form={
            "upload_phase": "finish", "video_state": "SCHEDULED", "video_id": video_id,
            "scheduled_publish_time": timestamp, "title": job["title"], "description": job["caption"],
        })
        if not result.get("success"):
            raise PublishError("Meta has not accepted the Reel scheduling request.")
        return str(result["post_id"]) if result.get("post_id") else None

    def video(self, video_id):
        return self.graph(video_id, query={"fields": "status"}).get("status") or {}

    def post(self, post_id):
        return self.graph(post_id, query={"fields": "is_published,scheduled_publish_time"})


class Instagram(Facebook):
    def account(self):
        return self.graph(self.credentials["id"], query={"fields": "id,username"})

    def start_reel(self, caption):
        data = self.graph(f"{self.credentials['id']}/media", form={
            "media_type": "REELS", "upload_type": "resumable", "caption": caption,
        })
        container = str(data.get("id", ""))
        if not re.fullmatch(r"[0-9]+", container):
            raise PublishError("Meta did not return an Instagram container ID.")
        return container

    def upload_reel(self, container, stream, size):
        if not re.fullmatch(r"[0-9]+", container):
            raise PublishError("The Instagram container ID is invalid.")
        version = self.base.rsplit("/", 1)[-1]
        _, response_headers, data = request(f"https://rupload.facebook.com/ig-api-upload/{version}/{container}",
                             method="POST", body=stream, instagram_upload=True,
                             headers={"Authorization": f"OAuth {self.token}", "offset": "0",
                                      "file_size": str(size), "Content-Length": str(size),
                                      "Content-Type": "application/octet-stream"})
        if not data.get("success"):
            detail = meta_upload_detail(data, response_headers, self.token)
            raise PublishError("Meta has not confirmed the Instagram Reel upload."
                               + (f" {detail}" if detail else ""))

    def container_status(self, container):
        data = self.graph(container, query={"fields": "status_code,status"})
        status = data.get("status_code")
        if status == "ERROR" and re.search(r"\b2207032\b", str(data.get("status", ""))):
            return "ERROR_2207032"
        return status

    def publish_reel(self, container):
        result = self.graph(f"{self.credentials['id']}/media_publish", form={"creation_id": container})
        if not result.get("id"):
            raise PublishError("Meta did not return a published Instagram Reel ID.")
        return str(result["id"])
