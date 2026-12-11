# Licensing scope and third-party provenance

## Original Tracoryn material

Copyright (c) 2026 Roberto Pizarro Díaz. The [MIT License](LICENSE) covers
original Tracoryn source code, scripts, tests and synthetic fixtures in
this competition repository. The Tracoryn name, logos (including
web/assets/favicon.svg and any inline equivalents), and visual brand
identity as used in the UI are not covered by MIT or by a trademark
grant. Competition video, captions, gallery and presentation materials
are also outside MIT. The owner authorizes those materials to be published
for the competition and its evaluation under the official rules; no
other license in those materials is granted here.

## Third-party material

The following upstream items are obtained separately; none of their
executables or distributions are included here. Their original licenses
and notices continue to apply.

- [Relate v1.5.0](https://github.com/relatedb/relate/releases/tag/v1.5.0), at upstream commit `2e1b4ad81adb06a7d248f861cfc788a4fb9dfc68`. Relate is licensed under [Apache-2.0](https://github.com/relatedb/relate/blob/2e1b4ad81adb06a7d248f861cfc788a4fb9dfc68/LICENSE). The setup verifies upstream text pins and fetches Relate's original license and third-party notices. `release-pins/release.pub` is the pinned upstream public verification key, not a project credential.
- [Python Official Image](https://hub.docker.com/_/python) is acquired by digest separately. Docker, system packages and Python are not bundled.
- [Debian OpenSSH](https://tracker.debian.org/pkg/openssh): the client package is acquired separately and pinned by SHA-256. Its `ssh-keygen` verifies signatures; this fixture does not start an SSH service.
- [Playwright](https://playwright.dev/) (1.65.2 in the checked environment) and Chrome are optional browser-QA tools, not installed by the default replay. The workbench source contains no bundled browser, font files, third-party logo, or soundtrack.

This is an upstream attribution and provenance record, not a complete SBOM or a grant of rights in third-party material.
