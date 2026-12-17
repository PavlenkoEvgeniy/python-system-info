#!/usr/bin/env bash
# Build the Debian and RPM installers from a PyInstaller one-file binary.
#
# Usage: build_packages.sh <version> <pyinstaller-binary> <output-dir>
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "usage: $0 <version> <pyinstaller-binary> <output-dir>" >&2
  exit 2
fi

version=$1
binary=$2
outdir=$3
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT

mkdir -p "$outdir"
architecture=$(dpkg --print-architecture)

# --- Debian package ---------------------------------------------------------
debroot="$workdir/deb"
install -Dm755 "$binary" "$debroot/usr/bin/system-info"
install -Dm644 "$repo_root/packaging/linux/system-info.desktop" \
  "$debroot/usr/share/applications/system-info.desktop"
install -Dm644 "$repo_root/packaging/linux/system-info.png" \
  "$debroot/usr/share/icons/hicolor/256x256/apps/system-info.png"

mkdir -p "$debroot/DEBIAN"
installed_size=$(du -sk "$debroot" | cut -f1)
cat > "$debroot/DEBIAN/control" <<EOF
Package: system-info
Version: $version
Section: utils
Priority: optional
Architecture: $architecture
Maintainer: Pavlenko Evgeniy <pavlenkoevgeniy85@gmail.com>
Installed-Size: $installed_size
Depends: libc6
Description: Show the operating system, hardware, devices, printers, and drivers
 System Info shows the operating system, processor, memory, storage,
 graphics adapters, displays, network adapters, connected devices, printers,
 drivers, and firmware in a desktop window and saves a plain-text report.
EOF
chmod 0644 "$debroot/DEBIAN/control"
dpkg-deb --build --root-owner-group "$debroot" \
  "$outdir/SystemInfo-$version-linux-$architecture.deb"

# --- RPM package ------------------------------------------------------------
topdir="$workdir/rpm"
mkdir -p "$topdir/BUILD" "$topdir/RPMS" "$topdir/SOURCES" \
  "$topdir/SPECS" "$topdir/SRPMS"
cp "$binary" "$topdir/SOURCES/SystemInfo"
cp "$repo_root/packaging/linux/system-info.desktop" "$topdir/SOURCES/"
cp "$repo_root/packaging/linux/system-info.png" "$topdir/SOURCES/"
sed "s/@VERSION@/$version/g" "$repo_root/packaging/linux/system-info.spec" \
  > "$topdir/SPECS/system-info.spec"
rpmbuild --define "_topdir $topdir" -bb "$topdir/SPECS/system-info.spec"

rpm_path=$(find "$topdir/RPMS" -name '*.rpm' -print -quit)
cp "$rpm_path" "$outdir/SystemInfo-$version-linux-$(uname -m).rpm"

echo "Packages written to $outdir:"
ls -1 "$outdir"
