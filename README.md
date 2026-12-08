# AUR

GitHub Actions builds Arch package recipes from their upstream repositories and
publishes passing updates to the AUR. The workflow runs on pushes to `main`,
daily, and on demand. Each package owns its own AUR Git history.

| AUR package | USB ID / purpose | Upstream | Status |
|---|---|---|---|
| [`honor-fmbp-libfprint-1c7a-05aa`](https://aur.archlinux.org/packages/honor-fmbp-libfprint-1c7a-05aa) | `1c7a:05aa` | [drphilth](https://github.com/drphilth/honor-fmbp-libfprint-sdcp) | Published |
| [`honor-fmbp-libfprint-10a5-a920`](https://aur.archlinux.org/packages/honor-fmbp-libfprint-10a5-a920) | `10a5:a920` | [feraxtx](https://github.com/feraxtx/libfprint-10a5-a920) | Published |
| `honor-magicbook-pro-14` | Hardware fixes | [FMB-P project](https://github.com/colorcube/Linux-on-Honor-Magicbook-14-Pro) | Pending upstream merge and source selection |
| `honor-fmbp-edid` | HDR EDID | FMB-P project | Pending upstream merge and source selection |
| `honor-fmbp-libfprint-10a5-9924` | `10a5:9924` | FMB-P project | Pending upstream merge and source selection |

Fingerprint package names include the full USB ID. The feraxtx recipe targets
`10a5:a920`; the unrelated AUR package `libfprint-fpc1022` targets `10a5:9200`. The two external packages
have conflicting libfprint implementations; install only the one matching your
USB ID. Their build scripts retain upstream attribution and track the default
branch's Arch recipe, while the recipes select their own library revisions.

## Enable automatic publication

1. Generate a dedicated SSH key and add its public key to your AUR account. The
   account must be allowed to publish each enabled package.
2. Add GitHub Actions secret `AUR_SSH_PRIVATE_KEY`. Add variables
   `AUR_GIT_NAME`, `AUR_GIT_EMAIL`, and `AUR_KNOWN_HOSTS`. The last variable
   contains the `known_hosts` entry for `aur.archlinux.org`, verified against
   the [AUR's published SSH host fingerprints](https://aur.archlinux.org/).
3. Run **AUR sync** once with publishing off and check the builds and recipe
   artifact. Set variable `AUR_PUBLISH_ENABLED` to `true` to publish subsequent
   passing builds automatically.

The build job has no AUR SSH credentials. It archives the recipe inputs before
building them; the separate publishing job pushes those inputs and their
`.SRCINFO` without sourcing the PKGBUILDs. AUR pushes only occur when the recipe
changes and its version increases. If upstream changes a recipe without bumping
its version, publication stops until the version is corrected. AUR receives source
recipes, and its users build the binary packages themselves.

## Local checks

On Arch, run as a regular user with `base-devel`, Git, and Python:

```bash
python scripts/sync.py prepare dist
(cd dist/honor-fmbp-libfprint-1c7a-05aa && makepkg -s)
(cd dist/honor-fmbp-libfprint-10a5-a920 && makepkg -s)
```

Use a fresh output directory for another run. Add a package name after `dist`
to prepare only that package.
