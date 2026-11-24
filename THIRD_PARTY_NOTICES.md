# Third-party notices

This repo's own source code is under the MIT License (see [LICENSE](LICENSE)). It depends on third-party software under the licenses below. Licenses were read from each package's own license file or package metadata, at the versions pinned in `whatsapp-bridge/go.sum` and `whatsapp-mcp-server/uv.lock`.

Nothing listed here is included in this repo. The installer downloads it on the user's machine (Go modules, Python packages) or installs it with winget (Go, MSYS2 gcc, Python, uv, FFmpeg).

## The built bridge binary is GPL-3.0

`whatsapp-bridge` uses [whatsmeow](https://github.com/tulir/whatsmeow) (MPL-2.0). whatsmeow uses [go.mau.fi/libsignal](https://github.com/tulir/libsignal) (GPL-3.0). The bridge's own `.go` files in this repo are MIT. MIT is GPL-compatible, but the compiled `whatsapp-bridge` executable is a combined work under the **GNU GPL v3**.

Anyone who distributes a built bridge binary, paid or free, must:
- provide the complete corresponding source code (this repo plus the pinned modules);
- license the binary to recipients under GPL-3.0, without added restrictions.

The full license texts are in [licenses/GPL-3.0.txt](licenses/GPL-3.0.txt) and [licenses/MPL-2.0.txt](licenses/MPL-2.0.txt).

`runtime/wacal.py`, `skills/`, `install.ps1` and `uninstall.ps1` are separate programs. They talk to the bridge only over its local HTTP API and the SQLite files it writes, and do not link to it.

## Go modules compiled into `whatsapp-bridge`

| Module | Version | License |
|---|---|---|
| go.mau.fi/libsignal | v0.2.3 | GPL-3.0 |
| go.mau.fi/whatsmeow | v0.0.0-20261116172437-19d61352436f | MPL-2.0 |
| go.mau.fi/util | v0.11.1 | MPL-2.0 |
| github.com/mattn/go-sqlite3 (bundles SQLite, public domain) | v1.14.53 | MIT |
| github.com/mattn/go-colorable | v0.1.14 | MIT |
| github.com/mattn/go-isatty | v0.0.20 | MIT |
| github.com/rs/zerolog | v1.35.1 | MIT |
| github.com/beeper/argo-go | v1.1.2 | MIT |
| github.com/vektah/gqlparser/v2 | v2.5.27 | MIT |
| github.com/elliotchance/orderedmap/v3 | v3.1.0 | MIT |
| github.com/coder/websocket | v1.8.15 | ISC |
| github.com/petermattis/goid | v0.0.0-20261109124353-7cfa343ad0ab | Apache-2.0 |
| filippo.io/edwards25519 | v1.2.0 | BSD-3-Clause |
| github.com/google/uuid | v1.6.0 | BSD-3-Clause |
| golang.org/x/crypto, x/exp, x/net, x/sync, x/sys, x/text | see go.sum | BSD-3-Clause |
| google.golang.org/protobuf | v1.36.12 | BSD-3-Clause |
| rsc.io/qr | v0.2.0 | BSD-3-Clause |

## Python packages (`whatsapp-mcp-server`, optional voice-note transcription)

These are downloaded from PyPI by `uv sync` only when you install with `-WithTranscription`.

| License | Packages |
|---|---|
| MIT | mcp, faster-whisper, ctranslate2, onnxruntime, anyio, attrs, cffi, charset-normalizer, filelock, h11, httpx-sse, jsonschema, jsonschema-specifications, markdown-it-py, mdurl, pydantic, pydantic-core, pydantic-settings, pyjwt, pyyaml, referencing, rich, rpds-py, setuptools, typer, typing-inspection, urllib3, annotated-doc, annotated-types |
| BSD-3-Clause / BSD | httpx, httpcore, idna, click, colorama, fsspec, pycparser, python-dotenv, sse-starlette, starlette, uvicorn, protobuf, pygments (BSD-2-Clause) |
| Apache-2.0 | requests, huggingface-hub, hf-xet, tokenizers, flatbuffers, packaging, python-multipart, cryptography (Apache-2.0 OR BSD-3-Clause), sniffio (MIT OR Apache-2.0) |
| MPL-2.0 | certifi, tqdm (MPL-2.0 AND MIT) |
| BSD-3-Clause, bundles FFmpeg libraries (LGPL) | av (PyAV) |
| BSD-3-Clause AND others (0BSD, MIT, Zlib, CC0-1.0) | numpy |
| PSF | typing-extensions, pywin32 |
| ISC | shellingham |

faster-whisper downloads its speech model from Hugging Face on first use. Those models are converted from OpenAI Whisper, which is MIT.

## Tools installed by `install.ps1`

| Tool | License | Source |
|---|---|---|
| Go | BSD-3-Clause | https://go.dev |
| MSYS2 + mingw-w64 gcc | GPL with the GCC Runtime Library Exception; compiling with it adds no license obligation to the bridge | https://www.msys2.org |
| Python | PSF | https://www.python.org |
| uv (optional) | MIT OR Apache-2.0 | https://github.com/astral-sh/uv |
| FFmpeg (optional) | LGPL-2.1+ / GPL depending on build | https://ffmpeg.org |

## Trademarks and service terms

WhatsApp is a trademark of WhatsApp LLC / Meta Platforms, Inc. This project is not affiliated with, endorsed by, or sponsored by WhatsApp or Meta.

The bridge is an unofficial WhatsApp Web client. Using it may violate the [WhatsApp Terms of Service](https://www.whatsapp.com/legal/terms-of-service), and WhatsApp may suspend accounts that use unofficial clients. Google Calendar is a trademark of Google LLC.
