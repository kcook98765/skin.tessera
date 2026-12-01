# Develop and package the Tessera skin

Use Git and Python 3.12, as in CI. From the repository root:

```sh
python -B tools/check_skin.py
```

The checker reads the working copies of tracked skin files. Add any new runtime files to Git before checking. It validates the root skin manifest, its numeric version and required matching companion minimum, parses the skin XML and smart playlists, and checks manifest media and the required startup files, fonts, textures and notices. It builds and checks two identical install ZIPs with the `skin.tessera/` folder as the single wrapper. ZIP bytes are repeatable with the same source and Python/zlib toolchain.

To retain a local install ZIP:

```sh
python -B tools/check_skin.py --output-dir dist
```

The output is `dist/skin.tessera-<version>.zip`. Choose a new directory or move the existing file before rebuilding. This ZIP contains the skin and its legal notices; install the companion separately using the [manual ZIP instructions](../README.md#manual-installation-from-release-zips).

## GitHub source ZIP

```sh
python -B tools/check_skin.py --source-archive HEAD
```

CI uses Git's ZIP export to check the committed revision's `.gitattributes` rules. The expected GitHub `main` source ZIP has a `skin.tessera-main/` wrapper with `addon.xml` directly inside. The archive keeps the runtime files, manifest media, legal notices, user guides, and gallery files. It excludes workflows, tools, tests and development-only instructions. A local Git export checks the payload and layout expected from GitHub; it does not fetch the download or exercise Kodi's installer.

## Paired integration

The read-only integration job checks skin `main` and pull requests targeting it against the Tessera Skin Companion's `main` using the companion's `integration/run.py`. The cross-repository checkout only runs once both repositories are public. Land compatible manifest and interface changes in coordination with the companion.

For changes to visible brand artwork, see the [editable master and renderer](brand/README.md). For runtime changes, verify startup, Home and the affected Kodi windows with an isolated local profile. The [physical-device checklist](PHYSICAL-DEVICE-CHECKLIST.md) is available when testing on hardware.

For version bumps, paired checks first use the public peer main when its
manifest version matches. Otherwise they use the peer’s immutable
`candidate/<version>` tag. Create the reviewed pair of candidate tags before
opening the coordinated version-change pull requests.
