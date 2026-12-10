# Third-party provenance

The Tracoryn owner has not granted a source license for this review copy. The following upstream items are obtained separately; none of their executables or distributions are included here.

- [Relate v1.5.0](https://github.com/relatedb/relate/releases/tag/v1.5.0), at upstream commit `2e1b4ad81adb06a7d248f861cfc788a4fb9dfc68`. Relate is licensed under [Apache-2.0](https://github.com/relatedb/relate/blob/2e1b4ad81adb06a7d248f861cfc788a4fb9dfc68/LICENSE). The setup verifies upstream text pins and fetches Relate's original license and third-party notices. `release-pins/release.pub` is the pinned upstream public verification key, not a project credential.
- [Python Official Image](https://hub.docker.com/_/python) is acquired by digest separately. Docker, system packages and Python are not bundled.
- [Debian OpenSSH](https://tracker.debian.org/pkg/openssh): the client package is acquired separately and pinned by SHA-256. Its `ssh-keygen` verifies signatures; this fixture does not start an SSH service.
- [Playwright](https://playwright.dev/) (1.65.2 in the checked environment) and Chrome are optional browser-QA tools, not installed by the default replay. The source contains no bundled browser, fonts, third-party logo, illustration, or soundtrack.

This is an upstream attribution and provenance record, not a complete SBOM or a grant of redistribution rights.
