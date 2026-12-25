{{- define "cartord.minio.fullname" -}}
{{- default (printf "%s-minio" .Release.Name) .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- define "cartord.minio.labels" -}}
app.kubernetes.io/name: minio
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
{{- define "cartord.minio.secret" -}}
{{- default (printf "%s-credentials" (include "cartord.minio.fullname" .)) .Values.auth.existingSecret -}}
{{- end -}}
