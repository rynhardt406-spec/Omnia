#!/bin/sh
# Adds Omnia to the app menu for this user. Run it again if you move this folder.
# "./install.sh remove" takes it out again. Your notes are never touched.
set -e
here="$(dirname "$(readlink -f "$0")")"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
entry="$share/applications/omnia.desktop"
icon="$share/icons/hicolor/scalable/apps/omnia.svg"
if [ "$1" = remove ]; then
  rm -f "$entry" "$icon"
  echo "Omnia removed from the app menu."
  exit
fi
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); gi.require_version("WebKit2","4.1")' 2>/dev/null || {
  echo "Omnia needs: sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1"; exit 1; }
mkdir -p "$(dirname "$entry")" "$(dirname "$icon")"
cp "$here/data/omnia.svg" "$icon"
cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Omnia
Comment=Tasks and calendar kept in your Obsidian vault
Exec="$here/omnia.sh"
Icon=omnia
Terminal=false
Categories=Office;ProjectManagement;
StartupWMClass=omnia
EOF
gtk-update-icon-cache -qtf "$share/icons/hicolor" 2>/dev/null || true
echo "Omnia is in your app menu."
