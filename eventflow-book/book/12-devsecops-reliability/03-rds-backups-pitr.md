# Phase 12 • Page 12.3 — RDS Automated Backups & PITR Restore Drill

> **Goal:** Configure 14-day automated backups on EventFlow's Amazon RDS PostgreSQL 16 database (`us-east-1`), execute a live Point-in-Time Recovery (PITR) restore drill into a fresh instance, and verify RPO/RTO targets.

## At a glance

**Point-in-Time Recovery (PITR)** creates a separate database from retained backups and transaction logs at a chosen time. **RPO** (Recovery Point Objective) is how much recent data loss is acceptable; **RTO** (Recovery Time Objective) is how long recovery may take. The drill below restores a new instance; it is not a production restore or cutover.

Restoring an RDS instance consumes time and incurs AWS charges. Before running the script, verify the AWS account and `us-east-1` region, the source identifier, the restore time, and the expected destination/network settings. Keep the drill isolated from production traffic and credentials. Validate the restored data before deleting only the drill instance; never substitute the source identifier in the deletion command.

The retention setting and `LatestRestorableTime` provide evidence about backup configuration and the available restore window. A successful restore proves that RDS can create that restored instance and that the selected checks pass; it does not prove every application workflow, production network cutover, or recovery within the full stated RTO.

---

## Mental Model / Visual Diagram

RDS retains automated snapshots and PostgreSQL write-ahead log (WAL) data so a restore can replay database changes to a selected point. `LatestRestorableTime` is the latest timestamp RDS currently says it can restore to; it can lag behind the present. The `T - 2 min` selection leaves a margin before that reported limit.

```text
eventflow-prod-pg (RDS PG16, us-east-1, Multi-AZ)
   ├── Daily automated snapshot (03:00–04:00 UTC, 14-day retention)
   └── Continuous WAL archive every ~5 min ──▶ S3 (AWS managed)
                                                    │
                    Accidental DROP/DELETE at T ────┤
                                                    ▼
              restore-db-instance-to-point-in-time (T - 2 min)
                                                    │
                                                    ▼
              eventflow-prod-pg-pitr-drill (new isolated instance)
                   └── verify row count + seat uniqueness ──▶ delete drill DB
```

| Reliability Metric | EventFlow Target | Mechanism | Measured Drill Target |
| --- | --- | --- | --- |
| RPO (Recovery Point Objective) | `≤ 5 minutes` | Continuous PostgreSQL WAL archive to S3 | Confirm `LatestRestorableTime` lag `< 5 min` |
| RTO (Recovery Time Objective) | `≤ 20 minutes` | Automated PITR restore + DNS/Secret cutover | Timed stopwatch from CLI call to `available` |
| Backup Retention | `14 days` | RDS automated snapshots | `BackupRetentionPeriod == 14` |
| Protection Against Accidental Delete | Enabled | `deletion_protection = true` + `skip_final_snapshot = false` | Tested via Terraform plan |

---

## Hands-On Implementation

### 1. Terraform Backup & Protection Settings (`infra/modules/rds/main.tf`)

```hcl
resource "aws_db_instance" "eventflow_pg" {
  identifier                      = "eventflow-prod-pg"
  engine                          = "postgres"
  engine_version                  = "16.4"
  instance_class                  = "db.t4g.medium"
  allocated_storage               = 50
  max_allocated_storage           = 200
  storage_type                    = "gp3"
  storage_encrypted               = true
  multi_az                        = true
  publicly_accessible             = false

  # Backup & PITR durability
  backup_retention_period         = 14
  backup_window                   = "03:00-04:00"
  maintenance_window              = "sun:04:30-sun:05:30"
  copy_tags_to_snapshot           = true
  delete_automated_backups        = false
  deletion_protection             = true
  skip_final_snapshot             = false
  final_snapshot_identifier       = "eventflow-prod-pg-final-${formatdate("YYYYMMDD-hhmm", timestamp())}"

  tags = {
    Project     = "EventFlow"
    Environment = "prod"
    ManagedBy   = "terraform"
  }
}
```

### 2. Automated Point-in-Time Recovery Drill Script (`scripts/rds-pitr-drill.sh`)

Run this quarterly in `us-east-1` into a **new isolated instance** (`eventflow-prod-pg-pitr-drill`) so production is never touched.

The script reads the source's latest restorable timestamp, asks RDS to create a separately named instance, then waits until RDS reports it `available`. Review the derived restore time and instance identifier before executing. The restore is a stateful, billable cloud operation; the final printed deletion command is destructive. Run it only after verifying the SQL checks and confirming that the identifier is the drill instance, not `eventflow-prod-pg`.

