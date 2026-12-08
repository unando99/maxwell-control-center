# Maxwell Control Center

Maxwell Control Center is an unofficial Linux desktop app for Audeze Maxwell headsets. It uses PyQt6 and the independent [audezeforlinux](https://github.com/junaydirfan/audezeforlinux) backend. It is not affiliated with Audeze.

## Features

- Live connection, battery, microphone, and headset status
- EQ presets and custom curves, sidetone, Game/Chat balance, and microphone noise suppression with hardware readback
- Linux mixer for Maxwell playback and microphone controls
- A built-in guide to the Maxwell 1 PlayStation buttons, wheels, and dongle
- System tray, optional startup at desktop login, and a menu-driven installer and uninstaller

## Install from RPM (Fedora and other RPM distributions)

Build the package from this repository, then install it with `dnf`. Building needs `rpm-build` (`sudo dnf install rpm-build`).

```sh
bash build-rpm.sh
sudo dnf install ./rpmbuild/RPMS/noarch/maxwell-control-*.noarch.rpm
```

`dnf` pulls in Python, PyQt6, `pactl`, `amixer` and git. Then run the per-user setup as your normal desktop user and choose **1) Install or repair the backend and USB permissions**. Option 2 sets up Game/Chat audio.

```sh
maxwell-control-setup
```

To upgrade, build and install the newer RPM the same way; `dnf` replaces the old version. Before `sudo dnf remove maxwell-control`, run `maxwell-control-setup` and choose option 4 to restore audio settings and remove per-user data.

If you previously used the script installer below, uninstall that copy first. Its files in `~/.local` take precedence over the RPM.

### Versioning

`VERSION` holds the package version, and `packaging/maxwell-control.spec` must match it; `build-rpm.sh` refuses to build otherwise. For a release, bump both, add a `%changelog` entry to the spec, and rebuild. The app shows its version at the bottom of the Settings tab and with `maxwell-control --version`.

## Install or upgrade with the script installer

Clone this repository or extract the source archive. Quit any running copy from the tray, then run the installer from the repository folder as your normal desktop user.

```sh
bash install.sh
```

Choose **1) Install or update Maxwell Control Center**. The installer checks dependencies, reuses or installs the backend, configures USB permissions, and runs diagnostics. Dependency installation and USB permissions may require your password. Turn on your headset for the connection check. If diagnostics still report a permission issue after setup, reconnect the dongle once and rerun the check.

Use `bash install.sh --install` to open the install action directly. Add `--skip-deps` if you manage distro packages yourself. Set `BACKEND_REF` to use a specific upstream commit or tag when a new backend checkout is needed.

Launch the app from your desktop menu or run `~/.local/bin/maxwell-control`. After installation succeeds, you can delete the downloaded ZIP and extracted source folder.

## Game/Chat audio on Linux

For the **Maxwell 1 PlayStation dongle** (`3329:4b19`), choose **3) Set up Game/Chat audio** in the installer menu. This option requires WirePlumber 0.5 or later, systemd user services, and `amixer` from `alsa-utils`. It enables Pro Audio, saves the previous profile and hardware playback levels, restarts audio, and sets both Maxwell hardware playback controls to 100%. Lower your headset volume before confirming.

Set Maxwell Game as your system output and select Maxwell Chat in your voice app. The Game path is Pro Audio output 1, and Chat is output 0. Hardware or output mappings for other models may differ.

If the hardware volume drops later, open the **Linux mixer** tab and click **Set Game and Chat hardware volume to 100%**. It sets both Maxwell hardware playback controls to 100%, the same as setup, after you confirm. Lower your headset volume first.

## Live status and login startup

Status refreshes when the window opens, every five seconds while connected, and every 15 seconds while waiting for a headset. Optional tray polling runs once a minute. Routine status reads leave USB recovery disabled. Use **Device → Reconnect dongle** to request recovery.

Enable **Settings → Start Maxwell Control Center when I log in** to launch the app when you sign into your desktop. The setting creates an entry in `~/.config/autostart/` or the equivalent under `XDG_CONFIG_HOME`.

## Installed files

| Component | Default location |
| --- | --- |
| App and status helper | `~/.local/share/maxwell-control/` (RPM: `/usr/share/maxwell-control/`) |
| Installer-managed backend | `~/.local/share/maxwell-control/backend/` |
| App launcher | `~/.local/bin/maxwell-control` (RPM: `/usr/bin/maxwell-control`) |
| Desktop menu entry | `~/.local/share/applications/maxwell-control.desktop` (RPM: `/usr/share/applications/`) |
| Preferences | `~/.config/MaxwellControlCenter/` |
| USB permission rule | `/etc/udev/rules.d/70-audeze-maxwell.rules` |
| Optional Game/Chat configuration | `~/.config/wireplumber/wireplumber.conf.d/51-audeze-maxwell.conf` |

## Uninstall

Quit the app from the tray and select **5) Uninstall Maxwell Control Center** in the installer menu. You can also run the installed copy from anywhere.

```sh
bash ~/.local/share/maxwell-control/uninstall/uninstall.sh
```

The uninstaller removes the app, preferences, startup entry, and a clean checkout managed by the installer. It restores audio settings where backups exist and asks before undoing a matching system USB rule. Shared distro packages and independent backend installations remain installed. Older builds may require manual restoration of the audio profile or playback levels.

## Compatibility

Fedora KDE is the development target. The installer has package-manager branches for Debian and Ubuntu derivatives, Arch derivatives, and openSUSE. Those branches have not been validated on each distribution. The Linux mixer requires PipeWire with `pipewire-pulse` or a PulseAudio server that supports JSON output through `pactl`. Hardware controls depend on the installed backend and connected headset. Immutable distributions may need manual dependency and USB permission setup.

## Source and licensing

The app lives in `src/`, the optional WirePlumber rule lives in `config/`, and RPM packaging lives in `packaging/`. `VERSION` records the package version.

The Maxwell Control Center contributions are copyright © 2026 Maxwell Control Center contributors and are licensed under [GNU GPL version 3 only](LICENSE) (`GPL-3.0-only`).

Maxwell Control Center grew out of [junaydirfan/audezeforlinux](https://github.com/junaydirfan/audezeforlinux) and uses it as a separate backend. The installer fetches the backend from upstream. Its original MIT license notice is preserved in [LICENSES/audezeforlinux-MIT.txt](LICENSES/audezeforlinux-MIT.txt), from upstream commit [`1c1d432`](https://github.com/junaydirfan/audezeforlinux/tree/1c1d432e6e61ccbc8f88313fb563cad4556563b9). Upstream retains its MIT license.
