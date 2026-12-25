kubectl --context=dev -n cartord scale deployment grafana --replicas=1
kubectl --context=dev -n cartord scale deployment jaeger --replicas=1
kubectl --context=dev -n cartord scale deployment prometheus --replicas=1
kubectl --context=dev -n cartord scale deployment cartord-glitchtip-web --replicas=1
