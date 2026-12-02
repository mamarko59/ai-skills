#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root or through sudo." >&2
  exit 1
fi

admin_user="${ADMIN_USER:-codex}"
confirm_fresh_login="${CONFIRM_FRESH_KEY_LOGIN:-NO}"
confirm_disable_password="${CONFIRM_DISABLE_PASSWORD_LOGIN:-NO}"
allowed_users="${ALLOWED_USERS:-}"

if [[ "$confirm_fresh_login" != "YES" ]]; then
  echo "Refusing to harden SSH until a fresh key-based login is verified." >&2
  echo "After that check, rerun with CONFIRM_FRESH_KEY_LOGIN=YES." >&2
  exit 2
fi

if [[ "$confirm_disable_password" != "YES" ]]; then
  echo "Refusing to disable root/password SSH without explicit confirmation." >&2
  echo "Rerun with CONFIRM_DISABLE_PASSWORD_LOGIN=YES after reviewing other users' access." >&2
  exit 3
fi

if [[ ! "$admin_user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || ! id "$admin_user" >/dev/null 2>&1; then
  echo "ADMIN_USER must name an existing safe Linux user." >&2
  exit 4
fi

admin_home="$(getent passwd "$admin_user" | cut -d: -f6)"
authorized_keys="$admin_home/.ssh/authorized_keys"
if [[ ! -s "$authorized_keys" ]]; then
  echo "No authorized_keys found for $admin_user." >&2
  exit 5
fi

allow_users_line=""
if [[ -n "$allowed_users" ]]; then
  for allowed_user in $allowed_users; do
    if [[ ! "$allowed_user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || ! id "$allowed_user" >/dev/null 2>&1; then
      echo "ALLOWED_USERS contains an invalid or unknown user: $allowed_user" >&2
      exit 6
    fi
  done
  allow_users_line="AllowUsers $allowed_users"
fi

target="/etc/ssh/sshd_config.d/00-codex-vps-access.conf"
temp_file="$(mktemp)"
backup_file="$(mktemp)"
had_previous=0

cleanup() {
  rm -f "$temp_file" "$backup_file"
}
trap cleanup EXIT

if [[ -f "$target" ]]; then
  cp -a "$target" "$backup_file"
  had_previous=1
fi

cat > "$temp_file" <<EOF
# Managed by the codex-vps-access skill.
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
X11Forwarding no
MaxAuthTries 3
ClientAliveInterval 120
ClientAliveCountMax 2
${allow_users_line}
EOF

install -m 0644 "$temp_file" "$target"

restore_previous() {
  if [[ "$had_previous" -eq 1 ]]; then
    install -m 0644 "$backup_file" "$target"
  else
    rm -f "$target"
  fi
}

if ! sshd -t; then
  restore_previous
  echo "sshd validation failed; the previous state was restored." >&2
  exit 7
fi

if ! systemctl reload ssh 2>/dev/null && ! systemctl reload sshd 2>/dev/null; then
  restore_previous
  sshd -t || true
  systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
  echo "SSH reload failed; the previous state was restored." >&2
  exit 8
fi

echo "SSH_HARDENING_OK"
sshd -T | grep -E '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|maxauthtries|x11forwarding|allowusers) ' || true
