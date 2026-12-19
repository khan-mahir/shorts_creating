"""Interactive launcher for scheduling Shorts and Reels."""

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
import webbrowser
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from getpass import getpass
from itertools import combinations
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from clip_selection import SELECTION_NAME, file_revision
from publisher_api import (
    APIError, ConnectionFailure, Facebook, Instagram, INSTAGRAM_PERMISSIONS, META_PERMISSIONS, META_VERSION,
    PublishError, YouTube, google_consent, request,
)

ROOT = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "GTA6 Shorts Uploader"
DHAKA = timezone(timedelta(hours=6), "Dhaka")
UTC = timezone.utc
REMOTE_PLATFORMS = {"youtube": "YouTube", "facebook": "Facebook"}
PLATFORMS = {**REMOTE_PLATFORMS, "instagram": "Instagram"}
FACEBOOK_PUBLISHING_TASKS = {
    "CREATE_CONTENT", "MANAGE", "PROFILE_PLUS_CREATE_CONTENT", "PROFILE_PLUS_FULL_CONTROL", "PROFILE_PLUS_MANAGE",
}


def read_json(path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def lock_workspace():
    LOCAL.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (LOCAL / "uploader.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise PublishError("The uploader is already open in another window.") from None
        yield


def choose(items, labels, prompt):
    for index, label in enumerate(labels, 1):
        print(f"  {index}. {label}")
    choice = input(f"{prompt} (Enter to go back): ").strip()
    if not choice:
        return None
    if not choice.isdecimal() or not 1 <= int(choice) <= len(items):
        raise PublishError("Choose a number from the list.")
    return items[int(choice) - 1]


def confirm(prompt):
    return input(f"{prompt} [y/N] ").strip().lower() in {"y", "yes"}


def yes_or_no(prompt):
    while True:
        answer = input(f"{prompt} [y/n] ").strip().lower()
        if answer in {"y", "yes", "n", "no"}:
            return answer in {"y", "yes"}


def setup_youtube(accounts):
    print("Enable YouTube Data API v3 in Google Cloud. Create a Desktop app OAuth client and download its JSON.")
    path = input("Path to the downloaded JSON (Enter to go back): ").strip().strip('"')
    if not path:
        return
    data = read_json(Path(path).expanduser(), {}).get("installed", {})
    if not data.get("client_id") or not data.get("client_secret"):
        raise PublishError("Choose the downloaded JSON for a Google Desktop app OAuth client.")
    credentials = google_consent({key: data[key] for key in ("client_id", "client_secret")})
    channel = YouTube(credentials).channel()
    if confirm(f"Use YouTube channel {channel['name']} ({channel['id']})?"):
        accounts["youtube"] = credentials | channel
        save_json(LOCAL / "accounts.json", accounts)


def facebook_page_id(value):
    if re.fullmatch(r"[0-9]+", value):
        return value
    url = urlsplit(value)
    if url.scheme == "https" and url.netloc == "business.facebook.com":
        query = parse_qs(url.query)
        if url.path.rstrip("/") in {"/latest/settings/pages", "/latest/home"}:
            ids = set(query.get("selected_asset_id", []) + query.get("asset_id", []))
            if len(ids) == 1 and query.get("selected_asset_type", ["page"]) == ["page"]:
                page_id = ids.pop()
                if re.fullmatch(r"[0-9]+", page_id) and page_id not in query.get("business_id", []):
                    return page_id
        if "business_id" in query:
            raise PublishError("This link has a Business Portfolio ID. Open Accounts > Pages and select your Page first.")
    raise PublishError("Enter the numeric Page ID or the Business Suite link after selecting the Page.")


def get_meta_user_token(permissions):
    url = "https://developers.facebook.com/tools/explorer/"
    print(f"In Graph API Explorer, pick your Meta app and authorize a user token with {permissions}.")
    print(f"Open {url} if it does not open automatically.")
    webbrowser.open(url)
    token = getpass("Paste the Meta user access token here (Enter to go back): ").strip()
    if not token:
        return None
    if confirm("Exchange for a long-lived token using your Meta app credentials?"):
        app_id = input("Meta App ID: ").strip()
        secret = getpass("Meta App Secret: ").strip()
        if not app_id or not secret:
            raise PublishError("Both the Meta App ID and Secret are required for the exchange.")
        _, _, result = request(f"https://graph.facebook.com/{META_VERSION}/oauth/access_token", query={
            "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": secret,
            "fb_exchange_token": token,
        })
        token = result.get("access_token")
        if not token:
            raise PublishError("Meta did not return a long-lived user token.")
    return token


def select_facebook_page(token):
    returned_pages = list(Facebook({"token": token}).pages())
    pages = [page for page in returned_pages if page.get("access_token")
             and FACEBOOK_PUBLISHING_TASKS.intersection(page.get("tasks") or [])]
    if not pages:
        print(
            "Meta returned no Pages with a Page token and content access." if returned_pages else
            "Meta returned no Pages in the account list."
        )
        page = "manual"
    else:
        page = choose(pages + ["manual"],
                      [f"{item['name']} ({item['id']})" for item in pages] + ["Look up a Page by ID"],
                      "Choose the Facebook Page")
    if page == "manual":
        print("Open https://business.facebook.com/latest/settings/pages and click your Page.")
        value = input("Facebook Page ID or selected Page link (Enter to go back): ").strip()
        if not value:
            return
        page_id = facebook_page_id(value)
        try:
            page = Facebook({"token": token}).page_by_id(page_id)
        except APIError as error:
            if error.code == 100:
                raise PublishError(
                    "Meta could not look up that Page (error 100). Check the Page ID in Accounts > Pages "
                    "and verify that you selected this Page when granting the User Access Token."
                ) from None
            raise
        if not confirm(f"Use Facebook Page {page['name']} ({page['id']})?"):
            return
    return page


def setup_facebook(accounts):
    token = get_meta_user_token(META_PERMISSIONS)
    page = select_facebook_page(token) if token else None
    if page:
        accounts["facebook"] = {
            "id": str(page["id"]), "name": page["name"], "token": page["access_token"],
        }
        save_json(LOCAL / "accounts.json", accounts)


def setup_instagram(accounts):
    print("In your Meta app dashboard, open Use cases > Manage messaging & content on Instagram.")
    print("Choose API setup with Facebook login and add instagram_basic and instagram_content_publish in Permissions and features.")
    token = get_meta_user_token(INSTAGRAM_PERMISSIONS)
    if not token:
        return
    granted = Facebook({"token": token}).graph("me/permissions", query={"limit": 100}).get("data", [])
    missing = set(INSTAGRAM_PERMISSIONS.split(", ")) - {
        item["permission"] for item in granted if item.get("status") == "granted"
    }
    if missing:
        raise PublishError(f"Grant these Meta permissions and reconnect Instagram: {', '.join(sorted(missing))}.")
    page = select_facebook_page(token)
    if not page:
        return
    page_token = page["access_token"]
    linked = Facebook({"token": page_token}).graph(
        page["id"], query={"fields": "instagram_business_account{id,username}"},
    ).get("instagram_business_account") or {}
    if not linked.get("id") or not linked.get("username"):
        raise PublishError("Meta did not return a linked Instagram professional account for this Page.")
    if confirm(f"Use Instagram @{linked['username']} ({linked['id']})?"):
        accounts["instagram"] = {"id": str(linked["id"]), "name": "@" + linked["username"], "token": page_token}
        save_json(LOCAL / "accounts.json", accounts)


def with_hashtags(text, hashtags):
    known = {match.casefold() for match in re.findall(r"(?<!\w)#[\w]+", text)}
    additional = []
    for tag in hashtags:
        tag = tag.strip()
        if re.fullmatch(r"#[\w]+", tag) and tag.casefold() not in known:
            additional.append(tag)
            known.add(tag.casefold())
    return "\n\n".join(part for part in (text.strip(), " ".join(additional)) if part)


def ready_selection(folder):
    path = folder / SELECTION_NAME
    if not path.exists():
        return None
    try:
        selection = read_json(path, {})
        if not isinstance(selection, dict) or type(selection.get("reviewing")) is not bool:
            raise ValueError
        ready = selection["ready"]
        if not isinstance(ready, list):
            raise ValueError
        approved = {}
        for entry in ready:
            name = entry["file"].casefold()
            revision = {"size": entry["size"], "modified_ns": entry["modified_ns"]}
            if name in approved or any(type(value) is not int for value in revision.values()):
                raise ValueError
            approved[name] = revision
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PublishError("The automatic clip selection could not be read. Rerun the batch review.") from exc
    if selection["reviewing"]:
        raise PublishError("The batch review is still pending. Open the batch once review finishes.")
    return approved


def clips_at(path):
    if path.is_dir():
        folder, single = path, None
    elif path.is_file() and path.suffix.lower() == ".mp4":
        folder, single = path.parent, path
    else:
        raise PublishError("Choose an existing MP4 or a folder containing MP4s.")
    saved = read_json(folder / "UPLOAD_READY.json", {}).get("shorts", [])
    available = {item.name.casefold(): item for item in folder.iterdir()
                 if item.is_file() and item.suffix.lower() == ".mp4"}
    approved = ready_selection(folder)
    if approved is not None:
        if not approved:
            report = folder / "CLIP_REVIEW.txt"
            raise PublishError(f"The batch review marked 0 clips Ready. See {report} for the verdicts.")
        metadata = {item["file"].casefold(): item for item in saved}
        clips = []
        for name, revision in approved.items():
            file = available.get(name)
            if file is None or (single is not None and file != single):
                continue
            try:
                if file_revision(file.stat()) == revision:
                    clips.append((file, metadata.get(name, {})))
            except FileNotFoundError:
                continue
        if not clips:
            raise PublishError("No current MP4s are approved for scheduling. Review edited or replaced clips again.")
        if single is None:
            from shortlist import picks
            current = {file.name: (file, data) for file, data in clips}
            return [current[name] for name in picks(folder, list(current))]
        return clips

    if single is None:
        raise PublishError("Review the folder before choosing the top two.")
    clips = []
    for item in saved:
        name = item["file"].casefold()
        if name not in available:
            if single is None:
                raise PublishError(f"The batch metadata references a missing MP4: {item['file']}")
            continue
        file = available.pop(name)
        if single is None or file == single:
            clips.append((file, item))
    clips.extend((file, {}) for file in sorted(available.values()) if single is None or file == single)
    if not clips:
        raise PublishError("No MP4 clips were found.")
    return clips


def fingerprint(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def load_clip(path, metadata):
    platforms = metadata.get("platforms") or {}
    youtube = platforms.get("youtube") or {}
    hashtags = metadata.get("hashtags") or []
    approved = ready_selection(path.parent)
    with path.open("rb") as stream:
        stat = os.fstat(stream.fileno())
        size = stat.st_size
        if approved is not None and approved.get(path.name.casefold()) != file_revision(stat):
            raise PublishError(f"{path.name} needs a fresh Ready verdict before scheduling.")
        checksum = fingerprint(stream)
        if approved is not None and file_revision(os.fstat(stream.fileno())) != file_revision(stat):
            raise PublishError(f"{path.name} changed while loading. Review it again before scheduling.")
    if not size:
        raise PublishError(f"{path.name} is empty.")
    tags = []
    for tag in metadata.get("youtube_tags") or []:
        candidate = tags + [tag]
        if sum(len(t) + (2 if " " in t else 0) for t in candidate) + len(candidate) - 1 <= 500:
            tags = candidate
    return {"path": str(path.resolve()), "size": size, "checksum": checksum,
            "title": youtube.get("title") or metadata.get("title") or path.stem,
            "description": with_hashtags(youtube.get("description") or metadata.get("description") or "", hashtags),
            "caption": with_hashtags(platforms.get("facebook") or "", hashtags),
            "instagram_caption": (platforms.get("instagram") or with_hashtags(
                metadata.get("description") or "", hashtags
            )).strip(), "tags": tags}


def input_time(prompt):
    text = input(f"{prompt} (YYYY-MM-DD HH:MM, Dhaka): ").strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=DHAKA)
    except ValueError:
        raise PublishError("Enter the date and time as YYYY-MM-DD HH:MM using a 24-hour clock.") from None
    validate_future(parsed)
    return parsed


def validate_future(value):
    if value <= datetime.now(UTC) + timedelta(minutes=10):
        raise PublishError("Choose a time more than 10 minutes from now to allow for upload and processing.")


def date_label(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.astimezone(DHAKA).strftime("%Y-%m-%d %H:%M Dhaka")


def epoch(value):
    if not value:
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value)
            return int(parsed.timestamp()) if parsed.tzinfo else None
        except (ValueError, TypeError):
            return None


def edit(job):
    fields = []
    if any(name in job["targets"] for name in REMOTE_PLATFORMS):
        fields.append(("title", "Title"))
    for platform, key, label in (("youtube", "description", "YouTube description"),
                                 ("facebook", "caption", "Facebook caption"),
                                 ("instagram", "instagram_caption", "Instagram caption")):
        if platform in job["targets"]:
            fields.append((key, label))
    for key, label in fields:
        print(f"{label}: {job[key]}")
        text = input("Replacement (Enter keeps current, \\n inserts a line break): ").strip()
        if text:
            job[key] = text.replace("\\n", "\n")
    job["publish_at"] = (
        input_time("New publish time").astimezone(UTC).isoformat()
        if confirm("Change this clip's publish time?") else job["publish_at"]
    )


def show_preview(jobs, accounts):
    print()
    targets = jobs[0]["targets"]
    for name in targets:
        print(f"{PLATFORMS[name]}: {accounts[name]['name']} ({accounts[name]['id']})")
    for i, job in enumerate(jobs, 1):
        print(f"\n{i}. {Path(job['path']).name} | {date_label(job['publish_at'])}")
        if any(name in targets for name in REMOTE_PLATFORMS):
            print(f"Title: {job['title']}")
        for platform, key, label in (("youtube", "description", "YouTube description"),
                                     ("facebook", "caption", "Facebook caption"),
                                     ("instagram", "instagram_caption", "Instagram caption")):
            if platform in targets:
                if platform == "instagram" and job.get("instagram_duplicate"):
                    print("Instagram: skipped duplicate (already published or pending).")
                    continue
                print(f"{label}:\n{job[key]}")
    if "youtube" in targets:
        print(f"\nYouTube audience: {'Made for kids' if jobs[0]['made_for_kids'] else 'Not made for kids'}")
    if "instagram" in targets:
        print("\nKeep the Instagram queue running and your PC awake at publish time.")


def job_key(job):
    identity = [job["checksum"], job["publish_at"], job["targets"]]
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def instagram_identity(job):
    return job["targets"]["instagram"], job["checksum"]


def instagram_owners(jobs):
    """Prefer published jobs, then transfers closest to publication, then the earliest saved job."""
    owners = {}
    priority = {"published": 5, "publishing": 4, "ready": 3, "processing": 2, "queued": 1}
    for job in jobs:
        state = job["platforms"].get("instagram")
        if not state or state["status"] in {"rejected", "duplicate", "dropped"}:
            continue
        identity = instagram_identity(job)
        rank = (state["status"] == "published", bool(state.get("id")),
                priority.get(state["status"], 0), bool(state.get("uploaded_at")))
        if identity not in owners or rank > owners[identity][0]:
            owners[identity] = rank, job
    return {key: job for key, (_, job) in owners.items()}


def create_batch(accounts, ledger):
    available = [name for name in PLATFORMS if name in accounts]
    if not available:
        raise PublishError("Connect a destination account from the menu first.")
    destinations = [group for count in range(len(available), 0, -1) for group in combinations(available, count)]
    selected = destinations[0] if len(destinations) == 1 else choose(
        destinations, [" + ".join(PLATFORMS[name] for name in group) for group in destinations], "Choose destinations",
    )
    if selected is None:
        return None
    folders = sorted({path.parent for path in (ROOT / "generated_shorts").glob("*/UPLOAD_READY.json")})
    options = folders + ["manual"]
    labels = [folder.name for folder in folders] + ["Enter a path to an MP4 or folder"]
    path = choose(options, labels, "Choose the video source")
    if path is None:
        return None
    if path == "manual":
        raw_path = input("MP4 or folder path: ").strip().strip('"')
        if not raw_path:
            return None
        path = Path(raw_path).expanduser().resolve()
    clips = clips_at(path)
    from editorial import HOURS, slot
    trial = False
    if len(selected) == 1:
        first, second = HOURS[selected[0]]
        trial = confirm(f"Use Dhaka trial slots at {first}:00 and {second}:00?")
    else:
        print("Select one platform at a time to use its Dhaka trial slots.")
    anchor = datetime.now(DHAKA)
    individual = not trial and len(clips) > 1 and confirm("Enter a separate publish time for each clip?")
    start = None if individual or trial else input_time("First publish time")
    interval = 0
    if len(clips) > 1 and not individual and not trial:
        value = input("Minutes between clips [1440 for one per day, 0 for the same time]: ").strip() or "1440"
        if not value.isdecimal():
            raise PublishError("Enter a nonnegative number of minutes.")
        interval = int(value)
    audience = "youtube" in selected and yes_or_no("Are these videos made for kids?")
    jobs = []
    instagram_seen = set(instagram_owners(ledger["jobs"].values()))
    for index, (file, metadata) in enumerate(clips):
        if trial:
            date = slot(anchor, selected[0], index)
        else:
            date = input_time(file.name) if individual else start + timedelta(minutes=index * interval)
        job = load_clip(file, metadata)
        if any(other["checksum"] == job["checksum"] for other in jobs):
            raise PublishError("The selected clips contain identical video content. Review the folder again.")
        job.update(publish_at=date.astimezone(UTC).isoformat(), made_for_kids=audience,
                   targets={name: accounts[name]["id"] for name in selected})
        if "instagram" in selected:
            identity = instagram_identity(job)
            if identity in instagram_seen:
                if len(selected) == 1:
                    print(f"Skipping {file.name}: already published or saved for Instagram. Use history to retry.")
                    continue
                job["instagram_duplicate"] = True
            instagram_seen.add(identity)
        if not metadata:
            print(f"\nEnter upload text for {file.name}.")
            edit(job)
        jobs.append(job)
    if not jobs:
        return None
    while True:
        show_preview(jobs, accounts)
        choice = input("Enter a clip number to edit, S to schedule this batch, or Enter to cancel: ").strip().lower()
        if choice == "s":
            break
        if choice.isdecimal() and 1 <= int(choice) <= len(jobs):
            edit(jobs[int(choice) - 1])
        elif not choice:
            return None
        else:
            print("Choose a clip number, S, or Enter.")
    for job in jobs:
        validate_future(datetime.fromisoformat(job["publish_at"]))
        if "youtube" in selected:
            if not 1 <= len(job["title"]) <= 100 or any(c in job["title"] + job["description"] for c in "<>"):
                raise PublishError(f"{Path(job['path']).name}: YouTube requires a title of 1–100 characters and no < or > in the title or description.")
            if len(job["description"].encode()) > 5000:
                raise PublishError(f"{Path(job['path']).name}: the YouTube description exceeds 5,000 UTF-8 bytes.")
    pending_jobs = {}
    for job in jobs:
        key = job_key(job)
        if key in pending_jobs:
            raise PublishError("This batch includes identical video content at the same publish time.")
        if key in ledger["jobs"]:
            existing = ledger["jobs"][key]
            fields = {"youtube": ("title", "description", "made_for_kids"),
                      "facebook": ("title", "caption"), "instagram": ("instagram_caption",)}
            for field in {field for name in selected for field in fields[name]}:
                if existing.get(field) != job[field]:
                    raise PublishError("A saved job already uses this video, time, and destinations with different text or audience. Open it from history.")
            job = existing | {"path": job["path"]}
        else:
            for existing in ledger["jobs"].values():
                if existing["checksum"] == job["checksum"] and existing["publish_at"] == job["publish_at"]:
                    if existing["targets"].items() & job["targets"].items():
                        raise PublishError("This video and time already have a job for one of the selected destinations. Choose only new destinations or open the saved batch.")
            job["platforms"] = {name: {"status": "queued"} for name in selected}
            if job.pop("instagram_duplicate", False):
                job["platforms"]["instagram"] = {"status": "duplicate", "detail": "Already published or saved for this Instagram account."}
        pending_jobs[key] = job
    ledger["jobs"].update(pending_jobs)
    label = f"{datetime.now(DHAKA):%Y-%m-%d %H:%M} | {len(pending_jobs)} clip(s) | {path.name}"
    batch = {"label": label, "jobs": list(pending_jobs)}
    ledger["batches"].append(batch)
    return batch


@contextmanager
def original_file(job):
    path = Path(job["path"])
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != job["size"] or fingerprint(stream) != job["checksum"]:
            raise PublishError(f"{path.name} changed since this job was created. Restore the original MP4 to resume.")
        stream.seek(0)
        yield stream


def submit_youtube(api, job, state, save):
    if state.get("id"):
        return
    session = state.get("session")
    if session and state.get("sent"):
        try:
            video_id, offset = api.resume(session, job["size"])
        except APIError as error:
            if error.status in {404, 410}:
                raise PublishError("The YouTube upload session expired after a transfer attempt. Check YouTube Studio for this clip before creating a new job.") from None
            raise
        if video_id:
            state.update(id=video_id, status="processing")
            save()
            return
    else:
        offset = 0
    if datetime.fromisoformat(job["publish_at"]) <= datetime.now(UTC) + timedelta(minutes=2):
        raise PublishError("The publish time is too close or has passed. Check YouTube Studio before creating a new schedule.")
    with original_file(job) as stream:
        if not session:
            session = state["session"] = api.start(job)
        state["sent"] = True
        save()
        state.update(id=api.send(session, stream, job["size"], offset), status="processing")
        save()


def youtube_status(api, job, state, save):
    info = api.video(state["id"])
    status = info.get("status", {})
    processing = info.get("processingDetails", {})
    if status.get("uploadStatus") in {"failed", "rejected", "deleted"} or processing.get("processingStatus") in {
        "failed", "terminated",
    }:
        state["status"] = "rejected"
        state["detail"] = status.get("rejectionReason") or status.get("failureReason") or processing.get("processingFailureReason") or "YouTube rejected the video."
    elif status.get("privacyStatus") == "public":
        state["status"] = "published"
    elif status.get("uploadStatus") == "processed" or processing.get("processingStatus") == "succeeded":
        state["status"] = ("scheduled" if status.get("privacyStatus") == "private" and
                           epoch(status.get("publishAt")) == epoch(job["publish_at"]) else "unverified")
        if state["status"] == "unverified":
            state["detail"] = "Video processed. Check the scheduled time in YouTube Studio."
    else:
        state["status"] = "processing"


def facebook_snapshot(api, job, state, info):
    upload = info.get("uploading_phase") or {}
    processing = info.get("processing_phase") or {}
    publishing = info.get("publishing_phase") or {}
    delivery = str(publishing.get("publish_status") or "").lower()
    phase = str(publishing.get("status") or "").lower()
    video = str(info.get("video_status") or "").lower()
    state["uploaded"] = bool(state.get("uploaded") or upload.get("status") == "complete" or video == "ready")
    if delivery == "published":
        state["status"] = "published"
        return
    if video == "error" or processing.get("status") in {"error", "failed"} or phase in {"error", "failed"}:
        state.update(status="rejected", detail="Meta reported a terminal Reel processing or publishing error.")
        return
    ready = video == "ready" or processing.get("status") in {"complete", "completed"}
    expected = epoch(job["publish_at"])
    publish_time = epoch(publishing.get("publish_time") or publishing.get("scheduled_publish_time"))
    post = {}
    if state.get("post_id"):
        try:
            post = api.post(state["post_id"])
        except APIError:
            # The unpublished Page post can be invisible to a given token or API version.
            pass
    if post.get("is_published") is True:
        state["status"] = "published"
    elif ready and (epoch(post.get("scheduled_publish_time")) == expected or (
        not post.get("scheduled_publish_time") and "scheduled" in {delivery, phase}
        and (publish_time is None or publish_time == expected)
    )):
        state["status"] = "scheduled"
    elif ready and state.get("finish_attempted"):
        state.update(status="unverified", detail="Reel processed. Check its scheduled time in Meta Business Suite or refresh status.")
    else:
        state["status"] = "processing" if state.get("finish_attempted") else "uploading"


def submit_facebook(api, job, state, save):
    if state.get("finished"):
        return
    offset = 0
    if state.get("id"):
        info = api.video(state["id"])
        facebook_snapshot(api, job, state, info)
        if state["status"] in {"scheduled", "published", "rejected"}:
            return
        publishing = info.get("publishing_phase") or {}
        if state.get("finish_attempted") and publishing.get("status") in {"in_progress", "complete", "completed"}:
            return
        upload = info.get("uploading_phase") or {}
        offset = int(upload.get("offset") or upload.get("bytes_transferred") or 0)
    validate_future(datetime.fromisoformat(job["publish_at"]))
    if not state.get("uploaded"):
        with original_file(job) as stream:
            if not state.get("id"):
                state["id"], state["session"] = api.start()
                save()
            api.send(state["session"], stream, job["size"], offset)
            state["uploaded"] = True
            save()
    validate_future(datetime.fromisoformat(job["publish_at"]))
    state["finish_attempted"] = True
    save()
    try:
        post_id = api.finish(state["id"], job, epoch(job["publish_at"]))
    except APIError as error:
        if 400 <= error.status < 500:
            state["finish_attempted"] = False
        raise
    state.update(finished=True, status="processing")
    if post_id:
        state["post_id"] = post_id
    save()


def facebook_status(api, job, state, save):
    facebook_snapshot(api, job, state, api.video(state["id"]))


def limit_failure(detail):
    return bool(re.search(
        r"\b(?:uploadLimitExceeded|quotaExceeded|dailyLimitExceeded|rateLimitExceeded|"
        r"userRateLimitExceeded|2207042)\b|HTTP 429\b|HTTP \d+ \((?:4|17|32|613)\)",
        detail, re.IGNORECASE,
    ))


def temporary_failure(error):
    return isinstance(error, ConnectionFailure) or (
        isinstance(error, APIError) and (
            error.transient or error.retry_upload or error.status in {408, 500, 502, 503, 504}
            or error.code in {1, 2}
        )
    )


def drop_saved_limits(ledger):
    changed = False
    for job in ledger["jobs"].values():
        for state in job["platforms"].values():
            if state["status"] == "error" and limit_failure(state.get("detail") or ""):
                state["status"] = "dropped"
                changed = True
    return changed


def advance_instagram(api, job, state, save):
    retry_at = state.get("container_retry_at")
    if retry_at and datetime.now(UTC) < datetime.fromisoformat(retry_at):
        return datetime.fromisoformat(retry_at)
    state.pop("container_retry_at", None)
    try:
        return _advance_instagram(api, job, state, save)
    except PublishError as error:
        if limit_failure(str(error)):
            state.update(status="dropped", detail=str(error))
            save()
            return None
        if isinstance(error, APIError) and "2207032" in (str(error.subcode), str(error.code)):
            return _retry_instagram_container(state, save)
        count = state.get("api_retries", 0)
        if not temporary_failure(error) or count >= 3 or state.get("upload_failures"):
            raise
        delay = 60 * 2 ** count
        retry_at = datetime.now(UTC) + timedelta(seconds=delay)
        state.update(status="processing", api_retries=count + 1, container_retry_at=retry_at.isoformat(),
                     detail=f"{error} Checking Instagram again in {delay}s.")
        save()
        return retry_at


def _retry_instagram_container(state, save, reason="Instagram error 2207032"):
    attempts = state.get("container_retries", 0)
    if attempts >= 3:
        state.pop("container_retries", None)
        state.update(status="error", detail=f"{reason} persisted after three container retries. Check Instagram before retrying.")
        save()
        return None
    delay = 60 * 2 ** attempts
    retry_at = datetime.now(UTC) + timedelta(seconds=delay)
    for field in ("container", "uploaded_at", "upload_failures", "upload_retry_at", "verify_until", "publish_rechecked"):
        state.pop(field, None)
    state.update(status="processing", container_retries=attempts + 1, container_retry_at=retry_at.isoformat(),
                 detail=f"{reason}. Creating a fresh container in {delay}s (retry {attempts + 1}/3).")
    save()
    return retry_at


def _advance_instagram(api, job, state, save):
    publish_at = datetime.fromisoformat(job["publish_at"])
    prepare_at = publish_at - timedelta(minutes=10)
    if datetime.now(UTC) < prepare_at:
        return prepare_at

    container = state.get("container")
    if container:
        retry_at = state.get("upload_retry_at")
        if retry_at and datetime.now(UTC) < datetime.fromisoformat(retry_at):
            return datetime.fromisoformat(retry_at)
        state.pop("upload_retry_at", None)
        # Older jobs may have lost the transfer response before saving uploaded_at.
        if not state.get("uploaded_at") and not state.get("verify_until"):
            state["verify_until"] = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
            save()
        status = api.container_status(container)
        if status == "PUBLISHED":
            state["status"] = "published"
            return None
        if status == "FINISHED":
            if datetime.now(UTC) < publish_at:
                state["status"] = "ready"
                return publish_at
            state.update(status="publishing")
            save()
            try:
                media_id = api.publish_reel(container)
            except APIError as error:
                if str(error.subcode or error.code) not in {"33", "2207050"} or state.get("publish_rechecked"):
                    raise
                state.update(status="processing", publish_rechecked=True,
                             detail=f"{error} Checking publication status in 60s.")
                return datetime.now(UTC) + timedelta(minutes=1)
            state.update(id=media_id, status="published")
            return None
        if status == "ERROR_2207032":
            return _retry_instagram_container(state, save)
        if status == "ERROR":
            state.update(status="rejected", detail="Meta reported an Instagram Reel processing error.")
            return None
        if status == "EXPIRED":
            return _retry_instagram_container(state, save, "Instagram session expired")
        if status != "IN_PROGRESS":
            raise PublishError("Meta did not return a recognized Instagram Reel status.")
        if not state.get("uploaded_at"):
            now = datetime.now(UTC)
            if now >= datetime.fromisoformat(state["verify_until"]):
                return _retry_instagram_container(state, save, "Instagram transfer unconfirmed after five minutes")
            state.update(status="processing", detail="Waiting for Instagram to confirm the transfer.")
            return now + timedelta(minutes=1)

    if not container:
        with original_file(job) as stream:
            container = state["container"] = api.start_reel(job["instagram_caption"])
            # Save before sending bytes so an interruption cannot trigger a blind resend.
            state["verify_until"] = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
            save()
            try:
                api.upload_reel(container, stream, job["size"])
            except (APIError, ConnectionFailure) as error:
                if isinstance(error, APIError):
                    if limit_failure(str(error)) or "2207032" in (str(error.subcode), str(error.code)):
                        raise
                    if not (error.processing_failed or temporary_failure(error)):
                        state.pop("verify_until", None)
                        raise
                now = datetime.now(UTC)
                state.update(status="processing", verify_until=(now + timedelta(minutes=5)).isoformat(),
                             detail=f"{error} Checking container status in 60s.")
                save()
                return now + timedelta(minutes=1)
        state.pop("verify_until", None)
        state["uploaded_at"] = datetime.now(UTC).isoformat()
        save()

    now = datetime.now(UTC)
    if now >= max(publish_at, datetime.fromisoformat(state["uploaded_at"])) + timedelta(minutes=5):
        raise PublishError("Instagram is still processing this Reel. Resume the queue to check it again.")
    state["status"] = "processing"
    return now + timedelta(minutes=1)


def run_instagram_queue(jobs, accounts, save, *, history_jobs=None):
    jobs = list(jobs)
    owners = instagram_owners(jobs if history_jobs is None else history_jobs)
    pending = [job for job in jobs if "instagram" in job["targets"] and
               job["platforms"]["instagram"]["status"] not in {"published", "rejected", "duplicate", "dropped"}]
    unique = []
    seen = set()
    for job in pending:
        key = instagram_identity(job)
        if owners.get(key) is not job or key in seen:
            print(f"Skipping {Path(job['path']).name}: another Instagram job already covers this clip.")
            continue
        seen.add(key)
        unique.append(job)
    pending = unique
    if not pending:
        print("There are no pending Instagram Reels.")
        return
    account = accounts.get("instagram")
    if not account:
        raise PublishError("Connect Instagram to run its queue.")
    matching = [job for job in pending if job["targets"]["instagram"] == account["id"]]
    if len(matching) < len(pending):
        print("Reconnect the original Instagram account to run jobs for that account.")
    if not matching:
        return

    api = Instagram(account)
    try:
        identity = api.account()
    except APIError as error:
        if error.code == 190:
            raise PublishError(f"{error} Use Connect Instagram, then resume the saved queue.") from None
        raise
    if str(identity.get("id")) != account["id"]:
        raise PublishError("The authorized Instagram account has changed. Reconnect Instagram.")
    print(f"\nInstagram queue running for {account['name']}. Keep this window open and your PC awake.")
    print("The queue also runs overdue jobs. Press Ctrl+C to stop and resume later from the menu.")
    checks = [(datetime.now(UTC), job) for job in matching]
    try:
        while checks:
            next_checks = []
            for check_at, job in checks:
                if check_at > datetime.now(UTC):
                    next_checks.append((check_at, job))
                    continue
                state = job["platforms"]["instagram"]
                previous = state["status"]
                state.pop("detail", None)
                try:
                    next_check = advance_instagram(api, job, state, save)
                    if next_check is not None:
                        next_checks.append((next_check, job))
                except (OSError, PublishError) as error:
                    state.update(status="error", detail=str(error))
                save()
                if state["status"] != previous or state.get("detail"):
                    detail = f" ({state['detail']})" if state.get("detail") else ""
                    print(f"{Path(job['path']).name} | Instagram {state['status']}{detail}", flush=True)
            checks = next_checks
            if checks:
                delay = (min(at for at, _ in checks) - datetime.now(UTC)).total_seconds()
                time.sleep(max(0, min(60, delay)))
    except KeyboardInterrupt:
        print("\nInstagram queue paused. Your Reels are saved for the next run.")
    show_status(matching)


SUBMIT = {"youtube": submit_youtube, "facebook": submit_facebook}
CHECK = {"youtube": youtube_status, "facebook": facebook_status}
COMPLETE = {"scheduled", "published"}


def show_status(jobs):
    for job in jobs:
        print(f"\n{Path(job['path']).name} | {date_label(job['publish_at'])}")
        for name, state in job["platforms"].items():
            identifier = f" | ID {state['id']}" if state.get("id") else ""
            detail = f" | {state['detail']}" if state.get("detail") else ""
            print(f"  {PLATFORMS[name]}: {state['status']}{identifier}{detail}")
    if all(state["status"] in COMPLETE for job in jobs for state in job["platforms"].values()):
        print("\nAll selected platforms confirmed every clip's schedule or publication.")
    elif any(job["platforms"].get("instagram", {}).get("status") in {"queued", "processing", "ready", "publishing"}
             for job in jobs):
        print("\nInstagram needs the local queue running to publish at the selected time.")


def run_batch(jobs, accounts, save, selected, submit, wait_seconds=60):
    clients = {}
    for platform in selected:
        account = accounts.get(platform)
        if not account or any(account["id"] != job["targets"].get(platform) for job in jobs):
            print(f"Reconnect the original {PLATFORMS[platform]} destination to continue this batch.")
            continue
        try:
            client = YouTube(account) if platform == "youtube" else Facebook(account)
            if platform == "youtube" and client.channel()["id"] != account["id"]:
                raise PublishError("The authorized YouTube channel has changed.")
            if platform == "facebook" and str(client.graph("me", query={"fields": "id"})["id"]) != account["id"]:
                raise PublishError("The authorized Facebook Page has changed.")
            clients[platform] = client
        except (PublishError, KeyError) as error:
            reconnect = " Use Connect Facebook, then retry the saved batch." if (
                platform == "facebook" and isinstance(error, APIError) and error.code == 190
            ) else ""
            print(f"{PLATFORMS[platform]}: {error}{reconnect}")

    def operate(operation, platform, job, state):
        state.pop("detail", None)
        for attempt in range(4):
            try:
                operation(clients[platform], job, state, save)
                break
            except (OSError, PublishError) as error:
                state["detail"] = str(error)
                if state["status"] in COMPLETE:
                    break
                if limit_failure(str(error)):
                    state["status"] = "dropped"
                    break
                state["status"] = "error"
                if not submit or attempt == 3 or not temporary_failure(error):
                    break
                delay = 5 * 2 ** attempt
                print(f"{PLATFORMS[platform]}: {error} Retrying in {delay}s ({attempt + 1}/3).", flush=True)
                save()
                time.sleep(delay)
                state.pop("detail", None)
        save()

    if submit:
        for job in jobs:
            for platform in clients:
                state = job["platforms"][platform]
                if state["status"] not in COMPLETE | {"rejected", "dropped", "duplicate"}:
                    print(f"Sending {Path(job['path']).name} to {PLATFORMS[platform]}...", flush=True)
                    operate(SUBMIT[platform], platform, job, state)

    pending = [(platform, job, job["platforms"][platform]) for job in jobs for platform in clients
               if job["platforms"][platform].get("id") and job["platforms"][platform]["status"] not in {"rejected", "dropped"}
               and (not submit or job["platforms"][platform]["status"] not in COMPLETE | {"error"})]
    deadline = time.monotonic() + wait_seconds
    if pending:
        print("Checking platform processing and schedule status...", flush=True)
    while pending:
        for platform, job, state in pending:
            operate(CHECK[platform], platform, job, state)
        pending = [(platform, job, state) for platform, job, state in pending
                   if state["status"] in {"processing", "unverified"} and
                   (platform == "youtube" or state.get("finish_attempted"))]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if pending:
            time.sleep(min(5, remaining))
    show_status(jobs)


def failed_batches(ledger):
    jobs = ledger["jobs"]
    owners = instagram_owners(jobs.values())
    covered = {(job["checksum"], platform, job["targets"][platform])
               for job in jobs.values() for platform, state in job["platforms"].items()
               if state["status"] in COMPLETE}
    batches = []
    for batch in reversed(ledger["batches"]):
        failures = []
        for key in batch["jobs"]:
            job = jobs[key]
            platforms = {}
            for name, state in job["platforms"].items():
                identity = (job["checksum"], name, job["targets"][name])
                if identity in covered or state["status"] not in {"error", "unverified"}:
                    continue
                if name == "instagram" and owners.get(instagram_identity(job)) is not job:
                    continue
                covered.add(identity)
                platforms[name] = state
            if platforms:
                failures.append((job, platforms))
        if failures:
            batches.append((batch["label"], failures))
    return batches


def history(accounts, ledger, save):
    batches = failed_batches(ledger)
    if not batches:
        print("No failed uploads need a retry.")
        return
    labels = [f"{label} | {len(failures)} needing attention" for label, failures in batches]
    batch = choose(batches, labels, "Choose a saved batch")
    if batch is None:
        return
    _, failures = batch
    show_status([dict(job, platforms=states) for job, states in failures])
    remote = tuple(name for name in REMOTE_PLATFORMS if any(name in states for _, states in failures))
    actions, labels = [], []
    if remote:
        actions = ["check", *remote]
        labels = ["Refresh remote status", *(f"Retry {PLATFORMS[name]}" for name in remote)]
        if len(remote) > 1:
            actions.append("both")
            labels.append("Retry YouTube and Facebook")
    instagram = [job for job, states in failures if "instagram" in states]
    if instagram:
        actions.append("instagram")
        labels.append("Retry failed Instagram Reels in this batch (includes overdue Reels)")
    action = choose(actions, labels, "Choose an action")
    if action == "instagram":
        run_instagram_queue(instagram, accounts, save, history_jobs=ledger["jobs"].values())
        return
    if action is None:
        return
    selected = remote if action in {"both", "check"} else (action,)
    subset = [(job, states) for job, states in failures if any(name in states for name in selected)]
    if action != "check":
        if len(subset) > 1:
            subset = choose([subset] + [[entry] for entry in subset],
                            ["All clips needing a retry"] + [Path(job["path"]).name for job, _ in subset],
                            "Choose which clips to retry")
        if not subset or not confirm("Retry the failed uploads at their saved times?"):
            return
    for name in selected:
        jobs = [dict(job, platforms={name: states[name]}) for job, states in subset if name in states]
        if jobs:
            run_batch(jobs, accounts, save, [name], submit=action != "check",
                      wait_seconds=0 if action == "check" else 60)


def diagnose_instagram_upload(path):
    """Replay a single failed transfer without creating a container or publishing."""
    with lock_workspace():
        account = read_json(LOCAL / "accounts.json", {}).get("instagram")
        if not account:
            raise PublishError("Connect Instagram before testing an upload.")
        jobs = read_json(LOCAL / "jobs.json", {"jobs": {}})["jobs"].values()
        matches = [job for job in jobs if Path(job["path"]).resolve() == path.resolve()
                   and job["targets"].get("instagram") == account["id"]]
        if not matches:
            raise PublishError("No saved Instagram job matches this MP4.")
        job = max(matches, key=lambda item: item["publish_at"])
        if instagram_owners(jobs).get(instagram_identity(job)) is not job:
            raise PublishError("Another Instagram job already covers this clip. Check the saved batch history.")
        state = job["platforms"]["instagram"]
        container = state.get("container")
        if state["status"] != "error" or not container or state.get("uploaded_at"):
            raise PublishError("This test requires an existing failed container with an unconfirmed upload.")
        api = Instagram(account)
        status = api.container_status(container)
        print(f"Instagram container status: {status}", flush=True)
        if status != "IN_PROGRESS":
            raise PublishError("The existing container is no longer waiting for a transfer.")
        with original_file(job) as stream:
            api.upload_reel(container, stream, job["size"])
        print("Meta accepted the upload. The test did not publish the Reel.")


def main():
    parser = argparse.ArgumentParser(description="Schedule and diagnose Shorts and Reels uploads.")
    parser.add_argument("--diagnose-instagram-upload", type=Path, metavar="MP4",
                        help="Retry the transfer for one failed saved Instagram job without publishing")
    args = parser.parse_args()
    if args.diagnose_instagram_upload is not None:
        diagnose_instagram_upload(args.diagnose_instagram_upload)
        return

    with lock_workspace():
        accounts = read_json(LOCAL / "accounts.json", {})
        ledger_path = LOCAL / "jobs.json"
        ledger = read_json(ledger_path, {"jobs": {}, "batches": []})

        def save():
            save_json(ledger_path, ledger)

        if drop_saved_limits(ledger):
            save()

        while True:
            print("\nSHORTS UPLOADER")
            options = ["Schedule a clip or folder", "Saved batches, status, and retry",
                       f"Connect YouTube ({accounts.get('youtube', {}).get('name', 'disconnected')})",
                       f"Connect Facebook ({accounts.get('facebook', {}).get('name', 'disconnected')})",
                       f"Connect Instagram ({accounts.get('instagram', {}).get('name', 'disconnected')})",
                       "Run Instagram queue (includes overdue Reels)"]
            try:
                action = choose(range(1, len(options) + 1), options, "Choose an action")
                if action == 1:
                    batch = create_batch(accounts, ledger)
                    if batch:
                        save()
                        jobs = [ledger["jobs"][key] for key in batch["jobs"]]
                        targets = jobs[0]["targets"]
                        remote = tuple(name for name in REMOTE_PLATFORMS if name in targets)
                        if remote:
                            run_batch(jobs, accounts, save, remote, submit=True)
                        if "instagram" in targets:
                            run_instagram_queue(jobs, accounts, save, history_jobs=ledger["jobs"].values())
                elif action == 2:
                    history(accounts, ledger, save)
                elif action == 3:
                    setup_youtube(accounts)
                elif action == 4:
                    setup_facebook(accounts)
                elif action == 5:
                    setup_instagram(accounts)
                elif action == 6:
                    run_instagram_queue(ledger["jobs"].values(), accounts, save)
                else:
                    return
            except (PublishError, OSError, ValueError, KeyError, OverflowError) as error:
                print(f"Error: {error}")


if __name__ == "__main__":
    try:
        main()
    except (PublishError, OSError, ValueError) as error:
        print(f"Error: {error}")
        raise SystemExit(1) from None
    except (KeyboardInterrupt, EOFError):
        print("\nUploader closed. Open saved batches to check or resume a submitted job.")
