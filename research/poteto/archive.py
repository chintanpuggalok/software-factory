#!/usr/bin/env python3
"""Index public @poteto post IDs and retrieve posts on demand."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HANDLE = "poteto"
INDEX_PATH = Path(__file__).with_name("index.json")
API_ROOT = "https://api.x.com/2"
POST_ID = re.compile(r"[1-9][0-9]{0,18}")


def valid_id(value):
    return isinstance(value, str) and POST_ID.fullmatch(value) is not None


def utc_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def x_timestamp(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def read_index():
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    ids = index["ids"]
    if index["handle"] != HANDLE or not all(map(valid_id, ids)):
        raise ValueError("Invalid account handle or post ID in the index.")
    if ids != sorted(set(ids), key=int):
        raise ValueError("Index IDs must be unique and sorted oldest first.")
    return index


def write_index(index):
    # Keep the previous index readable if writing the replacement fails.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=INDEX_PATH.parent, delete=False
    ) as file:
        temp_path = Path(file.name)
        try:
            json.dump(index, file, indent=2)
            file.write("\n")
            file.close()
            temp_path.replace(INDEX_PATH)
        finally:
            temp_path.unlink(missing_ok=True)


def make_client():
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        raise ValueError("Set X_BEARER_TOKEN in your environment.")

    last_request = None

    def get(endpoint, parameters):
        nonlocal last_request
        if last_request is not None:
            time.sleep(max(0, 1.1 - (time.monotonic() - last_request)))
        url = f"{API_ROOT}{endpoint}?{urlencode(parameters)}"
        request = Request(url, headers={"Authorization": f"Bearer {token}"})
        last_request = time.monotonic()
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            hints = {
                401: "Check the app bearer token.",
                402: "Check the project's X API credit balance.",
                403: "Check that the app has access to this endpoint.",
                429: "Wait for the X API limit to reset before retrying.",
            }
            raise ValueError(
                f"X API returned HTTP {error.code}. {hints.get(error.code, '')}".strip()
            ) from None
        except URLError as error:
            raise ValueError(f"Could not reach the X API: {error.reason}") from None

    return get


def sync(index, get, backfill=False):
    previous_end = index["last_search_end"]
    # Pin the same end time across every page and leave time for X to index posts.
    end = datetime.now(timezone.utc) - timedelta(minutes=1)
    end_time = x_timestamp(end)
    if previous_end and utc_time(end_time) <= utc_time(previous_end):
        raise ValueError("Wait until the search end is later than the last refresh.")

    parameters = {"query": f"from:{HANDLE}", "max_results": 500, "end_time": end_time}
    if previous_end and not backfill:
        # Revisit one day to catch posts that X indexed late.
        parameters["start_time"] = x_timestamp(utc_time(previous_end) - timedelta(days=1))

    found = set()
    cursors = set()
    while True:
        page = get("/tweets/search/all", parameters)
        if page.get("errors") or "meta" not in page:
            raise ValueError("X returned an incomplete search page. The index was preserved.")
        for post in page.get("data", []):
            post_id = post.get("id")
            if not valid_id(post_id):
                raise ValueError("X returned an invalid post ID. The index was preserved.")
            found.add(post_id)

        cursor = page["meta"].get("next_token")
        if not cursor:
            break
        if cursor in cursors:
            raise ValueError("X repeated a page cursor. The index was preserved.")
        cursors.add(cursor)
        parameters["next_token"] = cursor

    prior = set(index["ids"])
    updated = {
        **index,
        "last_search_end": end_time,
        "ids": sorted(prior | found, key=int),
    }
    if read_index() != index:
        raise ValueError("The index changed during the search. Retry against the new index.")
    write_index(updated)
    print(f"Added {len(found - prior)} IDs. Indexed {len(updated['ids'])} in total.")


def post_url(post_id):
    return f"https://x.com/i/status/{post_id}"


def print_posts(ids, get):
    for start in range(0, len(ids), 100):
        batch = ids[start : start + 100]
        page = get(
            "/tweets",
            {
                "ids": ",".join(batch),
                "post.fields": "created_at,conversation_id,note_post,entities,attachments",
            },
        )
        if "data" not in page and "errors" not in page:
            raise ValueError("X returned an unexpected post lookup response.")
        posts = {post["id"]: post for post in page.get("data", [])}
        for post_id in batch:
            record = {"id": post_id, "url": post_url(post_id)}
            post = posts.get(post_id)
            if post is None:
                record["available"] = False
            else:
                note = post.get("note_post") or post.get("note_tweet") or {}
                record.update(post, available=True, text=note.get("text", post["text"]))
            print(json.dumps(record, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    refresh = commands.add_parser("sync", help="backfill or refresh the index using X")
    refresh.add_argument("--backfill", action="store_true", help="search the full history again")
    commands.add_parser("links", help="print indexed post links in chronological order")
    fetch = commands.add_parser("fetch", help="print current post data as chronological JSONL")
    fetch.add_argument("ids", nargs="*", help="optional subset of IDs from the index")
    args = parser.parse_args()

    try:
        index = read_index()
        ids = index["ids"]
        if args.command == "links":
            for post_id in ids:
                print(post_url(post_id))
        elif args.command == "sync":
            sync(index, make_client(), args.backfill)
        elif args.command == "fetch":
            if args.ids:
                requested = set(args.ids)
                if not requested.issubset(ids):
                    raise ValueError("Each requested post ID must be in the index.")
                ids = [post_id for post_id in ids if post_id in requested]
            if ids:
                print_posts(ids, make_client())
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
