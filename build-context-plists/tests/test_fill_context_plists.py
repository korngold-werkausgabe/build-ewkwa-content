"""Tests for fill_context_plists.py.

Run from build-context-plists:  python3 -m unittest discover tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import fill_context_plists as fcp  # noqa: E402

EDITION_ID = "ewk-itm_edition"
EDITION_FILE = "Vertaktung_test.xml"

# Two movements, measure numbering restarts; page 2 spans the movement boundary.
EDITION_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei" xml:id="{EDITION_ID}">
  <music><body>
    <mdiv xml:id="mdiv1" n="1"><score><section>
      <pb n="1"/>
      <measure xml:id="e1" n="1"/>
      <measure xml:id="e2" n="2"/>
      <pb n="2"/>
      <measure xml:id="e3" n="3"/>
    </section></score></mdiv>
    <mdiv xml:id="mdiv2" n="2"><score><section>
      <measure xml:id="e4" n="1"/>
      <pb n="3"/>
      <measure xml:id="e5" n="2"/>
      <pb n="4"/>
      <measure xml:id="e6" n="3"/>
    </section></score></mdiv>
  </body></music>
</mei>
"""

SOURCES = {
    "edirom-source_A.xml": "ewk-itm_A",
    "edirom-source_B.xml": "ewk-itm_B",
    "edirom-source_P.xml": "ewk-itm_P",
}


def source(target, *measure_targets, parts=None):
    inner = "".join(f'<measure target="{t}"/>' for t in measure_targets)
    if parts:
        inner += "".join(
            "<part>" + "".join(f'<measure target="{t}"/>' for t in p) + "</part>" for p in parts
        )
    return f'<source source-label="x" source-target="#{target}">{inner}</source>'


def connection(n, *sources):
    return f'<connection n="{n}">{"".join(sources)}</connection>'


CONC_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<concordance xml:id="ewk-conc_1">
  <labels xml:lang="de"/>
  {connection(1, source(EDITION_ID, "#e1"), source("ewk-itm_A", "#a1"), source("ewk-itm_B", "#x1"))}
  {connection(2, source(EDITION_ID, "#e2"), source("ewk-itm_A", "#a2"), source("ewk-itm_B", "#x2 x3"))}
  {connection(3, source(EDITION_ID, "#e3"), source("ewk-itm_A", "#a3"),
              source("ewk-itm_P", parts=[["#p3v1"], ["#p3v2"]]))}
  {connection(4, source(EDITION_ID, "#e4"), source("ewk-itm_A", "#a1"))}
