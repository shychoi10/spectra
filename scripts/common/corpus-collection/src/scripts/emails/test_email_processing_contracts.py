"""Synthetic email processing checks; every input and output stays in a temporary directory."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


quotes = load("fixture_quotes", "06_strip_quotes.py")
threads = load("fixture_threads", "08_build_threads.py")
links = load("fixture_links", "09_link_thread_attachments.py")
attachments = load("fixture_attachments", "07_download_attachments.py")
details = load("fixture_details", "03_crawl_message_detail.py")


class EmailProcessingContracts(unittest.TestCase):
    def test_completed_body_absence_is_reused_and_real_failures_are_retried(self):
        raw = self.raw
        messages = raw / 'messages/A'
        messages.mkdir(parents=True)
        record = dict(msg_id='m1', archive_code='A', detail_url='https://synthetic.invalid/detail')
        (raw / 'message_index.jsonl').write_text(json.dumps(record) + '\n')
        saved = messages / 'm1.json'
        for status, retry_count in (('ok', 0), ('no_body_url', 0), ('body_failed', 1),
                                    ('detail_failed', 1), ('recovered_from_quote', 1), ([], 1)):
            with self.subTest(status=status):
                saved.write_text(json.dumps(dict(fetch_status=status)))
                with patch.object(details, 'data_raw_path', return_value=raw), \
                        patch.object(details, 'log_path', return_value=self.root / 'logs'), \
                        patch.object(details, 'process_message', return_value='ok') as process, \
                        redirect_stdout(io.StringIO()):
                    self.assertEqual(details.crawl_details_for_wg('RAN1', workers=1, retry_failed=True), 0)
                self.assertEqual(process.call_count, retry_count)
        saved.unlink()
        parsed = {key: None for key in ('subject', 'sender_raw', 'date_str', 'to_raw',
                                        'cc_raw', 'reply_to_raw', 'content_type')}
        parsed.update(parts=[], iframe_src=None)
        with patch.object(details, 'data_raw_path', return_value=raw), \
                patch.object(details, 'log_path', return_value=self.root / 'logs'), \
                patch.object(details, 'fetch_with_rate_limit', return_value=(b'fixture', 'utf-8')), \
                patch.object(details, 'parse_detail_page', return_value=parsed), redirect_stdout(io.StringIO()):
            self.assertEqual(details.crawl_details_for_wg('RAN1', workers=1, retry_failed=True), 0)
        self.assertEqual(json.loads(saved.read_text())['fetch_status'], 'no_body_url')
        self.assertFalse((self.root / 'logs/failed_messages.jsonl').exists())

    def test_retry_shell_counts_share_completed_and_unknown_status_contract(self):
        source = Path(__file__).with_name('retry_until_done.sh').read_text()
        code = source.split("<<'PYCOUNT'\n", 1)[1].split('\nPYCOUNT', 1)[0]
        collection = self.root / 'scripts/common/corpus-collection'
        collection.mkdir(parents=True)
        body = collection / 'data/data_raw/emails/tsg_ran'
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            (body / wg / 'messages').mkdir(parents=True)
        folder = body / 'RAN1/messages'
        helper = Path(details.__file__).resolve().parents[6] / 'scripts/common/common'
        shared = collection.parent / 'common'
        shared.mkdir()
        (shared / 'email_fetch_status.py').symlink_to(helper / 'email_fetch_status.py')
        environment = {**os.environ, 'PYTHONPATH': '', 'PYTHONDONTWRITEBYTECODE': '1'}
        block_network = ("import socket\n"
            "def denied(*args, **kwargs): raise AssertionError('network disabled')\n"
            "socket.socket.connect = denied\nsocket.create_connection = denied\n")
        for statuses, expected in ((['ok', 'no_body_url'], 0),
                (['body_failed', 'detail_failed', 'recovered_from_quote', []], 4)):
            for path in folder.iterdir():
                path.unlink()
            for index, status in enumerate(statuses):
                (folder / f'{index}.json').write_text(json.dumps(dict(fetch_status=status)))
            result = subprocess.run([sys.executable, '-B', '-c', block_network + code],
                cwd=collection, env=environment, text=True, capture_output=True, check=True, timeout=10)
            self.assertEqual(int(result.stdout), expected)
        (folder / 'broken.json').write_text('{')
        result = subprocess.run([sys.executable, '-B', '-c', block_network + code],
            cwd=collection, env=environment, text=True, capture_output=True, check=True, timeout=10)
        self.assertEqual(int(result.stdout), 5)

    def test_attachment_mime_suffix_survives_header_cleanup(self):
        from urllib.parse import parse_qs, urlparse
        for mime in ("image/svg+xml", "application/example+zip"):
            url = "https://synthetic.invalid/?A3=x&L=list&T=" + mime + ";name=leaked&N=fixture"
            cleaned = attachments.clean_attachment_url(url)
            self.assertEqual(parse_qs(urlparse(cleaned).query),
                             {"A3": ["x"], "L": ["list"], "T": [mime], "N": ["fixture"]})

    def test_declared_body_charset_handles_case_and_percent_encoding(self):
        record = {**self.message, "detail_url": "https://synthetic.invalid/detail"}
        parsed = {key: None for key in ("subject", "sender_raw", "date_str", "to_raw", "cc_raw", "reply_to_raw", "content_type")}
        parsed.update(parts=[{"mime_type": "text/plain", "url": "https://synthetic.invalid/?T=text/plain;CHARSET%3Dgb18030"}], iframe_src=None)
        with patch.object(details, "fetch_with_rate_limit", side_effect=[(b"fixture", "utf-8"), (b"fixture", "utf-8")]), \
                patch.object(details, "parse_detail_page", return_value=parsed), \
                patch.object(details, "decode_body", return_value="fixture") as decode:
            self.assertEqual(details.process_message(record, self.root / "messages"), "ok")
            decode.assert_called_once_with(b"fixture", "gb18030")

    def test_html_body_preserves_table_boundaries_and_inline_text(self):
        html = (b"<body>Before <b>bold</b><table><tr><th>Rate</th><th>Value</th></tr>"
                b"<tr><td>10</td><td>20</td></tr></table>After</body>")
        self.assertEqual(details.decode_body(html, "utf-8"),
                         "Before bold\n\nRate\tValue\n10\t20\nAfter")
        self.assertEqual(details.decode_body(
            b"<body><pre>kept\tvalue\nline</pre><table><tr><td>ignored</td></tr></table></body>",
            "utf-8"), "kept\tvalue\nline")
        self.assertEqual(details.decode_body(b"<body>one <b>two</b> three</body>", "utf-8"),
                         "one two three")
        self.assertEqual(details.decode_body(b"<body></body>", "utf-8"), "")
        self.assertIsNone(details.decode_body(None, "utf-8"))

    def test_html_table_body_is_saved_and_plain_part_stays_preferred(self):
        record = {**self.message, "detail_url": "https://synthetic.invalid/detail"}
        parsed = {key: None for key in ("subject", "sender_raw", "date_str", "to_raw",
                                        "cc_raw", "reply_to_raw", "content_type")}
        html_url, plain_url = "https://synthetic.invalid/html", "https://synthetic.invalid/plain"
        parsed.update(parts=[{"mime_type": "text/html", "url": html_url}], iframe_src=None)
        html = b"<body><table><tr><td>10</td><td>20</td></tr><tr><td>30</td><td>40</td></tr></table></body>"
        with patch.object(details, "fetch_with_rate_limit", side_effect=[(b"detail", "utf-8"),
                (html, "utf-8")]) as fetch, patch.object(details, "parse_detail_page", return_value=parsed):
            self.assertEqual(details.process_message(record, self.root / "messages"), "ok")
            self.assertEqual(fetch.call_args.args, (html_url,))
        saved = json.loads((self.root / "messages/2601A/m1.json").read_text())
        self.assertEqual(saved["body_plain"], "\n\n10\t20\n30\t40\n")
        self.assertEqual((saved["msg_id"], saved["archive_code"], saved["body_type"]),
                         ("m1", "2601A", "text/html"))
        parsed["parts"].append({"mime_type": "text/plain", "url": plain_url})
        with patch.object(details, "fetch_with_rate_limit", side_effect=[(b"detail", "utf-8"),
                (b"<pre>plain priority</pre>", "utf-8")]) as fetch, \
                patch.object(details, "parse_detail_page", return_value=parsed):
            self.assertEqual(details.process_message(record, self.root / "messages"), "ok")
            self.assertEqual(fetch.call_args.args, (plain_url,))
        saved = json.loads((self.root / "messages/2601A/m1.json").read_text())
        self.assertEqual((saved["body_plain"], saved["body_type"]), ("plain priority", "text/plain"))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.raw = self.root / "raw"
        self.processed = self.root / "processed"
        self.raw.mkdir()
        self.processed.mkdir()
        self.message = {"archive_code": "2601A", "msg_id": "m1", "body_original": "fixture"}

    def test_quote_verification_propagates_missing_output_and_detected_issues(self):
        self.assertEqual(quotes._verify_results("RAN1", self.raw, self.processed), 1)
        (self.processed / "m.json").write_text(json.dumps({"body_original": "long", "body_plain": "x"}))
        self.assertEqual(quotes._verify_results("RAN1", self.raw, self.processed), 1)
        (self.raw / "messages").mkdir()
        with patch.object(quotes, "data_raw_path", return_value=self.raw), \
                patch.object(quotes, "data_processed_path", return_value=self.processed), \
                patch.object(quotes, "log_path", return_value=self.root / "logs"), \
                patch.object(quotes, "_verify_results", return_value=1) as verify:
            self.assertEqual(quotes.process_wg("RAN1", verify=True), 1)
            verify.assert_called_once()
        self.assertFalse((self.root / "logs").exists())

    def test_thread_verification_checks_identity_multiplicity_and_missing_output(self):
        (self.processed / "m.json").write_text(json.dumps(self.message))
        output = self.root / "threads"
        with patch.object(threads, "data_raw_path", return_value=self.raw), redirect_stdout(io.StringIO()):
            self.assertEqual(threads._verify_threads("RAN1", self.processed, output), 1)
            output.mkdir()
            # Keep one raw identity so the same selection rule applies.
            (self.raw / "messages").mkdir()
            (self.raw / "messages/m.json").write_text(json.dumps(self.message))
            target = output / "t.json"
            for messages, expected in (([self.message], 0), ([self.message, self.message], 1),
                                       ([{**self.message, "msg_id": "other"}], 1), ([], 1)):
                target.write_text(json.dumps({"messages": messages}))
                self.assertEqual(threads._verify_threads("RAN1", self.processed, output), expected)

    def test_empty_thread_selection_preserves_previous_generation_and_inputs(self):
        proc = self.processed / "messages"
        proc.mkdir()
        message = {**self.message, "subject": "Synthetic thread", "date_str": "1 Jan 2026 00:00:00 +0000"}
        (proc / "m.json").write_text(json.dumps(message))
        raw = self.raw / "messages"
        raw.mkdir()
        output = self.processed / "threads"
        output.mkdir()
        previous = output / "previous.json"
        previous.write_text(json.dumps({"messages": [message]}))
        logs = self.root / "logs"
        logs.mkdir()
        (logs / "08_build_threads.json").write_bytes(b"previous statistics")
        for original in (None, {**message, "msg_id": "foreign"}):
            with self.subTest(original=original):
                if original is not None:
                    (raw / "raw.json").write_text(json.dumps(original))
                before = {p.relative_to(self.root): p.read_bytes()
                          for p in self.root.rglob("*") if p.is_file()}
                with patch.object(threads, "data_raw_path", return_value=self.raw), \
                        patch.object(threads, "data_processed_path", return_value=self.processed), \
                        patch.object(threads, "log_path", return_value=logs), redirect_stdout(io.StringIO()):
                    self.assertEqual(threads.build_threads_for_wg("RAN1"), 1)
                self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                         for p in self.root.rglob("*") if p.is_file()})
        previous.unlink()
        with patch.object(threads, "data_raw_path", return_value=self.raw), redirect_stdout(io.StringIO()):
            self.assertEqual(threads._verify_threads("RAN1", proc, output), 1)

    def test_nonempty_thread_selection_keeps_raw_absence_and_partial_selection(self):
        for selection in ("raw_absent", "one_selected"):
            with self.subTest(selection=selection):
                root = self.root / selection
                proc, raw = root / "processed/messages", root / "raw/messages"
                proc.mkdir(parents=True)
                records = [{**self.message, "msg_id": str(i), "subject": "Synthetic thread",
                            "date_str": "1 Jan 2026 00:00:00 +0000"} for i in range(2)]
                for record in records:
                    (proc / f"{record['msg_id']}.json").write_text(json.dumps(record))
                if selection == "one_selected":
                    raw.mkdir(parents=True)
                    (raw / "1.json").write_text(json.dumps(records[1]))
                inputs = {p: p.read_bytes() for base in (proc, raw) for p in base.glob("*.json")}
                with patch.object(threads, "data_raw_path", return_value=raw.parent), \
                        patch.object(threads, "data_processed_path", return_value=proc.parent), \
                        patch.object(threads, "log_path", return_value=root / "logs"), redirect_stdout(io.StringIO()):
                    self.assertEqual(threads.build_threads_for_wg("RAN1"), 0)
                    self.assertEqual(threads.build_threads_for_wg("RAN1", verify=True), 0)
                output = list((proc.parent / "threads").glob("*.json"))
                self.assertEqual(len(output), 1)
                actual = json.loads(output[0].read_text())["messages"]
                self.assertEqual({row["msg_id"] for row in actual},
                                 {"0", "1"} if selection == "raw_absent" else {"1"})
                self.assertEqual(inputs, {p: p.read_bytes() for p in inputs})

    def make_thread_attachment(self):
        thread_dir = self.processed / "threads"
        thread_dir.mkdir()
        (thread_dir / "t.json").write_text(json.dumps({"messages": [self.message]}))
        attachment = self.raw / "attachments/2601A/m1"
        attachment.mkdir(parents=True)
        (attachment / "evidence.pdf").write_bytes(b"fixture")
        return thread_dir

    def patches(self):
        return (patch.object(links, "data_raw_path", return_value=self.raw),
                patch.object(links, "data_processed_path", return_value=self.processed),
                patch.object(links, "log_path", return_value=self.root / "logs"))

    def test_link_resume_reports_existing_attachments(self):
        self.make_thread_attachment()
        p1, p2, p3 = self.patches()
        with p1, p2, p3, redirect_stdout(io.StringIO()):
            for created in (1, 0):
                self.assertEqual(links.process_wg("RAN1"), 0)
                stats = json.loads((self.root / "logs/09_link_attachments.json").read_text())
                self.assertEqual((stats["total_links"], stats["threads_with_attachments"], stats["links_created"]),
                                 (1, 1, created))

    def test_thread_destination_symlink_cannot_write_outside_tree(self):
        thread_dir = self.make_thread_attachment()
        outside = self.root / "outside"
        outside.mkdir()
        (thread_dir / "t").symlink_to(outside, target_is_directory=True)
        p1, p2, p3 = self.patches()
        with p1, p2, p3, redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            links.process_wg("RAN1")
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
