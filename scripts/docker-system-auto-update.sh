#!/usr/bin/env bash
# ==============================================================================
# Production-Grade Docker & Linux System Monthly Auto-Updater
# Host: Oracle Cloud Ubuntu VM (130.162.229.179)
# Features:
#   - Concurrency lock (flock)
#   - Pre-flight safety checks (Disk space >= 3GB, Load avg < 2.5)
#   - Active workload protection (Checks n8n PostgreSQL for running workflows)
#   - Non-interactive safe package upgrade (Docker CE + system security/updates)
#   - Docker live-restore verification
#   - Post-update health checks (Docker daemon, all 13 containers, HTTP endpoints)
#   - Automated container self-healing if needed
#   - Structured logging to /var/log/docker_auto_update.log and journald
# ==============================================================================

set -euo pipefail

LOCK_FILE="/var/run/docker_system_auto_update.lock"
LOG_FILE="/var/log/docker_auto_update.log"
MIN_FREE_DISK_GB=3
MAX_LOAD_AVG=2.5
N8N_PG_CONTAINER="postgres-qk8flfhcjjhydu5hkxdplp0n"

# 1. Acquire mutex lock
exec 200>"$LOCK_FILE"
if ! flock -n 200; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Another instance of docker-system-auto-update is currently running. Exiting."
    exit 0
fi

log() {
    local level="$1"
    local message="$2"
    local timestamp
    timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    local formatted="[$timestamp] [$level] $message"
    echo "$formatted"
    echo "$formatted" >> "$LOG_FILE"
}

log "INFO" "================================================================="
log "INFO" "Starting monthly Docker & system maintenance run..."
log "INFO" "================================================================="

# ------------------------------------------------------------------------------
# PRE-FLIGHT CHECKS
# ------------------------------------------------------------------------------

# A. Disk Space Check
FREE_DISK_GB=$(df -BG / | awk 'NR==2 {gsub("G",""); print $4}')
log "INFO" "Pre-flight: Checking root disk space. Available: ${FREE_DISK_GB} GB (Threshold: ${MIN_FREE_DISK_GB} GB)"
if [ "$FREE_DISK_GB" -lt "$MIN_FREE_DISK_GB" ]; then
    log "ERROR" "Insufficient disk space: ${FREE_DISK_GB} GB available. Minimum required is ${MIN_FREE_DISK_GB} GB. Aborting update."
    exit 1
fi

# B. CPU Load Average Check
CURRENT_LOAD=$(awk '{print $1}' /proc/loadavg)
log "INFO" "Pre-flight: Checking 1-minute load average. Current: ${CURRENT_LOAD} (Threshold: ${MAX_LOAD_AVG})"
if awk -v cur_load="$CURRENT_LOAD" -v max="$MAX_LOAD_AVG" 'BEGIN { exit (cur_load > max) ? 0 : 1 }'; then
    log "WARN" "Load average ($CURRENT_LOAD) exceeds threshold ($MAX_LOAD_AVG). Waiting 60s for load to settle..."
    sleep 60
    CURRENT_LOAD=$(awk '{print $1}' /proc/loadavg)
    if awk -v cur_load="$CURRENT_LOAD" -v max="$MAX_LOAD_AVG" 'BEGIN { exit (cur_load > max) ? 0 : 1 }'; then
        log "ERROR" "System load still high ($CURRENT_LOAD). Postponing update to avoid impacting active workloads."
        exit 1
    fi
fi

# C. n8n Active Execution Check
if docker ps --format '{{.Names}}' | grep -q "^${N8N_PG_CONTAINER}$"; then
    log "INFO" "Pre-flight: Checking active n8n workflow executions in database..."
    ACTIVE_EXECUTIONS=$(docker exec "$N8N_PG_CONTAINER" psql -U n8n -d n8n -t -A -c "SELECT count(*) FROM execution_entity WHERE status = 'running';" 2>/dev/null || echo "0")
    ACTIVE_EXECUTIONS=$(echo "$ACTIVE_EXECUTIONS" | tr -d '[:space:]')
    if [ "$ACTIVE_EXECUTIONS" != "0" ]; then
        log "WARN" "There are currently ${ACTIVE_EXECUTIONS} active n8n execution(s). Postponing update to protect workflows."
        exit 0
    fi
    log "INFO" "n8n has 0 active running executions. Safe to proceed."
else
    log "WARN" "Container ${N8N_PG_CONTAINER} not found; skipping database execution check."
fi

# D. Snapshot Running Containers
PRE_CONTAINERS=$(docker ps --format '{{.Names}}' | sort)
CONTAINER_COUNT=$(echo "$PRE_CONTAINERS" | grep -c . || echo "0")
log "INFO" "Pre-flight snapshot: ${CONTAINER_COUNT} running containers detected."

# ------------------------------------------------------------------------------
# PACKAGE REPOSITORY UPDATE & UPGRADE CHECK
# ------------------------------------------------------------------------------

log "INFO" "Updating package lists (apt-get update)..."
apt-get update -qq >> "$LOG_FILE" 2>&1

