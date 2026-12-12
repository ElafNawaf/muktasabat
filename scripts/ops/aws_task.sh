#!/usr/bin/env bash
# Read-only status of the demo stack (new.muktasabat.com): stack state, service events,
# stopped-task reasons and recent error lines. Prints no secrets or personal data.
set -uo pipefail
R=ap-south-1
echo "== stack"; aws cloudformation describe-stacks --stack-name muktasabat --query 'Stacks[0].[StackStatus,StackStatusReason]' --output text
aws cloudformation describe-stack-events --stack-name muktasabat --max-items 12 --query 'StackEvents[].[Timestamp,LogicalResourceId,ResourceStatus,ResourceStatusReason]' --output text | cut -c1-220
echo "== service"; aws ecs describe-services --cluster muktasabat --services muktasabat --query 'services[0].[runningCount,desiredCount,pendingCount,taskDefinition]' --output text
aws ecs describe-services --cluster muktasabat --services muktasabat --query 'services[0].deployments[].[status,rolloutState,runningCount,desiredCount,failedTasks,rolloutStateReason]' --output text
aws ecs describe-services --cluster muktasabat --services muktasabat --query 'services[0].events[:10].[createdAt,message]' --output text | cut -c1-240
echo "== stopped tasks"
ST=$(aws ecs list-tasks --cluster muktasabat --desired-status STOPPED --query 'taskArns[:6]' --output text)
[ -n "$ST" ] && aws ecs describe-tasks --cluster muktasabat --tasks $ST --query 'tasks[].[group,stoppedAt,stoppedReason,containers[].[name,exitCode,reason]]' --output text | cut -c1-240
echo "== target health"
TG=$(aws elbv2 describe-target-groups --query "TargetGroups[?contains(TargetGroupName,'mukta')].TargetGroupArn" --output text)
for t in $TG; do echo "${t##*/}"; aws elbv2 describe-target-health --target-group-arn $t --query 'TargetHealthDescriptions[].[Target.Id,TargetHealth.State,TargetHealth.Reason,TargetHealth.Description]' --output text; done
echo "== recent errors (30 min)"
aws logs filter-log-events --log-group-name /muktasabat/app --start-time $(( ($(date +%s) - 1800) * 1000 )) --query 'events[].[logStreamName,message]' --output text \
 | grep -iE "error|traceback|exception|fatal|refusing|killed|exit" | sed -E 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+/<email>/g; s/postgresql:\/\/[^ ]+/<db>/g' | tail -30 | cut -c1-260
echo "== seed output"
aws logs filter-log-events --log-group-name /muktasabat/app --log-stream-name-prefix api/api --start-time $(( ($(date +%s) - 3600) * 1000 )) --query 'events[].message' --output text | tr '\t' '\n' | grep -E "^  [a-z_]+: |Demo data|password_set" | tail -20
for u in /ar/login /api/site/settings; do curl -s -o /dev/null -m 20 -w "new.muktasabat.com$u -> %{http_code}\n" "https://new.muktasabat.com$u"; done
