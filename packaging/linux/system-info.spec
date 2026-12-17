Name:           system-info
Version:        @VERSION@
Release:        1
Summary:        Show the operating system, hardware, devices, printers, and drivers
License:        MIT
URL:            https://github.com/PavlenkoEvgeniy/python-system-info
BuildArch:      %{_arch}

# The PyInstaller one-file payload follows the ELF image; stripping it could
# damage the archive, so skip the post-install strip and byte-compile steps.
%global __os_install_post %{nil}

%description
System Info shows the operating system, processor, memory, storage, graphics
adapters, displays, network adapters, connected devices, printers, drivers,
and firmware in a desktop window and saves a plain-text report.
The application is a self-contained PyInstaller build.

%install
install -Dm755 %{_sourcedir}/SystemInfo %{buildroot}%{_bindir}/system-info
install -Dm644 %{_sourcedir}/system-info.desktop %{buildroot}%{_datadir}/applications/system-info.desktop
install -Dm644 %{_sourcedir}/system-info.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/system-info.png

%files
%{_bindir}/system-info
%{_datadir}/applications/system-info.desktop
%{_datadir}/icons/hicolor/256x256/apps/system-info.png
