"""Tests for b-svg-diagram. Standard library only; the PNG test skips without rsvg-convert.

Run from the repository root:
    python3 -m unittest discover -s blocks/b-svg-diagram/test -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = os.path.dirname(HERE)
SCRIPTS = os.path.join(BLOCK, "scripts")
EXAMPLES = os.path.join(BLOCK, "examples")
sys.path.insert(0, SCRIPTS)
import svg_check  # noqa: E402
import svg_kit as kit  # noqa: E402
import svg_make  # noqa: E402

GOOD_BODY = """
<g class="c-teal"><rect class="shape" x="40" y="40" width="160" height="40" rx="6"/>
<text class="th" x="120" y="65" text-anchor="middle">Make the files</text></g>
<g class="c-gray"><rect class="shape" x="40" y="140" width="160" height="40" rx="6"/>
<text class="th" x="120" y="165" text-anchor="middle">Publish</text></g>
<path class="conn" d="M120 80V140" marker-end="url(#arrow)"/>
"""


def wrap(body, ramps=("teal", "gray"), lowest=180):
    return kit.wrap_svg("Test picture", "A test picture.", body, lowest, set(ramps))


def errors(svg_text):
    rep, _ = svg_check.check(svg_text.encode())
    return [e["rule"] for e in rep.errors]


class Validator(unittest.TestCase):
    def test_good_minimal_passes(self):
        self.assertEqual(errors(wrap(GOOD_BODY)), [])

    def test_every_golden_example_passes(self):
        names = sorted(n for n in os.listdir(EXAMPLES) if n.endswith(".svg"))
        self.assertEqual(len(names), 5)
        for n in names:
            with self.subTest(example=n):
                with open(os.path.join(EXAMPLES, n), "rb") as fh:
                    rep, meta = svg_check.check(fh.read())
                self.assertEqual(rep.errors, [])
                self.assertEqual(meta["viewBox"].split()[2], "680")

    def test_one_golden_per_kind(self):
        for kind in ("flowchart", "chart", "structural", "illustrative", "icon"):
            self.assertTrue(os.path.isfile(os.path.join(EXAMPLES, kind + ".svg")), kind)

    def test_broken_xml(self):
        self.assertEqual(errors(wrap(GOOD_BODY).replace("</g>", "", 1)), ["xml"])

    def test_doctype_refused(self):
        self.assertEqual(errors('<!DOCTYPE svg [<!ENTITY a "b">]>' + wrap(GOOD_BODY)), ["xml"])

    def test_wrong_viewbox(self):
        self.assertIn("viewbox", errors(wrap(GOOD_BODY).replace("0 0 680 ", "0 0 600 ")))

    def test_height_padding(self):
        too_tall = wrap(GOOD_BODY, lowest=300)
        self.assertIn("height", errors(too_tall))
        too_tight = wrap(GOOD_BODY, lowest=170)
        self.assertIn("height", errors(too_tight))

    def test_gradient_filter_script_refused(self):
        for bad in ('<linearGradient id="g"/>', '<filter id="f"/>', "<script>1</script>", '<image href="a.png"/>'):
            with self.subTest(bad=bad):
                self.assertIn("forbidden", errors(wrap(GOOD_BODY + bad)))

    def test_inline_colour_refused(self):
        self.assertIn("inline-colour", errors(wrap(GOOD_BODY.replace('class="shape"', 'class="shape" fill="#FF0000"', 1))))

    def test_inline_style_refused(self):
        self.assertIn("inline-style", errors(wrap(GOOD_BODY.replace('class="th"', 'class="th" style="fill:red"', 1))))

    def test_text_needs_class_and_12_or_14(self):
        self.assertIn("text-class", errors(wrap(GOOD_BODY + '<text x="300" y="100">Loose</text>')))
        bad = wrap(GOOD_BODY).replace(".ts{font-size:12px", ".ts{font-size:13px")
        self.assertIn("text-size", errors(bad.replace('class="th" x="120" y="165"', 'class="ts" x="120" y="165"')))

    def test_text_must_fit_its_box(self):
        long_label = GOOD_BODY.replace("Make the files", "Make the files and then check them twice")
        self.assertIn("text-fit", errors(wrap(long_label)))

    def test_text_overlap(self):
        two = GOOD_BODY + '<text class="ts" x="300" y="100">First label</text><text class="ts" x="310" y="104">Second label</text>'
        self.assertIn("text-overlap", errors(wrap(two)))

    def test_line_crossing_text(self):
        crossed = GOOD_BODY + '<text class="ts" x="300" y="100">Free label</text><line class="leader" x1="290" y1="96" x2="420" y2="96"/>'
        self.assertIn("text-crossed", errors(wrap(crossed)))

    def test_box_edge_crossing_text(self):
        edge = GOOD_BODY + '<g class="c-gray"><rect class="shape" x="300" y="90" width="60" height="30"/></g><text class="ts" x="345" y="108">Crossed</text>'
        self.assertIn("text-crossed", errors(wrap(edge)))

    def test_connector_crossing_a_box(self):
        cross = GOOD_BODY + '<path class="conn" d="M20 60H300" marker-end="url(#arrow)"/>'
        self.assertIn("connector-cross", errors(wrap(cross)))

    def test_connector_must_be_unfilled(self):
        bad = wrap(GOOD_BODY).replace(".conn{fill:none;", ".conn{")
        self.assertIn("connector-fill", errors(bad))

    def test_ramp_limit_and_legend(self):
        many = GOOD_BODY + "".join(
            f'<g class="c-{r}"><rect class="shape" x="{300 + i * 20}" y="40" width="10" height="10"/></g>'
            for i, r in enumerate(("amber", "coral", "blue")))
        got = errors(wrap(many, ramps=("teal", "gray", "amber", "coral", "blue")))
        self.assertIn("ramp-count", got)
        self.assertIn("legend", got)

    def test_legend_must_be_one_line(self):
        two_ramps = GOOD_BODY.replace("c-gray", "c-amber")
        legend = ('<g class="legend"><text class="ts" x="300" y="100">One</text>'
                  '<text class="ts" x="400" y="130">Two</text></g>')
        self.assertIn("legend", errors(wrap(two_ramps + legend, ramps=("teal", "amber"))))

    def test_full_canvas_background_refused(self):
        bg = '<rect class="shape" x="0" y="0" width="680" height="204"/>' + GOOD_BODY
        self.assertIn("dark-mode", errors(wrap(bg)))

    def test_missing_dark_block(self):
        light_only = wrap(GOOD_BODY).replace("@media (prefers-color-scheme: dark){", "@media print{")
        self.assertIn("dark-mode", errors(light_only))

    def test_low_contrast(self):
        bad = wrap(GOOD_BODY).replace(".c-teal .th{fill:#04342C}", ".c-teal .th{fill:#9FE1CB}")
        self.assertIn("contrast", errors(bad))

    def test_unsupported_transform(self):
        self.assertIn("transform", errors(wrap(GOOD_BODY.replace("<g class=\"c-teal\">", '<g class="c-teal" transform="rotate(5)">', 1))))

    def test_out_of_bounds(self):
        self.assertIn("bounds", errors(wrap(GOOD_BODY + '<g class="c-gray"><rect class="shape" x="650" y="40" width="60" height="20"/></g>')))

    def test_missing_title(self):
        self.assertIn("a11y", errors(wrap(GOOD_BODY).replace("<title>Test picture</title>", "")))

    def test_title_case_is_only_a_warning(self):
        rep, _ = svg_check.check(wrap(GOOD_BODY.replace("Make the files", "Make The Files Now")).encode())
        self.assertTrue(any(w["rule"] == "sentence-case" for w in rep.warnings))
        self.assertEqual([e for e in rep.errors if e["rule"] == "sentence-case"], [])

    def test_ramp_palette_contrast_both_modes(self):
        for name, (lf, _ls, lt, lsub, df, _ds, dt, dsub) in kit.RAMPS.items():
            for fg, bg in ((lt, lf), (lsub, lf), (dt, df), (dsub, df)):
                with self.subTest(ramp=name, fg=fg, bg=bg):
                    self.assertGreaterEqual(svg_check.contrast(svg_check.hex_rgb(fg), svg_check.hex_rgb(bg)), 4.5)


class Cli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_cli(self, script, *args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], cwd=self.dir,
                              capture_output=True, text=True)

    def test_exit_codes(self):
        with open(os.path.join(self.dir, "ok.svg"), "w") as fh:
            fh.write(wrap(GOOD_BODY))
        with open(os.path.join(self.dir, "bad.svg"), "w") as fh:
            fh.write(wrap(GOOD_BODY + "<script>1</script>"))
        self.assertEqual(self.run_cli("svg_check.py", "ok.svg").returncode, 0)
        r = self.run_cli("svg_check.py", "bad.svg", "--json", "out.json")
        self.assertEqual(r.returncode, 1)
        with open(os.path.join(self.dir, "out.json")) as fh:
            self.assertFalse(json.load(fh)["ok"])
        self.assertEqual(self.run_cli("svg_check.py", "../outside.svg").returncode, 2)
        self.assertEqual(self.run_cli("svg_check.py", "missing.svg").returncode, 2)
        self.assertEqual(self.run_cli("svg_check.py").returncode, 2)

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert not installed")
    def test_png_preview(self):
        with open(os.path.join(self.dir, "ok.svg"), "w") as fh:
            fh.write(wrap(GOOD_BODY))
        r = self.run_cli("svg_check.py", "ok.svg", "--png", "ok.png")
        self.assertEqual(r.returncode, 0)
        with open(os.path.join(self.dir, "ok.png"), "rb") as fh:
            self.assertEqual(fh.read(4), b"\x89PNG")

    def test_symlink_refused(self):
        os.symlink(os.path.join(EXAMPLES, "icon.svg"), os.path.join(self.dir, "link.svg"))
        self.assertEqual(self.run_cli("svg_check.py", "link.svg").returncode, 2)


class Maker(unittest.TestCase):
    def spec(self, name):
        with open(os.path.join(EXAMPLES, name + ".spec.json")) as fh:
            return json.load(fh)

    def test_goldens_are_reproducible(self):
        for kind in ("flowchart", "chart"):
            with self.subTest(kind=kind):
                svg, _meta = svg_make.build(self.spec(kind))
                with open(os.path.join(EXAMPLES, kind + ".svg"), encoding="utf-8") as fh:
                    self.assertEqual(svg, fh.read())

    def test_generated_output_passes_the_checker(self):
        for kind in ("flowchart", "chart"):
            svg, _ = svg_make.build(self.spec(kind))
            self.assertEqual(errors(svg), [], kind)

    def test_cycle_refused(self):
        s = self.spec("flowchart")
        s["edges"].append({"from": "publish", "to": "order"})
        with self.assertRaises(svg_make.SpecError):
            svg_make.build(s)

    def test_layer_skip_refused(self):
        s = self.spec("flowchart")
        s["edges"].append({"from": "order", "to": "check"})
        with self.assertRaises(svg_make.SpecError):
            svg_make.build(s)

    def test_bad_ramp_and_kind_refused(self):
        s = self.spec("chart")
        s["series"][0]["ramp"] = "purple"
        with self.assertRaises(svg_make.SpecError):
            svg_make.build(s)
        with self.assertRaises(svg_make.SpecError):
            svg_make.build({"kind": "icon", "title": "x", "desc": "y"})

    def test_bad_values_refused(self):
        s = self.spec("chart")
        s["series"][0]["value"] = -1
        with self.assertRaises(svg_make.SpecError):
            svg_make.build(s)
        s["series"][0]["value"] = True
        with self.assertRaises(svg_make.SpecError):
            svg_make.build(s)

    def test_markup_in_text_is_escaped(self):
        s = self.spec("flowchart")
        s["nodes"][0]["label"] = "<script>x</script> & co"
        svg, _ = svg_make.build(s)
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)
        self.assertEqual(errors(svg), [])

    def test_wide_row_refused(self):
        nodes = [{"id": "root", "label": "Start"}] + [{"id": f"n{i}", "label": "A fairly long step name"} for i in range(5)]
        edges = [{"from": "root", "to": f"n{i}"} for i in range(5)]
        with self.assertRaises(svg_make.SpecError):
            svg_make.build({"kind": "flowchart", "title": "t", "desc": "d", "nodes": nodes, "edges": edges})

    def test_box_width_grows_with_longest_label(self):
        short = kit.box_width([("Go", "th")], minimum=0)
        longer = kit.box_width([("Go", "th"), ("A much longer label here", "th")], minimum=0)
        self.assertGreater(longer, short)


if __name__ == "__main__":
    unittest.main(verbosity=2)
