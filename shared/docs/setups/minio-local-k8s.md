# MinIO for local Kubernetes

Cartord includes a single-node MinIO chart at `k8s/charts/minio`. Enable it with `k8s/values-local.yaml`, applied after the existing development values. MinIO is disabled in the umbrella chart defaults, so the normal EKS values sequence continues to use S3.

The chart uses the same pinned MinIO and client images as Docker Compose. It creates:

- A one-replica StatefulSet with a 5 GiB persistent volume claim.
- A ClusterIP service exposing the S3 API on port 9000 and console on port 9001.
- A Secret containing the local MinIO credentials, unless an existing Secret is configured.
- An initialization Job that waits for MinIO, creates `product-images` if needed, and enables anonymous downloads. Uploads still require credentials or a presigned URL.

The Job runs again on Helm upgrades and is safe to repeat. Completed Jobs expire after ten minutes. StatefulSet PVCs are retained by Kubernetes when the release is uninstalled; reinstalling with the same release and resource names can reuse the data.

## Install with the local application

Use your local Kubernetes context and the existing `cartord-secrets` application Secret. The cluster needs a default StorageClass; alternatively, set `minio.persistence.storageClass` to your local class name.

From the repository root:

```powershell
kubectl config current-context
helm lint ./k8s -f k8s/values-dev.yaml -f k8s/values-local.yaml
helm upgrade --install cartord ./k8s --namespace cartord --create-namespace -f k8s/values-dev.yaml -f k8s/values-local.yaml --wait --wait-for-jobs --timeout 10m
```

This installs the full application and the dependencies enabled by `values-dev.yaml`. To install only MinIO in an existing local namespace:

```powershell
helm upgrade --install cartord-minio ./k8s/charts/minio --namespace cartord --create-namespace --set fullnameOverride=minio --wait --wait-for-jobs --timeout 5m
```

Choose either umbrella ownership or standalone ownership for MinIO; do not install both with the same resource names. A standalone install provisions storage only; auth and inventory still need the environment settings shown in `values-local.yaml`.

## Browser access

Keep this command running in a terminal:

```powershell
kubectl port-forward --namespace cartord svc/minio 9100:9000 9101:9001
```

- S3 API and image URLs: `http://localhost:9100`
- Console: `http://localhost:9101`
- Local development credentials: username `cartord`, password `cartord-local-password`

Ports 9100 and 9101 are also used by Docker Compose's MinIO. Free those ports before forwarding, or choose different local ports and update the browser endpoint values accordingly. Do not rewrite the hostname of an already generated presigned upload URL; generate a new URL after changing the configuration.

The local overlay explicitly configures:

| Setting | Value / purpose |
| --- | --- |
| MinIO service | `http://minio:9000`, reachable by pods in the namespace |
| Inventory `productImages.endpoint` | Internal MinIO service URL |
| Inventory `productImages.publicEndpoint` | `http://localhost:9100` for browser upload signatures and image URLs |
| Auth `MINIO_ENDPOINT` | Internal MinIO service URL |
| Auth `MINIO_PRESIGN_ENDPOINT` / `MINIO_PUBLIC_ENDPOINT` | `http://localhost:9100` for browser uploads and profile images |
| Credentials | Explicit Secret references to `minio-credentials`, overriding similarly named entries from `cartord-secrets` |
| Bucket | `product-images` |

Auth's default chart settings leave `PROFILE_PICTURE_S3_BUCKET` empty. The local overlay also explicitly clears inventory's `PRODUCT_IMAGE_S3_BUCKET`, selecting MinIO instead of S3. Do not combine `values-local.yaml` with `values-eks.yaml`.

If your frontend uses another origin, update both `minio.corsOrigins` and `inventory-service.productImages.corsOrigins`. The defaults include localhost and 127.0.0.1 on ports 8081 and 5173. MinIO uses the server-level `MINIO_API_CORS_ALLOW_ORIGIN` setting; see the [MinIO configuration reference](https://github.com/minio/minio/blob/master/docs/config/README.md).

## Credentials and persistence overrides

The included credentials are for local development. To supply your own Secret, create it with keys `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY`, then set `minio.auth.existingSecret`. Update the auth and inventory `extraEnv` Secret references in the local overlay to the same Secret name.

Changing `minio.fullnameOverride` also requires updating the application endpoint and Secret references. Changing `minio.bucket.name` requires updating auth's `MINIO_BUCKET` and inventory's `productImages.bucket`.

Set persistence size and storage class before the first install. Changing the StatefulSet claim template later is not a supported volume-resize procedure.

## Verify

### Local volume permissions

The local overlay enables `minio.volumePermissions.enabled`. A root init container
uses the pinned MinIO image to set ownership of the mounted data directory to
`1001:1001` and grant its owner read/write access (and directory traversal).
MinIO itself continues to run as user `1001`. This preserves existing files and
addresses startup errors such as `.root_user: Permission denied` on local volumes.
The option defaults to disabled outside the local overlay. Recursive permission
repair may take longer on large volumes and requires the cluster to allow a root
init container.

After upgrading the existing release, inspect the repair and startup:

```powershell
kubectl --context=dev logs minio-0 -n cartord -c volume-permissions
kubectl --context=dev rollout status statefulset/minio -n cartord --timeout=180s
```

```powershell
kubectl get pods,svc,pvc,jobs --namespace cartord -l app.kubernetes.io/name=minio
kubectl rollout status statefulset/minio --namespace cartord
kubectl logs job/minio-bucket-1 --namespace cartord
Invoke-WebRequest http://localhost:9100/minio/health/ready
```

The bucket Job suffix is the Helm release revision, so it can be greater than `1`. A completed Job may already have been removed by its TTL.

After forwarding the API port, upload a product or profile image through Cartord and open the resulting URL. The URL should use `localhost:9100/product-images/...`; a URL containing `minio:9000` would be unreachable from a normal desktop browser.

Rendering and linting validate the chart without deploying it. A real deployment is still needed to verify the cluster's StorageClass, image pulling, and browser access.
