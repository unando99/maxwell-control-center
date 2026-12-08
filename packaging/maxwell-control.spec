Name:           maxwell-control
# Keep in sync with the VERSION file; build-rpm.sh checks this.
Version:        4.6
Release:        1%{?dist}
Summary:        Unofficial desktop control center for Audeze Maxwell headsets
License:        GPL-3.0-only
URL:            https://github.com/unando99/maxwell-control-center
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3
Requires:       python3-pyqt6
Requires:       pulseaudio-utils
Requires:       alsa-utils
Requires:       git-core
Recommends:     wireplumber

%description
Maxwell Control Center is an unofficial PyQt6 desktop app for Audeze Maxwell
headsets: live status, EQ presets and custom curves, sidetone, Game/Chat
balance, microphone noise suppression and a Linux mixer. It uses the
independent audezeforlinux backend, which maxwell-control-setup installs per
user. Not affiliated with Audeze.

%prep
%autosetup

%build

%install
install -Dm 644 src/maxwell-control.py %{buildroot}%{_datadir}/%{name}/main.py
install -Dm 644 src/read-headset-status.py %{buildroot}%{_datadir}/%{name}/read-headset-status.py
install -Dm 644 VERSION %{buildroot}%{_datadir}/%{name}/VERSION
install -Dm 755 install-backend.sh %{buildroot}%{_datadir}/%{name}/install-backend.sh
install -Dm 755 setup-audio.sh %{buildroot}%{_datadir}/%{name}/setup-audio.sh
install -Dm 755 uninstall.sh %{buildroot}%{_datadir}/%{name}/uninstall.sh
install -Dm 644 config/51-audeze-maxwell.conf %{buildroot}%{_datadir}/%{name}/config/51-audeze-maxwell.conf
install -Dm 755 packaging/maxwell-control %{buildroot}%{_bindir}/maxwell-control
install -Dm 755 packaging/maxwell-control-setup %{buildroot}%{_bindir}/maxwell-control-setup
install -Dm 644 packaging/maxwell-control.desktop %{buildroot}%{_datadir}/applications/maxwell-control.desktop

%files
%license LICENSE LICENSES/audezeforlinux-MIT.txt
%doc README.md
%{_bindir}/maxwell-control
%{_bindir}/maxwell-control-setup
%{_datadir}/%{name}/
%{_datadir}/applications/maxwell-control.desktop

%changelog
* Tue Dec 08 2026 Maxwell Control Center contributors - 4.6-1
- Add a Linux mixer button that sets both Maxwell hardware playback controls to 100%
- Show the app version in Settings and add --version
- Package as an RPM with a maxwell-control-setup helper
