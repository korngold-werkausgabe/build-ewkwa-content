#!/usr/bin/env python3
"""Fill the automatic concordance plists of a context JSON.

For every double page in ``context_<edition_id>.json`` this script collects the
measures of its pages from the measured edition (``Quellen/Vertaktung_*.xml``)
and looks up the matching connections in the concordance XMLs
(``Konkordanzen/*.xml``). The result is written to

    double_pages[i].plists.auto = {"all": "doc1.xml#m1#m2 doc2.xml#m7 ..."}

- ``plists.auto`` belongs to this script: it is created or replaced as a whole.
- ``plists.manual`` (and every other key) is never touched.

How the plist is built:

1. Every ``<pb n="...">`` of the edition starts a page; all ``<measure>``
   elements after it (in document order, up to the next ``<pb>``) belong to
   that page. Each label in ``page_labels`` must match exactly one ``pb/@n``.
2. The edition is expected to be one of the ``<source>`` elements of each
   ``<connection>`` in the concordance XML (``source-target`` = the root
   ``xml:id`` of the edition). A connection belongs to a page if one of its
   edition measure targets is a measure of that page. A measure without
   connection only produces a warning.
3. For every ``<source>`` of the found connections, ``source-target`` is
   resolved to a file in ``Quellen/`` (by the root ``xml:id`` of the file) and
   combined with the measure ids. Ids of the same file are merged into one
   entry: ``doc.xml#id1#id2``. Files keep the order of their first appearance.

Usage (from the root of the edition repository):

    python3 build-ewkwa-content/build-context-plists/fill_context_plists.py \\
        [--context_path Bandkontext] [--edition_path Quellen/Vertaktung_x.xml] \\
        [--conc_path Konkordanzen] [--sources_path Quellen] [--check]

Nothing is written if any input has an error. A context JSON is only
rewritten if its content changes. With --check nothing is written; the exit
code is 1 if a context JSON is not up to date.
"""

import argparse
import copy
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_CONTEXT_PATH = Path("Bandkontext")
DEFAULT_CONC_PATH = Path("Konkordanzen")
DEFAULT_SOURCES_PATH = Path("Quellen")
EDITION_GLOB = "Vertaktung_*.xml"

CONTEXT_FILE_PATTERN = re.compile(r"^context_(.+)\.json$")
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


class ContextError(ValueError):
    """Raised when the inputs cannot be turned into valid plists."""


