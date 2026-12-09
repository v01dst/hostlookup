# hostlookup

Resolve hostnames the way your machine does: the system hosts file first
(Windows `System32\drivers\etc\hosts` or `/etc/hosts`), then DNS. Reverse
lookups and a small built-in service-name table included. Pure Python stdlib.

```bash
hostlookup localhost example.com
hostlookup 127.0.0.1                 # IP arguments reverse-resolve automatically
hostlookup --reverse 8.8.8.8
hostlookup mybox --hosts ./myhosts --json
```

```python
import hostlookup

hostlookup.lookup_host("mybox")        # LookupResult(addresses=["10.0.0.5"], source="hosts")
hostlookup.reverse_lookup("127.0.0.1") # canonical="localhost" (typically)
hostlookup.parse_hosts_text(text)      # {"name": ["ip", ...]}
hostlookup.service_name(22)            # "ssh"
```

Unresolvable names raise `LookupFailed` (CLI exits 1 by name, 0 when all pass).

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see `LICENSE`.
