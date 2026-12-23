"""Fixture tests for scripts/scan_privacy.py. Standard library only.

Run from the repository root:

    python -I -B -m unittest discover -s skills/privacy-audit/tests -v

(-B keeps Python from writing __pycache__ folders into the skill.)

Each test writes a small project into a temporary folder, runs the scanner on it with --json and
checks the findings, the incomplete list and the exit code.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCANNER = Path(__file__).resolve().parent.parent / "scripts" / "scan_privacy.py"
SECRETS = ("alice", "s3cr", "bob", "hunter2", "token=", "sig=")


def run(files: dict[str, str], *args: str) -> tuple[int, dict, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, body in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-I", str(SCANNER), str(root), "--json", *args],
                              capture_output=True, text=True, encoding="utf-8")
        text_proc = subprocess.run([sys.executable, "-I", str(SCANNER), str(root), *args],
                                   capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, json.loads(proc.stdout), text_proc.stdout


def details(report: dict, category: str) -> list[str]:
    return [f["detail"] for f in report["findings"] if f["category"] == category]


class NoSecretsInOutput(unittest.TestCase):
    """Review round 3: credentials and query tokens must never reach either report format."""

    def assert_no_secrets(self, report: dict, text: str) -> None:
        blob = json.dumps(report) + text
        for s in SECRETS:
            self.assertNotIn(s, blob)

    def test_css_url_with_paren_in_userinfo(self):
        code, report, text = run({"a.css": 'body { background: url("https://alice:s3cr)et@cdn.example.com/x.png"); }'})
        self.assertEqual(details(report, "fetch"), ["css url() -> cdn.example.com"])
        self.assert_no_secrets(report, text)
        self.assertEqual(code, 1)

    def test_userinfo_over_the_limit_is_incomplete(self):
        code, report, text = run({"a.css": 'a { background: url("https://alice' + "x" * 3000 + '@cdn.example.com/"); }'})
        self.assertEqual(details(report, "fetch"), [])
        self.assertEqual(len(report["incomplete"]), 1)
        self.assert_no_secrets(report, text)
        self.assertEqual(code, 2)

    def test_css_escaped_paren_in_unquoted_url(self):
        # In CSS "\\)" is an escaped ")", so the browser's host is cdn.example.com.
        _, report, text = run({"a.css": r"a { background: url(https://alice:s3cr\)et@cdn.example.com/x.png); }"})
        self.assertEqual(details(report, "fetch"), ["css url() -> cdn.example.com"])
        self.assert_no_secrets(report, text)

    def test_unreadable_host_is_incomplete_not_echoed(self):
        code, report, text = run({"a.css": 'a { background: url("https://alice:s3cr:et/x.png"); }'})
        self.assertEqual(details(report, "fetch"), [])
        self.assertEqual(len(report["incomplete"]), 1)
        self.assert_no_secrets(report, text)
        self.assertEqual(code, 2)

    def test_whitespace_in_userinfo(self):
        _, report, text = run({"a.js": 'fetch("https://alice s3cr@cdn.example.com/x");',
                               "p.html": '<img src="https://bob hunter2@img.example.com/a.png">'})
        self.assertEqual(sorted(details(report, "fetch")), ["html img src -> img.example.com", "js request -> cdn.example.com"])
        self.assert_no_secrets(report, text)

    def test_comma_in_srcset_userinfo(self):
        _, report, text = run({"p.html": '<img srcset="a.png 1x, https://alice,s3cr@img.example.com/b.png 2x">'})
        self.assertEqual(details(report, "fetch"), ["html img srcset -> img.example.com"])
        self.assert_no_secrets(report, text)

    def test_nbsp_in_srcset_userinfo(self):
        # HTMLParser decodes &nbsp; to U+00A0; srcset splits only on ASCII whitespace, so the URL is whole.
        _, report, text = run({"p.html": '<img srcset="https://alice&nbsp;s3cr@img.example.com/x.png 2x">'})
        self.assertEqual(details(report, "fetch"), ["html img srcset -> img.example.com"])
        self.assert_no_secrets(report, text)

    def test_nbsp_in_unquoted_css_url_userinfo(self):
        _, report, text = run({"a.css": "a { background: url(https://alice s3cr@cdn.example.com/x.png); }"})
        self.assertEqual(details(report, "fetch"), ["css url() -> cdn.example.com"])
        self.assert_no_secrets(report, text)

    def test_space_in_unquoted_css_url_is_a_bad_url(self):
        # CSS makes this a bad URL that the browser never loads, so "alice" must not be read as the host.
        code, report, text = run({"a.css": "a { background: url(https://alice s3cr@cdn.example.com/x.png); }"})
        self.assertEqual((code, report["findings"], report["incomplete"]), (0, [], []))
        self.assert_no_secrets(report, text)

    def test_js_literal_joined_to_a_literal(self):
        _, report, text = run({"a.js": 'axios.get("https://alice-s3cr" + "@api.example.com/v1");\n'
                                       'fetch("https://api.example.org" + \'/v1?token=abc\');'})
        self.assertEqual(sorted(details(report, "fetch")), ["js request -> api.example.com", "js request -> api.example.org"])
        self.assert_no_secrets(report, text)

    def test_js_literal_joined_to_a_variable(self):
        _, report, text = run({"a.js": 'fetch("https://alice:" + token + "@api.example.com");\n'
                                       'axios.get("https://bob-s3cr" + rest);'})
        self.assertEqual(details(report, "fetch"), ["js request -> host built at run time; check where it points"])
        self.assert_no_secrets(report, text)

    def test_js_literal_with_path_joined_to_a_variable_keeps_its_host(self):
        _, report, _ = run({"a.js": 'fetch("https://api.example.com/v1/" + id);'})
        self.assertEqual(details(report, "fetch"), ["js request -> api.example.com"])

    def test_escapes_in_js_and_css_literals(self):
        _, report, text = run({"a.js": r'fetch("https://alice\x40cdn.example.com/x"); fetch("\u002f\u002fapi.example.org/y");',
                               "a.css": r'a { background: url("https\3a //bob\40 img.example.net/x.png"); }'})
        self.assertEqual(sorted(details(report, "fetch")),
                         ["css url() -> img.example.net", "js request -> api.example.org", "js request -> cdn.example.com"])
        self.assert_no_secrets(report, text)

    def test_query_token_and_path_are_dropped(self):
        _, report, text = run({"a.js": 'fetch("https://api.example.com/v1/x?token=abc&sig=def");'})
        self.assertIn("js request -> api.example.com", details(report, "fetch"))
        self.assert_no_secrets(report, text)

    def test_markup_userinfo(self):
        _, report, text = run({"index.html": '<html><head><meta http-equiv="Content-Security-Policy" content="default-src \'self\'">'
                                             '<script src="https://bob:hunter2@cdn.example.com/a.js"></script></head></html>'})
        self.assertEqual(details(report, "fetch"), ["html script src -> cdn.example.com"])
        self.assert_no_secrets(report, text)

    def test_network_code_reports_a_label_not_the_line(self):
        code, report, text = run({"a.py": "from urllib import parse  # see https://bob:hunter2@api.example.com/request\n"})
        self.assertEqual(details(report, "network code"), [])  # urllib.parse is not network code
        self.assert_no_secrets(report, text)
        self.assertEqual(code, 0)

    def test_urllib_request_import_forms(self):
        _, report, text = run({"a.py": "from urllib import parse, request  # token=abc\nimport urllib.request\n"})
        self.assertEqual(sorted(details(report, "network code")), ["urllib.request"])
        self.assert_no_secrets(report, text)

    def test_templated_host_is_flagged_without_text(self):
        _, report, _ = run({"a.js": "fetch(`https://${host}/x`);"})
        self.assertIn("js request -> host built at run time; check where it points", details(report, "fetch"))


class Detection(unittest.TestCase):
    """Behaviour from earlier review rounds."""

    def test_clean_project_exits_zero(self):
        code, report, _ = run({"main.py": "print('offline')\n"})
        self.assertEqual((code, report["findings"], report["incomplete"]), (0, [], []))

    def test_protocol_relative_and_backslash_urls(self):
        _, report, _ = run({"a.css": '@font-face { src: url("//fonts.example.net/f.woff2"); }',
                            "b.js": 'fetch("https:\\\\\\\\evil.example.org\\\\x");'})
        self.assertIn("css url() -> fonts.example.net", details(report, "fetch"))
        self.assertIn("js request -> evil.example.org", details(report, "fetch"))

    def test_srcset_after_local_src(self):
        _, report, _ = run({"p.html": '<img src=local.png srcset = "a.png 1x, https://img.example.com/b.png 2x">'})
        self.assertIn("html img srcset -> img.example.com", details(report, "fetch"))

    def test_allow_and_own_hosts(self):
        code, report, _ = run({"a.css": 'a { background: url("https://cdn.example.com/x.png"); }'}, "--allow", "example.com")
        self.assertEqual((code, report["findings"]), (0, []))

    def test_node_https_imports(self):
        _, report, _ = run({"a.mjs": "import https from 'node:https';\n", "b.cjs": "const h = require('https');\n"})
        self.assertEqual(sorted(details(report, "network code")), ["https", "node:https"])

    def test_fetch_with_variable_destination(self):
        _, report, _ = run({"a.js": "fetch(endpoint); new WebSocket(url);"})
        self.assertEqual(sorted(details(report, "network code")), ["WebSocket", "fetch"])

    def test_qualified_and_spaced_fetch(self):
        _, report, _ = run({"a.js": "window.fetch(a); globalThis.fetch (b); navigator.sendBeacon (c, d);"})
        self.assertEqual(sorted(details(report, "network code")), ["fetch", "sendBeacon"])
        _, report, _ = run({"b.js": "client.fetch(a); cache.prefetch(b);"})
        self.assertEqual(details(report, "network code"), [])

    def test_first_duplicate_attribute_wins(self):
        _, report, _ = run({"p.html": '<script src="https://cdn.example.com/a.js" src="local.js"></script>'})
        self.assertEqual(details(report, "fetch"), ["html script src -> cdn.example.com"])

    def test_link_with_a_fetching_rel_among_others(self):
        _, report, _ = run({"p.html": '<link rel="preload alternate" href="https://cdn.example.com/f.woff2">'
                                      '<link rel="alternate" href="https://feeds.example.com/rss">'})
        self.assertEqual(details(report, "fetch"), ["html link -> cdn.example.com"])

    def test_symlink_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, outside = Path(tmp) / "site", Path(tmp) / "outside.js"
            root.mkdir()
            outside.write_text('fetch("https://api.example.com/x");', encoding="utf-8")
            try:
                (root / "linked.js").symlink_to(outside)
            except OSError:
                self.skipTest("creating symbolic links is not allowed here")
            proc = subprocess.run([sys.executable, "-I", str(SCANNER), str(root), "--json"],
                                  capture_output=True, text=True, encoding="utf-8")
        report = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, report["findings"]), (2, []))
        self.assertEqual([i["path"] for i in report["incomplete"]], ["linked.js"])

    def test_named_pipe_is_incomplete_not_read(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("named pipes need a POSIX system")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.mkfifo(root / "pipe.js")  # nothing ever writes to it: reading it would block forever
            (root / "a.js").write_text('fetch("https://api.example.com/x");', encoding="utf-8")
            proc = subprocess.run([sys.executable, "-I", str(SCANNER), str(root), "--json"],
                                  capture_output=True, text=True, encoding="utf-8", timeout=30)
        report = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(details(report, "fetch"), ["js request -> api.example.com"])
        self.assertEqual([i["path"] for i in report["incomplete"]], ["pipe.js"])

    def test_php_cookie(self):
        _, report, _ = run({"index.php": "<?php setcookie('a', 'b'); ?>"})
        self.assertTrue(details(report, "cookie"))

    def test_android_debug_manifest(self):
        _, report, _ = run({"android/app/src/debug/AndroidManifest.xml": '<uses-permission android:name="android.permission.INTERNET"/>',
                            "android/app/src/main/AndroidManifest.xml": "<manifest/>"})
        self.assertEqual(details(report, "permission"),
                         ["android.permission.INTERNET  (debug/profile build only, not in release)"])

    def test_csp_in_a_comment_does_not_count(self):
        _, report, _ = run({"index.html": "<html><!-- Content-Security-Policy --></html>"})
        self.assertEqual(details(report, "header"), ["HTML page without a Content-Security-Policy meta tag"])

    def test_build_output_scans_build_folders(self):
        files = {"build/app.js": 'fetch("https://api.example.com/x");'}
        self.assertEqual(run(files)[0], 0)
        self.assertEqual(run(files, "--build-output")[0], 1)

    def test_build_folder_names_in_source_are_scanned(self):
        # Rust src/bin, a Node CLI's bin/ and Android's release source set are source, not build output.
        _, report, _ = run({"src/bin/tool.rs": "fn main() { reqwest::get(u); }",
                            "bin/cli.js": "const h = require('https');",
                            "app/src/release/AndroidManifest.xml": '<uses-permission android:name="android.permission.INTERNET"/>'})
        self.assertEqual(sorted(details(report, "network code")), ["https", "reqwest"])
        self.assertEqual(details(report, "permission"), ["android.permission.INTERNET"])
        self.assertEqual(report["skipped"], [])

    def test_known_build_output_is_skipped_and_listed(self):
        code, report, text = run({"App/App.csproj": "<Project/>", "App/bin/Debug/a.js": 'fetch("https://api.example.com/x");',
                                  "Cargo.toml": "[package]", "target/debug/a.js": 'fetch("https://api.example.com/x");',
                                  "tests/t.js": 'fetch("https://api.example.com/x");'})
        self.assertEqual((code, report["findings"]), (0, []))
        self.assertEqual([i["path"].replace("\\", "/") for i in report["skipped"]], ["App/bin", "target", "tests"])
        self.assertIn("skipped folders (3)", text)

    def test_oversized_file_is_incomplete(self):
        code, report, _ = run({"big.js": "x" * 2_000_000}, "--max-mb", "1")
        self.assertEqual((code, len(report["incomplete"])), (2, 1))

    def test_missing_target(self):
        proc = subprocess.run([sys.executable, "-I", str(SCANNER), "does-not-exist-xyz"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
