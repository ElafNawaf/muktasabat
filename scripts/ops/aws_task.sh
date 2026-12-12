#!/usr/bin/env bash
# Print the PUBLIC half of the deploy key (safe to show), used to encrypt a demo password.
set -euo pipefail
mkdir -p ~/.ssh; printf '%s\n' "$LIGHTSAIL_SSH_KEY" > ~/.ssh/k; chmod 600 ~/.ssh/k
echo "PUBKEY $(ssh-keygen -y -f ~/.ssh/k)"
rm -f ~/.ssh/k