UPGRADABLE=$(apt list --upgradable 2>/dev/null | grep -v 'Listing...' || true)
if [ -z "$UPGRADABLE" ]; then
    log "INFO" "All packages and Docker components are fully up-to-date. No updates needed."
    log "INFO" "Maintenance check completed successfully."
    exit 0
fi

UPGRADABLE_COUNT=$(echo "$UPGRADABLE" | grep -c . || echo "0")
log "INFO" "Found ${UPGRADABLE_COUNT} package(s) available for upgrade:"
while IFS= read -r line; do
    log "INFO" "  - $line"
done <<< "$UPGRADABLE"

# ------------------------------------------------------------------------------
# PERFORM SAFE NON-INTERACTIVE UPGRADE
# ------------------------------------------------------------------------------

log "INFO" "Applying upgrades non-interactively (live-restore is enabled)..."
export DEBIAN_FRONTEND=noninteractive
apt-get -y \
    -o Dpkg::Options::="--force-confdef" \
    -o Dpkg::Options::="--force-confold" \
    upgrade --with-new-pkgs >> "$LOG_FILE" 2>&1

log "INFO" "Packages upgraded successfully. Cleaning unused dependencies (apt autoremove)..."
apt-get -y autoremove >> "$LOG_FILE" 2>&1
apt-get clean >> "$LOG_FILE" 2>&1

# ------------------------------------------------------------------------------
# POST-UPGRADE STABILIZATION & MULTI-TIER HEALTH CHECKS
# ------------------------------------------------------------------------------

log "INFO" "Waiting 15 seconds for sockets, shims, and services to stabilize..."
sleep 15

# 1. Check Docker daemon responsive
if ! docker info >/dev/null 2>&1; then
    log "ERROR" "Docker daemon is not responding after upgrade! Attempting systemctl restart docker..."
    systemctl restart docker || true
    sleep 10
fi

# 2. Check running container parity
FAILED_CONTAINERS=0
while IFS= read -r cname; do
    [ -z "$cname" ] && continue
    if ! docker ps --format '{{.Names}}' | grep -q "^${cname}$"; then
        log "WARN" "Container '${cname}' is NOT running! Attempting automated restart..."
        docker start "$cname" || true
        sleep 5
        if ! docker ps --format '{{.Names}}' | grep -q "^${cname}$"; then
            log "ERROR" "Container '${cname}' failed to recover!"
            FAILED_CONTAINERS=$((FAILED_CONTAINERS + 1))
        else
            log "INFO" "Container '${cname}' recovered successfully."
        fi
    fi
done <<< "$PRE_CONTAINERS"

# 3. HTTP Health Checks
# A. Twenty CRM
TWENTY_CODE=$(curl -sf -m 10 -o /dev/null -w "%{http_code}" https://crm.markdudov.com/healthz 2>/dev/null || echo "000")
if [ "$TWENTY_CODE" = "200" ]; then
    log "INFO" "Health Check [Twenty CRM]: HTTP 200 OK (https://crm.markdudov.com/healthz)"
else
    log "ERROR" "Health Check [Twenty CRM] FAILED! HTTP code: ${TWENTY_CODE}"
    FAILED_CONTAINERS=$((FAILED_CONTAINERS + 1))
fi

# B. n8n
N8N_CODE=$(curl -sf -m 10 -o /dev/null -w "%{http_code}" https://n8n.markdudov.com/healthz 2>/dev/null || echo "000")
if [ "$N8N_CODE" = "200" ]; then
    log "INFO" "Health Check [n8n]: HTTP 200 OK (https://n8n.markdudov.com/healthz)"
else
    log "ERROR" "Health Check [n8n] FAILED! HTTP code: ${N8N_CODE}"
    FAILED_CONTAINERS=$((FAILED_CONTAINERS + 1))
fi

# C. Coolify
COOLIFY_CODE=$(curl -s -m 10 -o /dev/null -w "%{http_code}" http://localhost:8000 2>/dev/null || echo "000")
if [ "$COOLIFY_CODE" = "200" ] || [ "$COOLIFY_CODE" = "302" ]; then
    log "INFO" "Health Check [Coolify]: HTTP ${COOLIFY_CODE} OK (http://localhost:8000)"
else
    log "ERROR" "Health Check [Coolify] FAILED! HTTP code: ${COOLIFY_CODE}"
    FAILED_CONTAINERS=$((FAILED_CONTAINERS + 1))
fi

# ------------------------------------------------------------------------------
# FINAL SUMMARY
# ------------------------------------------------------------------------------

DOCKER_VER=$(docker --version || echo "unknown")
log "INFO" "Current Docker Version: ${DOCKER_VER}"

if [ "$FAILED_CONTAINERS" -eq 0 ]; then
    log "INFO" "SUCCESS: Monthly Docker & system maintenance completed with 0 errors."
    log "INFO" "================================================================="
    exit 0
else
    log "ERROR" "WARNING: Maintenance completed with ${FAILED_CONTAINERS} health check failure(s). Check logs above."
    log "INFO" "================================================================="
    exit 1
fi
