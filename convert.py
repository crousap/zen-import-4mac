#!/usr/bin/env python3
"""Convert Arc browser HTML bookmark export to Zen browser session format.

Writes to both zen-sessions.jsonlz4 and sessionstore-backups/recovery.jsonlz4
so the primary Firefox session store and Zen's own session store stay in sync.
"""

import argparse
import json
import random
import struct
import time
import uuid
from pathlib import Path

import re

import lz4.block

MOZLZ4_MAGIC = b"mozLz40\0"

ZEN_PROFILE = Path.home() / "Library/Application Support/zen"


# ── mozlz4 I/O ─────────────────────────────────────────────────────────────


def mozlz4_read(path: Path) -> dict:
    with open(path, "rb") as f:
        magic = f.read(8)
        if magic != MOZLZ4_MAGIC:
            raise ValueError(f"Not a mozlz4 file: {path}")
        raw = f.read()
    size = struct.unpack("<I", raw[:4])[0]
    return json.loads(lz4.block.decompress(raw[4:], uncompressed_size=size))


def mozlz4_write(path: Path, data: dict) -> None:
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = lz4.block.compress(blob, store_size=False)
    with open(path, "wb") as f:
        f.write(MOZLZ4_MAGIC)
        f.write(struct.pack("<I", len(blob)))
        f.write(compressed)


# ── ID generators ───────────────────────────────────────────────────────────

_counter = 0


def _gen_uuid() -> str:
    return "{" + str(uuid.uuid4()) + "}"


def _gen_id() -> str:
    global _counter
    _counter += 1
    return f"{int(time.time() * 1000)}-{_counter}"


# ── HTML parser ─────────────────────────────────────────────────────────────


class BookmarkNode:
    __slots__ = ("title", "type", "url", "children")

    def __init__(self, title: str, node_type: str, url: str = "", children=None):
        self.title = title
        self.type = node_type
        self.url = url
        self.children = children or []


_RE_H3 = re.compile(r"<DT><H3[^>]*>(.*?)</H3>", re.IGNORECASE)
_RE_A = re.compile(r'<DT><A\s+HREF="([^"]*)"[^>]*>(.*?)</A>', re.IGNORECASE)
_RE_DL_OPEN = re.compile(r"<DL>", re.IGNORECASE)
_RE_DL_CLOSE = re.compile(r"</DL>", re.IGNORECASE)


def parse_html(path: Path) -> list[BookmarkNode]:
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read()

    lines = raw.replace("<p>", "").replace("</p>", "").splitlines()
    root: list[BookmarkNode] = []
    stack: list[list[BookmarkNode]] = [root]

    for line in lines:
        stripped = line.strip()

        h3 = _RE_H3.search(stripped)
        if h3:
            node = BookmarkNode(h3.group(1), "folder")
            stack[-1].append(node)
            continue

        a = _RE_A.search(stripped)
        if a:
            url, title = a.group(1), a.group(2) or a.group(1)
            stack[-1].append(BookmarkNode(title, "bookmark", url=url))
            continue

        if _RE_DL_OPEN.search(stripped):
            parent = stack[-1][-1] if stack[-1] else None
            if parent and parent.type == "folder":
                stack.append(parent.children)
            continue

        if _RE_DL_CLOSE.search(stripped):
            if len(stack) > 1:
                stack.pop()
            continue

    spaces = [n for n in root if n.type == "folder"]
    for s in spaces:
        s.type = "space"
    return spaces



# ── Builders ────────────────────────────────────────────────────────────────


def _color_for_name(name: str) -> list[int]:
    h = hash(name) & 0xFFFFFFFF
    return [160 + (h % 80), 160 + ((h >> 8) % 80), 160 + ((h >> 16) % 80)]


def build_space(name: str, container_id: int) -> dict:
    return {
        "uuid": _gen_uuid(),
        "name": name,
        "theme": {
            "type": "gradient",
            "gradientColors": [
                {
                    "c": _color_for_name(name),
                    "isCustom": False,
                    "algorithm": "floating",
                    "isPrimary": True,
                    "lightness": "80",
                    "position": {"x": 236, "y": 111},
                    "type": "explicit-lightness",
                }
            ],
            "opacity": 0.5,
            "texture": 0.9375,
        },
        "containerTabId": container_id,
        "hasCollapsedPinnedTabs": False,
    }


