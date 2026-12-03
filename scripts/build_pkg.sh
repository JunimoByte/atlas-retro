#!/usr/bin/env sh
# Build the Atlas FreeBSD package (.pkg / .txz) from the PyInstaller payload.
# Written in POSIX sh for stock FreeBSD, GhostBSD, bash, and zsh compatibility.

set -eu

_build_pkg() {
    _script_path=""
    if [ -n "${BASH_SOURCE:-}" ]; then
        _script_path="${BASH_SOURCE}"
    elif [ -n "${ZSH_VERSION:-}" ]; then
        eval '_script_path="${(%):-%x}"'
    else
        _script_path="$0"
    fi

    project_root="$(cd "$(dirname "$_script_path")/.." && pwd)"
    appdir="$project_root/dist/Atlas.AppDir"
    package_name="atlas"
    python_bin="${PYTHON:-$(command -v python3 || command -v python || true)}"

    if [ -z "$python_bin" ]; then
        echo "Required command not found: python3 or python" >&2
        return 1
    fi

    project_version() {
        pyproject="$project_root/pyproject.toml"
        if [ ! -f "$pyproject" ]; then
            echo "Project metadata file not found: $pyproject" >&2
            return 1
        fi

        py_ver="$("$python_bin" -c '
import re, sys
with open(sys.argv[1]) as f:
    m = re.search(r"^[ \t]*version[ \t]*=[ \t]*\"([^\"]+)\"", f.read(), re.M)
    if m: print(m.group(1))
' "$pyproject" 2>/dev/null || true)"
        if [ -n "$py_ver" ]; then
            printf '%s\n' "$py_ver"
            return 0
        fi

        sed_ver="$(sed -n 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$pyproject" | head -n 1)"
        if [ -n "$sed_ver" ]; then
            printf '%s\n' "$sed_ver"
            return 0
        fi

        echo "Could not read a project version from: $pyproject" >&2
        return 1
    }

    for command in install cp find sed grep; do
        if ! command -v "$command" >/dev/null 2>&1; then
            echo "Required command not found: $command" >&2
            return 1
        fi
    done

    if ! command -v pkg >/dev/null 2>&1; then
        echo "Required command not found: pkg" >&2
        echo "This script must be run on a FreeBSD system with the pkg command available." >&2
        return 1
    fi

    version="$(project_version)"
    architecture="$(uname -m)"
    output="${1:-$project_root/dist/Atlas-${architecture}.pkg}"
    package_root="$project_root/build/pkg/${package_name}_${version}_${architecture}"
    payload="$appdir/usr/bin/atlas"
    output_dir="$(dirname "$output")"

    if ! printf '%s' "$version" | grep -Eq '^[0-9A-Za-z.+:~_-]+$'; then
        echo "Project version is not valid for a package: $version" >&2
        return 1
    fi

    cd "$project_root"
    "$python_bin" -m PyInstaller --noconfirm --clean appimage.spec

    if [ ! -x "$payload" ]; then
        echo "Expected PyInstaller payload was not created: $payload" >&2
        return 1
    fi

    rm -rf -- "$package_root"
    install -d \
        "$package_root/usr/local/atlas" \
        "$package_root/usr/local/bin" \
        "$package_root/usr/local/share/applications" \
        "$package_root/usr/local/share/doc/$package_name"

    # Reuse the exact onedir payload built for AppImage.
    cp -a "$appdir/usr/bin/." "$package_root/usr/local/atlas/"

    # Desktop integration
    icon_dir="$package_root/usr/local/share/icons/hicolor/scalable/apps"
    mkdir -p "$icon_dir"
    install -m 644 "$project_root/assets/icons/Icon.svg" "$icon_dir/atlas.svg"

    # Create a shell wrapper for launching the application
    cat << 'EOF' > "$package_root/usr/local/bin/atlas"
#!/bin/sh
exec /usr/local/atlas/atlas "$@"
EOF
    chmod +x "$package_root/usr/local/bin/atlas"

    # Create a basic .desktop file for DEs on FreeBSD
    cat << 'EOF' > "$package_root/usr/local/share/applications/atlas.desktop"
[Desktop Entry]
Name=Atlas
Comment=Browser profile backup application
Exec=/usr/local/bin/atlas
Icon=/usr/local/share/icons/hicolor/scalable/apps/atlas.svg
Terminal=false
Type=Application
Categories=Utility;Archiving;
EOF

    install -m 644 "$project_root/LICENSE" "$package_root/usr/local/share/doc/$package_name/LICENSE"

    # Generate the FreeBSD pkg +MANIFEST dynamically to avoid bloating the root repository
    cat << EOF > "$package_root/+MANIFEST"
name: "${package_name}"
version: "${version}"
origin: "sysutils/${package_name}"
comment: "Browser profile backup application"
desc: "Atlas is a browser profile backup application."
maintainer: "Atlas Developers"
categories: ["sysutils"]
www: "https://github.com/JunimoByte/atlas-retro"
prefix: "/"
EOF

    mkdir -p "$output_dir"
    temporary_dir="$(mktemp -d "$project_root/build/pkg-package.XXXXXX")"

    plist_file="$temporary_dir/plist"
    (cd "$package_root" && find . -type f -o -type l | sed -e 's/^\.\///' | grep -v '^+MANIFEST$') > "$plist_file"

    pkg create -M "$package_root/+MANIFEST" -p "$plist_file" -r "$package_root" -o "$temporary_dir"

    pkg_file=""
    for candidate in "$temporary_dir"/*.pkg "$temporary_dir"/*.txz; do
        if [ -f "$candidate" ]; then
            pkg_file="$candidate"
            break
        fi
    done

    if [ -n "$pkg_file" ] && [ -f "$pkg_file" ]; then
        mv -f -- "$pkg_file" "$output"
    else
        echo "Failed to create pkg file." >&2
        rm -rf -- "$temporary_dir"
        return 1
    fi

    rm -rf -- "$temporary_dir"
    echo "Created $output"
}

_build_pkg "$@"
