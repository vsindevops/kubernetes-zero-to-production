#!/usr/bin/env bash
# Apply every lesson's solution/ in order on the current cluster, check that
# the app answers through kubectl port-forward, then delete it again.
set -euo pipefail
cd "$(dirname "$0")/../.."
port=${PORT:-4400}

for lesson in lesson-[0-9][0-9]-*/; do
  lesson=${lesson%/}
  echo "== $lesson"
  # Decide what to check from what this lesson applied, never from what the
  # cluster happens to hold. (Lessons that add Services or a Gateway will need
  # their own entry point here.)
  objects=$(kubectl apply -f "$lesson/solution/" -o name)
  echo "$objects"
  if grep -qx 'deployment.apps/scoreboard' <<<"$objects"; then
    kubectl rollout status deployment/scoreboard --timeout=300s
    target=deployment/scoreboard
  elif grep -qx 'pod/scoreboard' <<<"$objects"; then
    kubectl wait --for=condition=Ready pod/scoreboard --timeout=300s
    target=pod/scoreboard
  else
    echo "FAILED   $lesson: solution/ has no pod/scoreboard or deployment.apps/scoreboard"
    exit 1
  fi
  echo "checking $target"
  kubectl port-forward "$target" "$port:8080" >/dev/null 2>&1 &
  forward=$!
  answered=0
  for _ in $(seq 1 30); do
    if curl -fsS "localhost:$port/api/score" 2>/dev/null | grep -q '"served_by"'; then
      answered=1
      break
    fi
    sleep 2
  done
  kill "$forward"
  wait "$forward" 2>/dev/null || true
  kubectl delete -f "$lesson/solution/" --wait=true
  if [ "$answered" = 1 ]; then
    echo "ok       $lesson: the app answers"
  else
    echo "FAILED   $lesson: the app did not answer in 60 seconds"
    exit 1
  fi
done