def build_tab(
    url: str,
    title: str,
    workspace_uuid: str,
    container_id: int,
    pinned: bool = True,
    group_id: str | None = None,
) -> dict:
    entry = {
        "url": url,
        "title": title,
        "cacheKey": 0,
        "ID": random.randint(100, 2**31),
        "docshellUUID": _gen_uuid(),
        "resultPrincipalURI": None,
        "hasUserInteraction": False,
        "triggeringPrincipal_base64": '{"3":{}}',
        "docIdentifier": random.randint(1, 10000),
        "transient": False,
        "navigationKey": _gen_uuid(),
        "navigationId": _gen_uuid(),
    }

    tab: dict = {
        "entries": [entry],
        "lastAccessed": int(time.time() * 1000),
        "pinned": pinned,
        "hidden": False,
        "zenWorkspace": workspace_uuid,
        "zenSyncId": _gen_id(),
        "zenEssential": False,
        "zenDefaultUserContextId": "true",
        "zenPinnedIcon": None,
        "zenIsEmpty": False,
        "zenHasStaticIcon": False,
        "zenGlanceId": None,
        "zenIsGlance": False,
        "_zenPinnedInitialState": {"entry": dict(entry), "image": None},
        "zenLiveFolderItemId": None,
        "searchMode": None,
        "userContextId": container_id,
        "attributes": {},
        "index": 1,
        "image": None,
        "userTypedValue": "",
        "userTypedClear": 0,
    }
    if group_id:
        tab["groupId"] = group_id
    return tab


def build_folder(name: str, folder_id: str, workspace_uuid: str, parent_id: str | None = None, empty_tab_ids: list | None = None, prev_sibling: dict | None = None) -> dict:
    return {
        "pinned": True,
        "splitViewGroup": False,
        "id": folder_id,
        "name": name,
        "collapsed": True,
        "saveOnWindowClose": True,
        "parentId": parent_id,
        "prevSiblingInfo": prev_sibling,
        "emptyTabIds": empty_tab_ids or [],
        "userIcon": "",
        "workspaceId": workspace_uuid,
    }


def _build_empty_tab(workspace_uuid: str, container_id: int, group_id: str, sync_id: str) -> dict:
    entry = {
        "url": "about:blank",
        "triggeringPrincipal_base64": '{"3":{}}',
    }
    return {
        "entries": [entry],
        "lastAccessed": int(time.time() * 1000),
        "pinned": True,
        "hidden": False,
        "groupId": group_id,
        "zenWorkspace": workspace_uuid,
        "zenSyncId": sync_id,
        "zenEssential": False,
        "zenDefaultUserContextId": None,
        "zenPinnedIcon": None,
        "zenIsEmpty": True,
        "zenHasStaticIcon": False,
        "zenGlanceId": None,
        "zenIsGlance": False,
        "_zenPinnedInitialState": {"entry": dict(entry), "image": None},
        "zenLiveFolderItemId": None,
        "searchMode": None,
        "userContextId": container_id,
        "attributes": {},
        "index": 1,
        "image": None,
        "userTypedValue": "",
        "userTypedClear": 0,
    }


def build_group(name: str, group_id: str) -> dict:
    return {
        "pinned": True,
        "splitView": False,
        "id": group_id,
        "name": name,
        "color": "zen-workspace-color",
        "collapsed": True,
        "saveOnWindowClose": True,
    }


# ── Core conversion ─────────────────────────────────────────────────────────


def convert(
    arc_spaces: list[BookmarkNode],
    existing_space_names: dict[str, dict],
) -> tuple[list, list, list, list]:
    """Returns (new_spaces, new_tabs, new_folders, new_groups)."""
    spaces, tabs, folders, groups = [], [], [], []

    for arc_space in arc_spaces:
        if arc_space.title in existing_space_names:
            entry = existing_space_names[arc_space.title]
            ws_uuid = entry["uuid"]
            print(f"  ~ Merging into existing space: {arc_space.title}")
        else:
            space = build_space(arc_space.title, 0)
            spaces.append(space)
            ws_uuid = space["uuid"]
            print(f"  + New space: {arc_space.title}")

        tc = fc = 0

        def walk(children: list[BookmarkNode], gid: str | None = None, parent_folder_id: str | None = None):
            nonlocal tc, fc
            prev_sibling: dict | None = None
            for child in children:
                if child.type == "bookmark":
                    if not child.url or child.url.startswith("javascript:"):
                        continue
                    tab = build_tab(child.url, child.title, ws_uuid, 0, True, gid)
                    tabs.append(tab)
                    prev_sibling = {"type": "tab", "id": tab["zenSyncId"]}
                    tc += 1
                elif child.type == "folder" and child.children:
                    fid = _gen_id()
                    empty_tab_id = _gen_id()
                    folders.append(build_folder(child.title, fid, ws_uuid, parent_folder_id, [empty_tab_id], prev_sibling))
                    groups.append(build_group(child.title, fid))
                    tabs.append(_build_empty_tab(ws_uuid, 0, fid, empty_tab_id))
                    prev_sibling = {"type": "group", "id": fid}
                    fc += 1
                    walk(child.children, fid, fid)

        walk(arc_space.children)
        print(f"    {tc} tabs, {fc} folders")

    return spaces, tabs, folders, groups


