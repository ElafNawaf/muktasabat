#!/usr/bin/env bash
# Read-only availability check (status codes and container states only).
echo "== containers"; sudo docker ps --format '{{.Names}} {{.Status}}' 2>&1 | head -20
echo "== local"
for u in http://127.0.0.1:8000/api/v1/health http://127.0.0.1:3000/ar/login; do echo "$u $(curl -s -o /dev/null -m 15 -w '%{http_code}' $u)"; done
echo "== public"
for u in https://muktasabat.com/ https://muktasabat.com/ar/login https://muktasabat.com/api/v1/health https://new.muktasabat.com/ar/login https://new.muktasabat.com/api/v1/health; do echo "$u $(curl -s -o /dev/null -m 20 -w '%{http_code}' $u)"; done
echo "== nginx errors (last 5, paths only)"; sudo tail -n 5 /var/log/nginx/error.log 2>/dev/null | sed -E 's/client: [0-9.]+/client: x/' | cut -c1-200
echo "== api log tail"; c=$(sudo docker ps --format '{{.Names}}' | grep -i api | head -1); [ -n "$c" ] && sudo docker logs --tail 15 "$c" 2>&1 | grep -viE 'password|token|secret' | cut -c1-200
echo "== disk/mem"; df -h / | tail -1; free -m | sed -n 2p
