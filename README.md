# ZeDriver

**English** · [Français](README.fr.md)

**Say it, your computer does it.** ZeDriver opens your apps, clicks and types for you. It asks before it sends, pays, publishes or deletes. Free, no account.

Website and download: https://zedriver.zecreator.com

| Folder | What it is |
|---|---|
| `blood/` | The ZeDriver app for Mac and Windows, written in [Blood](https://blood-lang.org) 0.0.24 |
| `website/` | The website (Astro) |

Build the Mac app (Apple silicon, Xcode and CMake): `cd blood && ./bundle.sh`. The Windows app is built by `.github/workflows/windows.yml`. Project rules are in [AGENTS.md](AGENTS.md) (French).

## Privacy

Your voice, your messages and your screen stay on your computer by default. ZeDriver counts its users, without identifying them, and you can refuse. See the [privacy policy](PRIVACY.md).

## Code signing policy

- **Mac:** releases are signed with a Developer ID certificate and notarized by Apple.
- **Windows:** releases are not signed yet. We have applied to SignPath Foundation. Once accepted: free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).
- Windows releases are built from this repository by [GitHub Actions](.github/workflows/windows.yml).
- Committers and reviewers: [devalade](https://github.com/devalade), [Yas246](https://github.com/Yas246)
- Approvers: [devalade](https://github.com/devalade), [Yas246](https://github.com/Yas246)
- Privacy policy: [PRIVACY.md](PRIVACY.md)

## License

MIT, see [LICENSE](LICENSE).
