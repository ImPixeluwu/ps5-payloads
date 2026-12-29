# ImPixeluwu PS5 Payloads

Repositorio personal de payloads para [PS5 Payload Manager](https://github.com/itsPLK/ps5-payload-manager).
Se actualiza solo cada 6 horas con GitHub Actions. Aquí no se aloja ningún binario: cada
descarga enlaza al release de su autor.

## Añadirlo a Payload Manager

En **Settings → Manage Sources → Add Source**, pega:

```text
https://impixeluwu.github.io/ps5-payloads/payloads_v2.json
```

## Payloads

<!-- PAYLOADS_START -->
| Payload | Versión | Descripción | Actualizado | Enlaces |
| --- | --- | --- | --- | --- |
| **Leonida Enhanced Edition** | `v3.3.0` | For GTA VI 01.003.001 and 01.002.001. Load it before you start the game. | `2026-12-29` | [Repositorio](https://github.com/lowbit/leonida-enhanced-edition) · [Descargar](https://github.com/lowbit/leonida-enhanced-edition/releases/download/v3.3.0/leonida-ee.elf) |
| **ps5-discord-ng** | `1.0.7` | Discord Game Base voice chat without PSN, voice overlay and Go Live streaming (FW 11.00-13.60) | `2026-12-25` | [Repositorio](https://github.com/geodox/ps5-discord-ng) · [Descargar](https://github.com/geodox/ps5-discord-ng/releases/download/1.0.7/ps5-discord-ng.elf) |
| **VI-Patch** | `v1.9.5` | Patches for Grand Theft Auto VI. Load it before you start the game. | `2026-12-06` | [Repositorio](https://github.com/ZiZc3/VI-Patch) · [Descargar](https://github.com/ZiZc3/VI-Patch/releases/download/v1.9.5/vi-patch.elf) |
| **PBS Payload** | `v0.4.0-beta.11` | Playstation Broadcast Stream payload and browser viewer | `2026-11-29` | [Repositorio](https://github.com/seregonwar/PBS-Payload) · [Descargar](https://github.com/seregonwar/PBS-Payload/releases/download/v0.4.0-beta.11/PBS-Payload-0.4.0-beta.11-ps5.elf) |
<!-- PAYLOADS_END -->

## Editar la lista

- **Añadir, quitar o ajustar payloads:** [`sources/payloads.toml`](sources/payloads.toml).
- **Incluir listas de otros repositorios:** [`sources/lists.toml`](sources/lists.toml) (ninguna activa).

Al guardar cambios en `main`, el catálogo se regenera y se publica. No edites a mano
`payloads.json`, `payloads_v2.json`, `icons.json` ni la tabla de arriba.

Solo se publican archivos `.elf`. Si un repositorio falla, se conserva su última entrada
conocida y se muestra un aviso en la pestaña Actions.

Para ejecutarlo en local (Python 3.11 o posterior):

```bash
pip install pillow && python update_payloads.py
```

## Créditos

Basado en [ps5-payloads-mirror](https://github.com/itsPLK/ps5-payloads-mirror) de itsPLK, con ideas de
[ps5-payloads-atlas](https://github.com/lucaszhongsj/ps5-payloads-atlas) de lucaszhongsj.
Cada payload pertenece a su autor.