# ── Profile discovery ───────────────────────────────────────────────────────


def find_profile_dir() -> Path | None:
    profiles = ZEN_PROFILE / "Profiles"
    if not profiles.is_dir():
        return None
    for d in profiles.iterdir():
        if d.is_dir() and (d / "zen-sessions.jsonlz4").exists():
            return d
    return None


# ── CLI ─────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Convert Arc HTML bookmarks to Zen browser sessions"
    )
    parser.add_argument(
        "--input", "-i", required=True, help="Arc HTML bookmark export file"
    )
    parser.add_argument(
        "--profile", "-p",
        help="Zen profile directory (auto-detected if omitted)",
    )
    parser.add_argument(
        "--output-dir", "-o", default=".",
        help="Directory for output files (default: current dir)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Also dump readable JSON for inspection",
    )
    args = parser.parse_args()

    profile = Path(args.profile) if args.profile else find_profile_dir()
    if not profile or not profile.is_dir():
        parser.error(
            "Could not find Zen profile. Specify --profile /path/to/profile"
        )

    zen_path = profile / "zen-sessions.jsonlz4"
    recovery_path = profile / "sessionstore-backups" / "recovery.jsonlz4"

    if not zen_path.exists():
        parser.error(f"zen-sessions.jsonlz4 not found in {profile}")
    if not recovery_path.exists():
        parser.error(f"recovery.jsonlz4 not found in {profile / 'sessionstore-backups'}")

    # ── Parse input ──
    print("Parsing HTML...")
    arc_spaces = parse_html(Path(args.input))
    print(f"  {len(arc_spaces)} spaces: {[s.title for s in arc_spaces]}")

    # ── Read existing sessions ──
    print("Reading existing sessions...")
    zen_data = mozlz4_read(zen_path)
    recovery_data = mozlz4_read(recovery_path)
    window = recovery_data["windows"][0]

    existing_names = {s["name"]: s for s in zen_data.get("spaces", [])}
    print(f"  Existing spaces: {list(existing_names.keys())}")

    # ── Convert ──
    print("Converting...")
    new_spaces, new_tabs, new_folders, new_groups = convert(
        arc_spaces, existing_names
    )

    if not new_tabs:
        print("Nothing to add.")
        return

    # ── Merge into zen-sessions ──
    zen_data.setdefault("spaces", []).extend(new_spaces)
    zen_data.setdefault("tabs", []).extend(new_tabs)
    zen_data.setdefault("folders", []).extend(new_folders)
    zen_data.setdefault("groups", []).extend(new_groups)
    zen_data["lastCollected"] = int(time.time() * 1000)

    # ── Merge into recovery (window[0]) ──
    window.setdefault("spaces", []).extend(new_spaces)
    window.setdefault("tabs", []).extend(new_tabs)
    window.setdefault("folders", []).extend(new_folders)
    window.setdefault("groups", []).extend(new_groups)

    # ── Write outputs ──
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    zen_out = out_dir / "zen-sessions.jsonlz4"
    recovery_out = out_dir / "recovery.jsonlz4"

    mozlz4_write(zen_out, zen_data)
    mozlz4_write(recovery_out, recovery_data)

    print(f"\nWritten:")
    print(f"  {zen_out}")
    print(f"  {recovery_out}")

    if args.json:
        for name, data in [("zen-sessions.json", zen_data), ("recovery.json", recovery_data)]:
            p = out_dir / name
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"  {p}")

    total_tabs = len(zen_data.get("tabs", []))
    total_spaces = len(zen_data.get("spaces", []))
    total_folders = len(zen_data.get("folders", []))
    print(f"\nTotal: {total_spaces} spaces, {total_tabs} tabs, {total_folders} folders")
    print(f"\nTo apply (with Zen CLOSED):")
    print(f"  cp '{zen_out}' '{zen_path}'")
    print(f"  cp '{recovery_out}' '{recovery_path}'")


if __name__ == "__main__":
    main()
