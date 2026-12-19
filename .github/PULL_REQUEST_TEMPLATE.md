## Summary
Briefly describe what this PR changes and which issue it addresses (if any).

## Type of Change
- [ ] Bug fix
- [ ] New feature (CLI / Web Studio / Exporter)
- [ ] New Creator Preset or Caption Style
- [ ] Documentation or tests

## Checklist
- [ ] Zero third-party Python runtime dependencies added (`dependencies = []`)
- [ ] All subprocess calls use explicit argument lists with `shell=False`
- [ ] HTTP studio changes remain strictly loopback-only (`127.0.0.1` / `localhost` / `::1`)
- [ ] No local absolute paths, secrets, or external CDN links introduced
- [ ] Verified with `python -m unittest discover -s tests -v`