def local_name(tag):
    """Return the tag without namespace ('{ns}measure' -> 'measure')."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def split_ids(value):
    """Split a reference attribute ('#a b #c') into plain ids (['a', 'b', 'c'])."""
    return [token.lstrip("#") for token in (value or "").split() if token.lstrip("#")]


def parse_xml(path):
    try:
        return ET.parse(path).getroot()
    except ET.ParseError as e:
        raise ContextError(f"{path}: invalid XML: {e}") from e


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #

def build_source_index(sources_path):
    """Return {root xml:id: file name} for all XML files in sources_path."""
    sources_path = Path(sources_path)
    if not sources_path.is_dir():
        raise ContextError(f"sources folder '{sources_path}' does not exist")
    index = {}
    for path in sorted(sources_path.glob("*.xml")):
        root_id = parse_xml(path).get(XML_ID)
        if not root_id:
            continue
        if root_id in index:
            raise ContextError(
                f"xml:id '{root_id}' is the root id of both {index[root_id]} and {path.name}"
            )
        index[root_id] = path.name
    return index


def find_edition_file(edition_path, sources_path):
    """Return the measured edition: the given path or the only Vertaktung_*.xml."""
    if edition_path:
        edition_path = Path(edition_path)
        if not edition_path.is_file():
            raise ContextError(f"edition '{edition_path}' does not exist")
        return edition_path
    candidates = sorted(Path(sources_path).glob(EDITION_GLOB))
    if len(candidates) != 1:
        found = ", ".join(c.name for c in candidates) or "none"
        raise ContextError(
            f"expected exactly one {EDITION_GLOB} in '{sources_path}' (found: {found}); use --edition_path"
        )
    return candidates[0]


class Edition:
    """The measured edition: its root id and the measures of every page."""

    def __init__(self, path):
        self.path = Path(path)
        root = parse_xml(self.path)
        self.root_id = root.get(XML_ID)
        if not self.root_id:
            raise ContextError(f"{self.path.name}: root element has no xml:id")

        self.pages = {}         # page label -> list of lists of measure ids (one list per <pb>)
        self.measure_n = {}     # measure id -> @n (for messages)
        current = None
        for element in root.iter():
            name = local_name(element.tag)
            if name == "pb":
                current = []
                self.pages.setdefault((element.get("n") or "").strip(), []).append(current)
            elif name == "measure" and current is not None:
                measure_id = element.get(XML_ID)
                if measure_id:
                    current.append(measure_id)
                    self.measure_n[measure_id] = element.get("n", "?")

    def measures_of_page(self, label, where):
        hits = self.pages.get(label)
        if not hits:
            raise ContextError(f"{where}: page label '{label}' not found as <pb n> in {self.path.name}")
        if len(hits) > 1:
            raise ContextError(
                f"{where}: page label '{label}' occurs {len(hits)} times as <pb n> in {self.path.name}"
            )
        return hits[0]


def find_conc_files(conc_path):
    conc_path = Path(conc_path)
    if conc_path.is_file():
        return [conc_path]
    if conc_path.is_dir():
        return sorted(conc_path.glob("*.xml"))
    raise ContextError(f"concordance path '{conc_path}' does not exist")


def build_connection_index(conc_files, edition_root_id):
    """Return {edition measure id: [connection, ...]} over all concordance files."""
    index = {}
    for path in conc_files:
        root = parse_xml(path)
        for connection in root.iter():
            if local_name(connection.tag) != "connection":
                continue
            for source in connection:
                if local_name(source.tag) != "source":
                    continue
                if split_ids(source.get("source-target")) != [edition_root_id]:
                    continue
                for measure_id in source_measure_ids(source):
                    hits = index.setdefault(measure_id, [])
                    if not any(c is connection for c in hits):
                        hits.append(connection)
    return index


def source_measure_ids(source):
    """Return the measure ids of a <source> (directly or inside <part>), in order."""
    ids = []
    for element in source.iter():
        if local_name(element.tag) == "measure":
            ids.extend(split_ids(element.get("target")))
    return ids


# --------------------------------------------------------------------------- #
# Plists
# --------------------------------------------------------------------------- #

def build_plist(connections, source_index, where):
    """Return the plist string: one entry 'file.xml#id1#id2' per source file."""
    per_file = {}  # file name -> list of ids (dict keeps insertion order)
    for connection in connections:
        for source in connection:
            if local_name(source.tag) != "source":
                continue
            target = source.get("source-target", "")
            targets = split_ids(target)
            if len(targets) != 1 or targets[0] not in source_index:
                raise ContextError(
                    f"{where}: connection n='{connection.get('n', '?')}': source-target '{target}' "
                    f"is not the root xml:id of a file in the sources folder"
                )
            ids = per_file.setdefault(source_index[targets[0]], [])
            for measure_id in source_measure_ids(source):
                if measure_id not in ids:
                    ids.append(measure_id)
    return " ".join(f"{name}#{'#'.join(ids)}" for name, ids in per_file.items() if ids)


def fill_context(context, edition, connection_index, source_index, warn):
    """Return a copy of the context with plists.auto filled for every double page."""
    if not isinstance(context, dict) or not isinstance(context.get("double_pages"), list):
        raise ContextError("the context has no list 'double_pages'")
    context = copy.deepcopy(context)

    for index, page in enumerate(context["double_pages"]):
        if not isinstance(page, dict):
            raise ContextError(f"double_pages[{index}] is not an object")
        labels = page.get("page_labels")
        where = f"double_pages[{index}] (pages {labels})"
        if not isinstance(labels, list) or not labels:
            raise ContextError(f"{where}: has no page_labels")

        connections = []
        for label in labels:
            label = str(label).strip()
            for measure_id in edition.measures_of_page(label, where):
                hits = connection_index.get(measure_id)
                if not hits:
                    warn(f"{where}: no connection for measure n='{edition.measure_n[measure_id]}' "
                         f"(xml:id '{measure_id}') on page {label}")
                    continue
                for connection in hits:
                    if not any(c is connection for c in connections):
                        connections.append(connection)

        plists = page.get("plists")
        if plists is None:
            plists = page["plists"] = {}
        elif not isinstance(plists, dict):
            raise ContextError(f"{where}: 'plists' is not an object")
        plists["auto"] = {"all": build_plist(connections, source_index, where)}
    return context


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #

def find_context_files(context_path):
    """Return the context JSON files: the file itself, or all context_*.json in a folder."""
    context_path = Path(context_path)
    if context_path.is_dir():
        return sorted(p for p in context_path.glob("context_*.json") if CONTEXT_FILE_PATTERN.match(p.name))
    if context_path.is_file():
        return [context_path]
    raise ContextError(f"'{context_path}' does not exist")


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=4) + "\n"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Fill plists.auto of context_<edition_id>.json from the measured edition and the concordances."
    )
    parser.add_argument("--context_path", default=str(DEFAULT_CONTEXT_PATH),
                        help="Context JSON file or folder with context_*.json (default: Bandkontext)")
    parser.add_argument("--edition_path", default=None,
                        help=f"Measured edition (default: the only {EDITION_GLOB} in the sources folder)")
    parser.add_argument("--conc_path", default=str(DEFAULT_CONC_PATH),
                        help="Concordance XML file or folder with *.xml (default: Konkordanzen)")
    parser.add_argument("--sources_path", default=str(DEFAULT_SOURCES_PATH),
                        help="Folder with the source XML files (default: Quellen)")
    parser.add_argument("--check", action="store_true",
                        help="Write nothing; exit 1 if a context JSON is not up to date")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        context_files = find_context_files(args.context_path)
        if not context_files:
            print(f"[WARN] no context_*.json in '{args.context_path}', nothing to do", file=sys.stderr)
            return 0

        source_index = build_source_index(args.sources_path)
        edition = Edition(find_edition_file(args.edition_path, args.sources_path))
        connection_index = build_connection_index(find_conc_files(args.conc_path), edition.root_id)
        if not connection_index:
            print(f"[WARN] no connection in '{args.conc_path}' has the edition "
                  f"({edition.path.name}, #{edition.root_id}) as source", file=sys.stderr)

        # Compute everything first, so that an error never leaves half-written files behind.
        results = []
        for context_file in context_files:
            warnings = []
            try:
                with open(context_file, encoding="utf-8-sig") as f:
                    original_text = f.read()
                context = json.loads(original_text)
                filled = fill_context(context, edition, connection_index, source_index, warnings.append)
            except json.JSONDecodeError as e:
                raise ContextError(f"{context_file.name}: invalid JSON: {e}") from e
            except ContextError as e:
                raise ContextError(f"{context_file.name}: {e}") from e
            for warning in warnings:
                print(f"[WARN] {context_file.name}: {warning}", file=sys.stderr)
            results.append((context_file, context, filled, original_text, len(warnings)))

        outdated = 0
        for context_file, context, filled, original_text, n_warnings in results:
            new_text = dump_json(filled)
            if filled == context and new_text == original_text:
                print(f"{context_file}: up to date ({n_warnings} warnings)")
                continue
            outdated += 1
            changed = sum(1 for old, new in zip(context["double_pages"], filled["double_pages"]) if old != new)
            if args.check:
                print(f"{context_file}: NOT up to date ({changed} double pages would change)")
                continue
            with open(context_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(new_text)
            print(f"{context_file}: updated {changed} double pages ({n_warnings} warnings)")
    except (ContextError, OSError, UnicodeDecodeError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 1 if args.check and outdated else 0


if __name__ == "__main__":
    sys.exit(main())
