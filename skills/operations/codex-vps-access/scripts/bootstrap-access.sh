#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root or through sudo." >&2
  exit 1
fi

admin_user="${ADMIN_USER:-codex}"
public_key_file="${ADMIN_PUBLIC_KEY_FILE:-}"
access_mode="${ACCESS_MODE:-limited}"

if [[ ! "$admin_user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
  echo "ADMIN_USER is not a safe Linux user name: $admin_user" >&2
  exit 2
fi

case "$access_mode" in
  limited|sudo|full) ;;
  *)
    echo "ACCESS_MODE must be limited, sudo, or full." >&2
    exit 3
    ;;
esac

if [[ -z "$public_key_file" || ! -r "$public_key_file" ]]; then
  echo "Set ADMIN_PUBLIC_KEY_FILE to a readable file containing exactly one public SSH key." >&2
  exit 4
fi

mapfile -t public_keys < <(grep -Ev '^[[:space:]]*(#|$)' "$public_key_file")
if [[ "${#public_keys[@]}" -ne 1 ]]; then
  echo "The public key file must contain exactly one non-empty, non-comment line." >&2
  exit 5
fi
public_key="${public_keys[0]}"

case "$public_key" in
  ssh-ed25519\ *|sk-ssh-ed25519@openssh.com\ *|ecdsa-sha2-*\ *|sk-ecdsa-sha2-*\ *|ssh-rsa\ *) ;;
  *)
    echo "Unsupported or malformed OpenSSH public key." >&2
    exit 6
    ;;
esac

if ! ssh-keygen -l -f "$public_key_file" >/dev/null 2>&1; then
  echo "ssh-keygen could not parse the public key." >&2
  exit 7
fi

user_exists=0
if id "$admin_user" >/dev/null 2>&1; then
  user_exists=1
fi

sudoers_file="/etc/sudoers.d/90-codex-vps-access-${admin_user}"
if [[ "$access_mode" == "limited" && "$user_exists" -eq 1 ]]; then
  if id -nG "$admin_user" | tr ' ' '\n' | grep -Fxq sudo || [[ -e "$sudoers_file" ]]; then
    echo "Existing user $admin_user already has elevated access; refusing to label it limited or revoke privileges automatically." >&2
    echo "Choose a fresh user name or review the existing grants manually." >&2
    exit 8
  fi
fi
if [[ "$access_mode" == "sudo" && -e "$sudoers_file" ]]; then
  echo "Existing passwordless sudo grant found at $sudoers_file; refusing to downgrade it automatically." >&2
  echo "Review the existing grant manually or use ACCESS_MODE=full if it is intentional." >&2
  exit 8
fi

if [[ "$user_exists" -eq 0 ]]; then
  useradd --create-home --shell /bin/bash "$admin_user"
fi

admin_home="$(getent passwd "$admin_user" | cut -d: -f6)"
if [[ -z "$admin_home" || ! -d "$admin_home" ]]; then
  echo "Could not resolve the home directory for $admin_user." >&2
  exit 9
fi

install -d -m 700 -o "$admin_user" -g "$admin_user" "$admin_home/.ssh"
touch "$admin_home/.ssh/authorized_keys"
if ! grep -Fqx "$public_key" "$admin_home/.ssh/authorized_keys"; then
  printf '%s\n' "$public_key" >> "$admin_home/.ssh/authorized_keys"
fi
chown "$admin_user:$admin_user" "$admin_home/.ssh/authorized_keys"
chmod 600 "$admin_home/.ssh/authorized_keys"

case "$access_mode" in
  limited)
    # A new user has no administrative group membership. Existing elevated
    # users were rejected above so this mode never revokes privileges silently.
    ;;
  sudo)
    usermod -aG sudo "$admin_user"
    ;;
  full)
    usermod -aG sudo "$admin_user"
    printf '%s ALL=(ALL:ALL) NOPASSWD:ALL\n' "$admin_user" > "$sudoers_file"
    chmod 0440 "$sudoers_file"
    if ! visudo --check --file="$sudoers_file"; then
      rm -f "$sudoers_file"
      echo "The generated sudoers file failed validation and was removed." >&2
      exit 10
    fi
    ;;
esac

echo "ACCESS_BOOTSTRAP_OK"
echo "USER=$(id "$admin_user")"
echo "HOME=$admin_home"
echo "ACCESS_MODE=$access_mode"
echo "KEY_FINGERPRINT=$(ssh-keygen -lf "$public_key_file" | awk '{$1=""; sub(/^ /, ""); print}')"
if [[ "$access_mode" == "sudo" ]]; then
  echo "NOTICE=Set or verify the user's sudo password interactively; never pass it in chat or command arguments."
fi
