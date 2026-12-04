#!/usr/bin/env python3
"""Generate an nginx map file for the QR code resolver from a context JSON.

Every double page in ``context_<edition_id>.json`` that has a QR code gets one
line in ``<edition_id>.map``:

    /b1-6/001 https://korngold-werkausgabe.de/edition/b1-6/edirom?edition=b1-6&work=1234&connection=abcd;

- The key is the path of the QR code URL (everything after
  https://qr.korngold-werkausgabe.de).
- The target is the Edirom URL with the parameters edition, work (only if
  work_id is not empty) and connection.
- Every line ends with a semicolon, as nginx's map directive and the
  qr-code-resolver's check-targets script require.

The edition_id is taken from the file name (context_b1-6.json -> b1-6).

Usage (from the root of the edition repository):

    python3 build-ewkwa-content/build-qr-map/context_json_to_map.py \
        [--context_path Bandkontext] [--output_path Bandkontext] \
        [--frbr_path frbr-tree.xml]

--context_path may be a single context JSON or a folder; for a folder every
context_*.json in it is converted. The map is written to
<output_path>/<edition_id>.map (default: the folder of the context JSON); an
existing file is overwritten. Nothing is written if any input has an error.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

QR_BASE_URL = "https://qr.korngold-werkausgabe.de"
QR_HOST = urlsplit(QR_BASE_URL).hostname

DEFAULT_CONTEXT_PATH = Path("Bandkontext")
DEFAULT_FRBR_PATH = Path("frbr-tree.xml")

CONTEXT_FILE_PATTERN = re.compile(r"^context_(.+)\.json$")
# Same rule as check-targets in qr-code-resolver: nginx looks short URLs up decoded,
# so only unreserved characters and slashes can ever match.
KEY_CHARS = re.compile(r"^[A-Za-z0-9/._~-]+$")


class ContextError(ValueError):
    """Raised when a context JSON cannot be turned into a valid map."""


def edition_id_from_filename(path):
    """Return the edition id from a file name like 'context_b1-6.json'."""
    match = CONTEXT_FILE_PATTERN.match(Path(path).name)
    if not match:
        raise ContextError(f"'{Path(path).name}' is not named context_<edition_id>.json")
    return match.group(1)


def get_edirom_url(edition_id, frbr_path=DEFAULT_FRBR_PATH):
    """Return the URL of the Edirom instance of the edition."""
    # TODO: read the Edirom URL from frbr_path (frbr-tree.xml) once it has a field for it
    #       (e.g. <ptr type="edirom" target="..."/> in fileDesc/pubStmt). Until then: placeholder.
    return f"https://korngold-werkausgabe.de/edition/{edition_id}/edirom"


def qr_key(url, where):
    """Return the short URL (the path of the QR code URL) used as key in the map."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != QR_HOST:
        raise ContextError(f"{where}: QR code URL '{url}' does not start with {QR_BASE_URL}/")
    if parts.query or parts.fragment:
        raise ContextError(f"{where}: QR code URL '{url}' must not have a query or fragment")
    key = parts.path
    if key in ("", "/") or key.endswith("/") or "//" in key:
        raise ContextError(f"{where}: QR code URL '{url}' has no usable path after {QR_BASE_URL}")
    if not KEY_CHARS.match(key):
        raise ContextError(
            f"{where}: QR code URL '{url}' may only contain letters, digits and / . _ ~ - in its path"
        )
    return key


def build_target(edirom_url, edition_id, connection_id, work_id=""):
    """Return the Edirom URL the short URL resolves to."""
    params = [("edition", edition_id)]
    if work_id:
        params.append(("work", work_id))
    params.append(("connection", connection_id))
    return f"{edirom_url}?{urlencode(params, quote_via=quote)}"


def _text(value):
    """Normalize an optional JSON value to a stripped string."""
    return "" if value is None else str(value).strip()