```bash
#!/usr/bin/env bash
set -Eeuo pipefail

REGION="us-east-1"
SRC_ID="eventflow-prod-pg"
DRILL_ID="eventflow-prod-pg-pitr-drill-$(date -u +%Y%m%d%H%M)"
START_EPOCH="$(date +%s)"

echo "[1/4] Fetching LatestRestorableTime for ${SRC_ID} (${REGION})..."
RESTORE_TIME="$(aws rds describe-db-instances \
  --region "${REGION}" \
  --db-instance-identifier "${SRC_ID}" \
  --query 'DBInstances[0].LatestRestorableTime' \
  --output text)"
echo "LatestRestorableTime: ${RESTORE_TIME}"

# Restore 2 minutes before latest restorable timestamp
TARGET_TIME="$(date -u -d "${RESTORE_TIME} - 2 minutes" +%Y-%m-%dT%H:%M:%SZ)"
echo "[2/4] Starting PITR restore -> ${DRILL_ID} at ${TARGET_TIME}"

aws rds restore-db-instance-to-point-in-time \
  --region "${REGION}" \
  --source-db-instance-identifier "${SRC_ID}" \
  --target-db-instance-identifier "${DRILL_ID}" \
  --restore-time "${TARGET_TIME}" \
  --db-instance-class db.t4g.small \
  --no-multi-az \
  --no-publicly-accessible \
  --tags Key=Purpose,Value=pitr-drill Key=Project,Value=EventFlow >/dev/null

echo "[3/4] Waiting for ${DRILL_ID} to reach 'available'..."
aws rds wait db-instance-available \
  --region "${REGION}" \
  --db-instance-identifier "${DRILL_ID}"

END_EPOCH="$(date +%s)"
RTO_MIN="$(( (END_EPOCH - START_EPOCH) / 60 ))"
DRILL_HOST="$(aws rds describe-db-instances \
  --region "${REGION}" \
  --db-instance-identifier "${DRILL_ID}" \
  --query 'DBInstances[0].Endpoint.Address' \
  --output text)"

echo "[4/4] Drill DB ready: ${DRILL_HOST} (Measured RTO: ${RTO_MIN} min)"
echo "Next: verify row counts & delete drill instance:"
echo "  psql \"postgresql://eventflow_ro@${DRILL_HOST}:5432/eventflow?sslmode=require\" -c \"SELECT count(*) FROM bookings;\""
echo "  aws rds delete-db-instance --region ${REGION} --db-instance-identifier ${DRILL_ID} --skip-final-snapshot"
```

### 3. Data-Integrity Check Query Against the Restored Instance

This query reports row counts and counts duplicate confirmed/ready event-seat pairs. It helps detect missing rows or a violation of that specific seat uniqueness condition; it does not compare all tables with production or validate application behavior.

```sql
SELECT
  (SELECT count(*) FROM events)   AS total_events,
  (SELECT count(*) FROM bookings) AS total_bookings,
  (SELECT count(*) FROM (
      SELECT event_id, seat_id FROM bookings
      WHERE status IN ('confirmed', 'ready')
      GROUP BY event_id, seat_id HAVING count(*) > 1
  ) dup) AS duplicate_seat_conflicts;
```

---

## Verification Checklist

The first command inspects selected source-instance settings and the most recent restorable time. The drill then measures elapsed time from before the AWS restore request until the instance becomes `available`. That is an instance-readiness measurement, not an end-to-end recovery measurement including connection setup, application validation, or DNS/secret cutover.

```bash
aws rds describe-db-instances \
  --region us-east-1 \
  --db-instance-identifier eventflow-prod-pg \
  --query 'DBInstances[0].{Retention:BackupRetentionPeriod,MultiAZ:MultiAZ,Encrypted:StorageEncrypted,DelProtect:DeletionProtection,LatestRestore:LatestRestorableTime}' \
  --output table
bash scripts/rds-pitr-drill.sh
```

**Expected output:**

```text
------------------------------------------------------------------------------------------------
|                                      DescribeDBInstances                                     |
+------------+---------------------+----------+------------+-----------------------------------+
| DelProtect |      Encrypted      | MultiAZ  | Retention  |           LatestRestore           |
+------------+---------------------+----------+------------+-----------------------------------+
|  True      |  True               |  True    |  14        |  2026-12-29T10:35:00+00:00        |
+------------+---------------------+----------+------------+-----------------------------------+
[1/4] Fetching LatestRestorableTime for eventflow-prod-pg (us-east-1)...
[4/4] Drill DB ready: eventflow-prod-pg-pitr-drill-202612291038.abc123.us-east-1.rds.amazonaws.com (Measured RTO: 11 min)
```

After the instance is available, connect only using the approved drill access path, run the data-integrity query, record the measured recovery point and duration, and confirm the result meets the team's criteria. If the instance does not become available, inspect the AWS CLI error and RDS events before retrying; check account, region, restore timestamp, permissions, quotas, and available networking. Do not delete or modify the source while troubleshooting.

---

## Production Gotchas

1. **PITR restores into the default VPC security group, blocking app pods.**
   - *Symptom:* Restored instance finishes in 11 minutes, yet `booking-api` times out connecting to `:5432`.
   - *Fix:* After PITR, explicitly attach the production RDS security group and DB subnet group via `modify-db-instance` (or specify `--db-subnet-group-name` during restore).
2. **Forgetting to delete drill databases.**
   - *Symptom:* Monthly AWS bill doubles from forgotten `pitr-drill-*` RDS instances left running in `us-east-1`.
   - *Fix:* Always tag drill instances `Purpose=pitr-drill` and delete them immediately after SQL verification (`--skip-final-snapshot`).
3. **Confusing `timestamp()` inside Terraform `final_snapshot_identifier`.**
   - *Symptom:* Every `terraform plan` shows a constant in-place diff on `final_snapshot_identifier`.
   - *Fix:* Use a static snapshot name prefix per environment (`eventflow-prod-pg-final`) or `lifecycle { ignore_changes = [final_snapshot_identifier] }` in long-lived Terraform stacks.

## Takeaways

- Backups are useful only when restore procedures are rehearsed and the restored data is checked.
- Keep the drill database isolated, label it, and delete only that temporary instance after verification.
- Report the exact recovery point and what the timing includes; do not overstate a successful instance restore as a complete application recovery.
