#!/usr/bin/env bash
# Actividad 2 - DAST con OWASP ZAP Baseline (exploración pasiva, no ataca la app).
# Requiere Docker. Ejecutar SOLO contra tus propias URLs (entorno autorizado).
#
#   bash scripts/zap_baseline.sh http://IP_FRONTEND
#   bash scripts/zap_baseline.sh https://TU_ID.execute-api.us-east-1.amazonaws.com/api/docs/
set -euo pipefail
OBJETIVO="${1:?Uso: zap_baseline.sh <url>}"
NOMBRE="${2:-zap_$(date +%Y%m%d_%H%M)}"
mkdir -p reportes
docker run --rm -v "$(pwd)/reportes:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable \
    zap-baseline.py -t "$OBJETIVO" -r "${NOMBRE}.html" -J "${NOMBRE}.json" -I
echo "Reporte: reportes/${NOMBRE}.html"