def build_map_lines(context, edition_id, edirom_url):
    """Return the map lines (without header) for all double pages with a QR code."""
    double_pages = context.get("double_pages") if isinstance(context, dict) else None
    if not isinstance(double_pages, list):
        raise ContextError("the context has no list 'double_pages'")

    lines = []
    seen = {}
    for index, page in enumerate(double_pages):
        if not isinstance(page, dict):
            raise ContextError(f"double_pages[{index}] is not an object")
        where = f"double_pages[{index}] (pages {page.get('page_labels', '?')})"

        qr_code = page.get("qr_code")
        url = _text(qr_code.get("url")) if isinstance(qr_code, dict) else ""
        if not url:
            continue  # no QR code: not part of the map

        key = qr_key(url, where)
        connection_id = _text(page.get("connection_id"))
        if not connection_id:
            raise ContextError(f"{where}: has a QR code but no connection_id")

        # nginx ignores upper/lower case in map keys and refuses duplicates
        lower = key.lower()
        if lower in seen:
            raise ContextError(f"{where}: short URL '{key}' is already used by {seen[lower]}")
        seen[lower] = where

        target = build_target(edirom_url, edition_id, connection_id, _text(page.get("work_id")))
        lines.append(f"{key} {target};")
    return lines


def convert(context_file, frbr_path=DEFAULT_FRBR_PATH):
    """Read one context JSON and return (edition_id, map lines)."""
    edition_id = edition_id_from_filename(context_file)
    try:
        with open(context_file, encoding="utf-8-sig") as f:
            context = json.load(f)
    except json.JSONDecodeError as e:
        raise ContextError(f"{Path(context_file).name}: invalid JSON: {e}") from e
    try:
        lines = build_map_lines(context, edition_id, get_edirom_url(edition_id, frbr_path))
    except ContextError as e:
        raise ContextError(f"{Path(context_file).name}: {e}") from e
    return edition_id, lines


def write_map(lines, output_path, edition_id, source_name):
    """Write <output_path>/<edition_id>.map (Unix line endings), overwriting it."""
    output_path = Path(output_path)
    output_path.mkdir(parents=True, exist_ok=True)
    out_file = output_path / f"{edition_id}.map"
    header = f"# generated by context_json_to_map from {source_name} - do not edit"
    with open(out_file, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join([header, *lines]) + "\n")
    return out_file


def find_context_files(context_path):
    """Return the context JSON files: the file itself, or all context_*.json in a folder."""
    context_path = Path(context_path)
    if context_path.is_dir():
        # An empty folder is fine: the edition simply has no context JSON (yet).
        return sorted(context_path.glob("context_*.json"))
    if context_path.is_file():
        return [context_path]
    raise ContextError(f"'{context_path}' does not exist")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate <edition_id>.map for the QR code resolver from context_<edition_id>.json."
    )
    parser.add_argument("--context_path", default=str(DEFAULT_CONTEXT_PATH),
                        help="Context JSON file or folder with context_*.json (default: Bandkontext)")
    parser.add_argument("--output_path", default=None,
                        help="Folder to write the map files to (default: folder of the context JSON)")
    parser.add_argument("--frbr_path", default=str(DEFAULT_FRBR_PATH),
                        help="Path to frbr-tree.xml (default: frbr-tree.xml)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        context_files = find_context_files(args.context_path)
        if not context_files:
            print(f"[WARN] no context_*.json in '{args.context_path}', no map written", file=sys.stderr)
            return 0
        # Check everything first, so that an error never leaves half-written maps behind.
        results = [(context_file, *convert(context_file, args.frbr_path)) for context_file in context_files]
        for context_file, edition_id, lines in results:
            output_path = args.output_path if args.output_path is not None else context_file.parent
            out_file = write_map(lines, output_path, edition_id, context_file.name)
            if not lines:
                print(f"[WARN] {context_file.name} has no double pages with a QR code", file=sys.stderr)
            print(f"Wrote {len(lines)} short URLs to {out_file}")
    except (ContextError, OSError, UnicodeDecodeError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
