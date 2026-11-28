#!/usr/bin/env bash
# Actividad 2 - SAST con SonarQube (Community Edition en Docker).
# 1) Levantar el servidor (una vez):
#      docker run -d --name sonarqube -p 9000:9000 sonarqube:community
#    Entrar a http://localhost:9000 (admin/admin -> cambiar clave)
#    Crear proyecto "dulcearte" (Manually) y generar un token.
# 2) Analizar el código:
#      SONAR_TOKEN=xxxx bash scripts/sonar_scan.sh            (parámetros -D extra opcionales)
set -euo pipefail
: "${SONAR_TOKEN:?Define SONAR_TOKEN con el token generado en SonarQube}"
SONAR_URL="${SONAR_URL:-http://host.docker.internal:9000}"
docker run --rm --add-host=host.docker.internal:host-gateway \
    -e SONAR_HOST_URL="$SONAR_URL" -e SONAR_TOKEN="$SONAR_TOKEN" \
    -v "$(pwd):/usr/src" sonarsource/sonar-scanner-cli "$@"
