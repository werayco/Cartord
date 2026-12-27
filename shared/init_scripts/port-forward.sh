#!/usr/bin/env bash
set -euo pipefail

namespace=cartord
context=
skip_minio=false
usage() {
  echo "Usage: bash $0 [--namespace NAME] [--context NAME] [--skip-minio]"
}
while (($#)); do
  case "$1" in
    --namespace|--context)
      if (($# < 2)) || [[ -z "$2" ]]; then
        echo "Missing value for $1" >&2; exit 2
      fi
      if [[ "$1" == --namespace ]]; then namespace=$2; else context=$2; fi
      shift 2
      ;;
    --skip-minio) skip_minio=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done
command -v kubectl >/dev/null || { echo 'kubectl must be on PATH.' >&2; exit 1; }
if [[ -z "$context" ]]; then context=$(kubectl config current-context); fi
[[ -n "$context" ]] || { echo 'No Kubernetes context selected.' >&2; exit 1; }
common=(--context "$context" --namespace "$namespace")
services=(frontend-service auth-service inventory-service notification-service order-service payment-service search-service ai-service)
ports=(8081:80 9001:9001 9002:9002 9003:9003 9004:9004 9005:9005 9007:9007 9000:9000)
if [[ "$skip_minio" == false ]]; then
  services+=(minio)
  ports+=(9100:9000)
fi

for service in "${services[@]}"; do
  kubectl "${common[@]}" get service "$service" -o name
done

pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
  echo 'Port forwarding stopped.'
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Forwarding services from context '$context', namespace '$namespace'."
for i in "${!services[@]}"; do
  mappings=("${ports[$i]}")
  if [[ "${services[$i]}" == minio ]]; then mappings+=(9101:9001); fi
  kubectl "${common[@]}" port-forward --address=127.0.0.1 "svc/${services[$i]}" "${mappings[@]}" &
  pids+=("$!")
done
echo 'Frontend: http://localhost:8081'
echo 'Wait for the Forwarding messages. Press Ctrl+C to stop all forwards.'

while true; do
  for i in "${!pids[@]}"; do
    if ! kill -0 "${pids[$i]}" 2>/dev/null; then
      echo "Forward for ${services[$i]} stopped. Check the output above and rerun this script." >&2
      exit 1
    fi
  done
  sleep 1
done
