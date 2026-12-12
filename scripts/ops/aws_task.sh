#!/usr/bin/env bash
# Set the demo.admin password on new.muktasabat.com (demo only).
# The new password is in scripts/ops/demo_pw.age.b64, encrypted to the deploy key's public
# half; only this runner (with the private key) can read it. It is hashed here and only
# the hash is passed to a one-off ECS task. Nothing secret is printed.
set -euo pipefail
R=ap-south-1
sudo apt-get -qq install -y age >/dev/null 2>&1 || true
python3 -m pip -q install werkzeug >/dev/null 2>&1
mkdir -p ~/.ssh; printf '%s\n' "$LIGHTSAIL_SSH_KEY" > ~/.ssh/k; chmod 600 ~/.ssh/k
HASH=$(base64 -d scripts/ops/demo_pw.age.b64 | age -d -i ~/.ssh/k | python3 -c 'import sys; from werkzeug.security import generate_password_hash as h; print(h(sys.stdin.read().rstrip("\n")))')
rm -f ~/.ssh/k
[ -n "$HASH" ] || { echo "decrypt failed"; exit 1; }
out() { aws cloudformation describe-stacks --stack-name muktasabat --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
SG=$(out TaskSg)
SUBNETS=$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].SubnetId' --output text | tr '\t' ',')
TD=$(aws ecs list-task-definitions --family-prefix muktasabat-seed --sort DESC --max-items 1 --query 'taskDefinitionArns[0]' --output text | head -1)
python3 - "$HASH" <<'PY'
import json, sys
code = ("from api.database import SessionLocal; from api.models import User; import os; db=SessionLocal(); "
        "u=db.query(User).filter_by(username='demo.admin').one(); u.password_hash=os.environ['PW_HASH']; "
        "u.token_version=(u.token_version or 0)+1; db.commit(); print('password_set', u.id)")
cmd = 'export DATABASE_URL="postgresql://$DB_USER:$DB_PASS@$DB_HOST:5432/muktasabat"; python -c "' + code.replace('"', '\\"') + '"'
json.dump({"containerOverrides": [{"name": "api", "command": [cmd], "environment": [{"name": "PW_HASH", "value": sys.argv[1]}]}]}, open("/tmp/ov.json", "w"))
PY
unset HASH
T=$(aws ecs run-task --cluster muktasabat --launch-type FARGATE --task-definition $TD --overrides file:///tmp/ov.json \
  --network-configuration "awsvpcConfiguration={subnets=[${SUBNETS}],securityGroups=[$SG],assignPublicIp=ENABLED}" --query 'tasks[0].taskArn' --output text)
shred -u /tmp/ov.json
aws ecs wait tasks-stopped --cluster muktasabat --tasks $T
aws ecs describe-tasks --cluster muktasabat --tasks $T --query 'tasks[0].containers[0].exitCode' --output text
sleep 5
aws logs filter-log-events --log-group-name /muktasabat/app --log-stream-name-prefix api/api/${T##*/} --query 'events[].message' --output text | tr '\t' '\n' | grep -E "password_set|Error|Traceback" | head -5
