import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import hostlookup
from hostlookup import LookupFailed, lookup_host, parse_hosts_text, reverse_lookup, service_name

HOSTS_SAMPLE = """# comment line
127.0.0.1 localhost
::1 localhost ip6-localhost
10.0.0.5 mybox mybox.local  # work laptop
192.168.1.1 router
not-an-ip ignored-name
10.0.0.6 mybox
"""


class TestHostlookup(unittest.TestCase):
    def test_parse_hosts_text(self):
        mapping = parse_hosts_text(HOSTS_SAMPLE)
        self.assertEqual(mapping["localhost"], ["127.0.0.1", "::1"])
        self.assertEqual(mapping["mybox.local"], ["10.0.0.5"])
        self.assertEqual(mapping["mybox"], ["10.0.0.5", "10.0.0.6"])
        self.assertEqual(mapping["router"], ["192.168.1.1"])
        self.assertNotIn("ignored-name", mapping)

    def test_lookup_from_custom_hosts(self):
        hosts = parse_hosts_text(HOSTS_SAMPLE)
        result = lookup_host("MYBOX.", hosts=hosts)
        self.assertEqual(result.source, "hosts")
        self.assertEqual(result.addresses, ["10.0.0.5", "10.0.0.6"])

    def test_lookup_localhost_real(self):
        result = lookup_host("localhost")
        self.assertIn("127.0.0.1", result.addresses)

    def test_lookup_failure_is_typed(self):
        with self.assertRaises(LookupFailed):
            lookup_host("no-such-host.invalid", hosts={})

    def test_reverse_localhost(self):
        result = reverse_lookup("127.0.0.1")
        # canonical name varies by machine (localhost or the hostname)
        self.assertTrue(result.canonical)
        self.assertIn("127.0.0.1", result.addresses)

    def test_reverse_rejects_non_ip(self):
        with self.assertRaises(LookupFailed):
            reverse_lookup("not-an-ip")

    def test_service_name(self):
        self.assertEqual(service_name(22), "ssh")
        self.assertEqual(service_name(443), "https")
        self.assertEqual(service_name(59999), "")

    def test_cli(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(hostlookup.main(["localhost"]), 0)
        self.assertIn("127.0.0.1", out.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            hosts_path = Path(tmp) / "hosts"
            hosts_path.write_text("10.9.8.7 mybox\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = hostlookup.main(["--hosts", str(hosts_path), "mybox"])
            self.assertEqual(rc, 0)
            self.assertIn("10.9.8.7", out.getvalue())
            self.assertIn("hosts", out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                rc = hostlookup.main(["--hosts", str(hosts_path), "--json", "mybox"])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload[0]["addresses"], ["10.9.8.7"])

        self.assertEqual(hostlookup.main(["no-such-host.invalid"]), 1)

    def test_cli_file_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            hosts_path = Path(tmp) / "hosts"
            hosts_path.write_text("10.1.1.1 alpha\n10.2.2.2 beta\n", encoding="utf-8")
            list_path = Path(tmp) / "names.txt"
            list_path.write_text("# comment\nalpha\n\nbeta\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = hostlookup.main(
                    ["--hosts", str(hosts_path), "--file", str(list_path)])
            self.assertEqual(rc, 0)
            self.assertIn("10.1.1.1", out.getvalue())
            self.assertIn("10.2.2.2", out.getvalue())


if __name__ == "__main__":
    unittest.main()
