# Parse1nt PS5 Payloads

Personal payload catalog for [PS5 Payload Manager](https://github.com/itsPLK/ps5-payload-manager).
It is updated automatically every 6 hours with GitHub Actions. No binaries are hosted here: each
download links to its author's release.

## Add to Payload Manager

In **Settings → Manage Sources → Add Source**, paste:

```text
https://parse1nt.github.io/ps5-payloads/payloads_v2.json
```

## Payloads

<!-- PAYLOADS_START -->
| Payload | Version | Description | Last updated | Links |
| --- | --- | --- | --- | --- |
| **Leonida Enhanced Edition** | `v3.0.1` | For GTA VI 01.003.001 and 01.002.001. Load it before you start the game. | `2026-12-26` | [Repository](https://github.com/lowbit/leonida-enhanced-edition) · [Download](https://github.com/lowbit/leonida-enhanced-edition/releases/download/v3.0.1/leonida-ee.elf) |
| **ps5-discord-ng** | `1.0.7` | Discord Game Base voice chat without PSN, voice overlay and Go Live streaming (FW 11.00-13.60) | `2026-12-25` | [Repository](https://github.com/geodox/ps5-discord-ng) · [Download](https://github.com/geodox/ps5-discord-ng/releases/download/1.0.7/ps5-discord-ng.elf) |
| **VI-Patch** | `v1.9.5` | Patches for Grand Theft Auto VI. Load it before you start the game. | `2026-12-06` | [Repository](https://github.com/ZiZc3/VI-Patch) · [Download](https://github.com/ZiZc3/VI-Patch/releases/download/v1.9.5/vi-patch.elf) |
<!-- PAYLOADS_END -->

## Edit the catalog

- **Add, remove, or customize payloads:** [`sources/payloads.toml`](sources/payloads.toml).
- **Include lists from other repositories:** [`sources/lists.toml`](sources/lists.toml) (none enabled).

When changes are saved to `main`, the catalog is regenerated and published. Do not manually edit
`payloads.json`, `payloads_v2.json`, `icons.json`, or the table above.

Only `.elf` files are published. If a repository fails, its last known entry is retained
and a warning is shown in the Actions tab.

To run locally (Python 3.11 or later):

```bash
pip install pillow && python update_payloads.py
```

## Credits

Based on [ps5-payloads-mirror](https://github.com/itsPLK/ps5-payloads-mirror) by itsPLK, with ideas from
[ps5-payloads-atlas](https://github.com/lucaszhongsj/ps5-payloads-atlas) by lucaszhongsj.
Each payload belongs to its respective author.