</concordance>
"""


def page(labels, plists=None, **extra):
    entry = {"page_labels": list(labels), "work_id": "", "connection_id": "c"}
    if plists is not None:
        entry["plists"] = plists
    entry.update(extra)
    return entry


class TempRepoTestCase(unittest.TestCase):
    """A temporary edition repository with Quellen/, Konkordanzen/ and Bandkontext/."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.quellen = self.root / "Quellen"
        self.konk = self.root / "Konkordanzen"
        self.kontext = self.root / "Bandkontext"
        for folder in (self.quellen, self.konk, self.kontext):
            folder.mkdir()
        (self.quellen / EDITION_FILE).write_text(EDITION_XML, encoding="utf-8")
        for name, root_id in SOURCES.items():
            (self.quellen / name).write_text(
                f'<mei xmlns="http://www.music-encoding.org/ns/mei" xml:id="{root_id}"/>', encoding="utf-8"
            )
        (self.konk / "conc.xml").write_text(CONC_XML, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def write_context(self, double_pages, name="context_test.json"):
        path = self.kontext / name
        path.write_text(json.dumps({"comment": "", "double_pages": double_pages}, indent=4) + "\n",
                        encoding="utf-8")
        return path

    def read_context(self, name="context_test.json"):
        return json.loads((self.kontext / name).read_text(encoding="utf-8"))

    def run_main(self, *extra):
        argv = ["--context_path", str(self.kontext), "--conc_path", str(self.konk),
                "--sources_path", str(self.quellen), *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fcp.main(argv)
        return code, out.getvalue(), err.getvalue()

    def auto(self, index, name="context_test.json"):
        return self.read_context(name)["double_pages"][index]["plists"]["auto"]


class TestPlists(TempRepoTestCase):
    def test_merges_ids_per_file(self):
        self.write_context([page(["1", "2"])])
        code, _, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.auto(0), {"all": (
            f"{EDITION_FILE}#e1#e2#e3#e4 "
            "edirom-source_A.xml#a1#a2#a3 "
            "edirom-source_B.xml#x1#x2#x3 "
            "edirom-source_P.xml#p3v1#p3v2"
        )})

    def test_page_spanning_movements_uses_ids_not_numbers(self):
        # page 2 has e3 (mvt 1, n=3) and e4 (mvt 2, n=1); a1 of connection 4 is merged with nothing new
        self.write_context([page(["2"])])
        code, _, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.auto(0), {"all": (
            f"{EDITION_FILE}#e3#e4 edirom-source_A.xml#a3#a1 edirom-source_P.xml#p3v1#p3v2"
        )})

    def test_single_page_label(self):
        self.write_context([page(["1"])])
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.auto(0)["all"],
                         f"{EDITION_FILE}#e1#e2 edirom-source_A.xml#a1#a2 edirom-source_B.xml#x1#x2#x3")

    def test_manual_is_kept_and_auto_replaced(self):
        manual = {"de": "www.test.de doc9.xml#5", "en": "www.test.com doc9.xml#5"}
        self.write_context([page(["1"], plists={"auto": {"all": "old", "en": "old"}, "manual": manual},
                                 comment="keep me")])
        self.assertEqual(self.run_main()[0], 0)
        entry = self.read_context()["double_pages"][0]
        self.assertEqual(entry["plists"]["manual"], manual)
        self.assertEqual(list(entry["plists"]["auto"]), ["all"])
        self.assertEqual(entry["comment"], "keep me")

    def test_creates_plists(self):
        self.write_context([page(["1"])])
        self.assertEqual(self.run_main()[0], 0)
        self.assertIn("all", self.auto(0))

    def test_missing_connection_warns(self):
        self.write_context([page(["3", "4"])])  # e5, e6 have no connection
        code, _, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertIn("no connection for measure n='2'", err)
        self.assertIn("e6", err)
        self.assertEqual(self.auto(0), {"all": ""})


class TestErrors(TempRepoTestCase):
    def assert_fails_without_writing(self, double_pages, message):
        path = self.write_context(double_pages)
        before = path.read_text(encoding="utf-8")
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn(message, err)
        self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_unknown_page_label(self):
        self.assert_fails_without_writing([page(["1"]), page(["99"])], "page label '99' not found")

    def test_duplicate_page_label(self):
        xml = EDITION_XML.replace('<pb n="4"/>', '<pb n="3"/>')
        (self.quellen / EDITION_FILE).write_text(xml, encoding="utf-8")
        self.assert_fails_without_writing([page(["3"])], "occurs 2 times")

    def test_no_page_labels(self):
        self.assert_fails_without_writing([page([])], "has no page_labels")

    def test_unknown_source_target(self):
        (self.quellen / "edirom-source_B.xml").unlink()
        self.assert_fails_without_writing([page(["1"])], "source-target '#ewk-itm_B'")

    def test_no_or_several_editions(self):
        self.write_context([page(["1"])])
        (self.quellen / "Vertaktung_other.xml").write_text(EDITION_XML.replace(EDITION_ID, "x"),
                                                            encoding="utf-8")
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("expected exactly one", err)
        code, _, err = self.run_main("--edition_path", str(self.quellen / EDITION_FILE))
        self.assertEqual(code, 0, err)

    def test_error_in_one_file_writes_nothing(self):
        good = self.write_context([page(["1"])], name="context_a.json")
        before = good.read_text(encoding="utf-8")
        self.write_context([page(["99"])], name="context_b.json")
        self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(good.read_text(encoding="utf-8"), before)


class TestIdempotence(TempRepoTestCase):
    def test_second_run_and_check(self):
        path = self.write_context([page(["1", "2"])])
        self.assertEqual(self.run_main("--check")[0], 1)
        self.assertEqual(self.run_main()[0], 0)
        after_first = path.read_bytes()
        code, out, _ = self.run_main("--check")
        self.assertEqual(code, 0)
        self.assertIn("up to date", out)
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(path.read_bytes(), after_first)

    def test_check_writes_nothing(self):
        path = self.write_context([page(["1"])])
        before = path.read_bytes()
        self.run_main("--check")
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
