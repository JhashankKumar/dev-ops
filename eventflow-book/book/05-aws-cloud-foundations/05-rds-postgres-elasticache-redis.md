# Phase 05 • Page 5.5 — RDS PostgreSQL 16 & ElastiCache Redis 7

> **Goal:** Deploy managed PostgreSQL 16 (`:5432`) and Redis 7 (`:6379`) inside EventFlow's isolated data subnets (`10.0.20.0/24`, `10.0.21.0/24`), locked to `sg-eks-nodes`, encrypted at rest, and verified from inside the VPC.

## Before You Begin

Use a sandbox AWS account you control, confirm the active account and `us-east-1` region, and complete Pages 5.2 and 5.3 first. These commands do not specify `--profile`, so make sure the AWS CLI's default profile is the intended account; setting `AWS_DEFAULT_REGION` selects a region, not an account. The commands depend on the data subnet IDs (`DATA_A`, `DATA_B`) and the data-tier Security Group IDs (`SG_RDS`, `SG_REDIS`) created there. You need AWS CLI permissions for RDS, ElastiCache, Secrets Manager, and the VPC smoke-test environment; the smoke tests also need `psql`, `redis-cli`, and `jq` on a host inside the VPC with network access to the data tier.

RDS and ElastiCache instances incur ongoing compute and storage charges even when idle; the example instance classes are for development, not a no-cost setup. Review current pricing, backups, retention, and deletion implications before creating them. Never make these data services public to work around a connectivity issue, and do not run the development commands against production resources.

## Key Terms

- **Amazon RDS:** AWS's managed relational database service. It runs PostgreSQL while AWS handles underlying database infrastructure tasks.
- **Amazon ElastiCache:** AWS's managed in-memory cache service. This EventFlow example uses Redis for short-lived seat locks and queued ticket jobs.
- **Subnet group:** A set of subnets that tells RDS or ElastiCache where in the VPC it may place a resource.
- **Security Group:** A stateful network firewall attached to the service. Here, database and cache access is restricted by the rules created in Page 5.3.
- **Secrets Manager:** AWS's service for storing and retrieving secret values such as database credentials.
- **Encryption at rest / in transit:** Protection for stored data / data moving over a network connection.
- **TLS:** The protocol used to encrypt a network connection. This page requires TLS for the Redis smoke tests and requests PostgreSQL TLS with `sslmode=require`.
- **Replication group:** An ElastiCache Redis deployment unit that groups its cache nodes and provides endpoint information; the example queries its primary endpoint.
- **Multi-AZ:** A deployment spread across multiple Availability Zones to improve availability if one zone has a failure.

---

## Mental Model / Visual Diagram

```text
[EKS Pod: booking-api :4000] ──┬──[:5432 TLS]──▶ [RDS PostgreSQL 16] (Data A primary / Data B Multi-AZ standby)
                               └──[:6379 TLS]──▶ [ElastiCache Redis 7] (seat_lock:* + ticket:jobs queue)
[EKS Pod: ticket-worker :5000] ┼──[:6379 TLS]──▶ BRPOP ticket:jobs
                               └──[:5432 TLS]──▶ UPDATE bookings SET qr_status = 'issued'
             (publicly_accessible = false · Zero route to 0.0.0.0/0 · Secrets Manager credentials)
```

---

## Hands-On Implementation

### 1. Create DB & Cache Subnet Groups (Isolated Data Tier Only)

These subnet groups constrain the managed services to the two data subnets, rather than the public or application tier.

```bash
export AWS_DEFAULT_REGION="us-east-1"

aws rds create-db-subnet-group \
  --db-subnet-group-name eventflow-db-subnets \
  --db-subnet-group-description "Isolated data subnets for EventFlow RDS PostgreSQL 16" \
  --subnet-ids "$DATA_A" "$DATA_B" \
  --tags Key=Project,Value=eventflow

aws elasticache create-cache-subnet-group \
  --cache-subnet-group-name eventflow-redis-subnets \
  --cache-subnet-group-description "Isolated data subnets for EventFlow ElastiCache Redis 7" \
  --subnet-ids "$DATA_A" "$DATA_B"
```

### 2. Provision RDS PostgreSQL 16 (Private, Encrypted, Managed Secret)

Using `--manage-master-user-password` delegates master password generation and rotation directly to AWS Secrets Manager, avoiding a plaintext password in shell history or Git. This creates a billable database; the `wait` command blocks until AWS reports it available so later connection checks do not race initial provisioning.

```bash
aws rds create-db-instance \
  --db-instance-identifier eventflow-dev-pg \
  --db-instance-class db.t4g.micro \
  --engine postgres \
  --engine-version 16.4 \
  --allocated-storage 20 \
  --storage-type gp3 \
  --storage-encrypted \
  --db-name eventflow \
  --master-username eventflow_admin \
  --manage-master-user-password \
  --port 5432 \
  --vpc-security-group-ids "$SG_RDS" \
  --db-subnet-group-name eventflow-db-subnets \
  --no-publicly-accessible \
  --backup-retention-period 7 \
  --copy-tags-to-snapshot \
  --tags Key=Project,Value=eventflow Key=Env,Value=dev

# Wait until available (takes ~5–7 minutes)
aws rds wait db-instance-available --db-instance-identifier eventflow-dev-pg
```

> **Production Multi-AZ Upgrade Notes (`eventflow-prod`):** Add `--multi-az`, bump `--db-instance-class db.r6g.large`, enable `--deletion-protection`, set `--backup-retention-period 30`, and turn on Performance Insights (`--enable-performance-insights`). Standby replication synchronously mirrors commits to `us-east-1b` with ~60s automatic DNS failover.

### 3. Provision ElastiCache Redis 7 (Encryption in Transit & At Rest)

This command creates a Redis replication group in the isolated cache subnet group, enables storage and connection encryption, and restricts network access to `SG_REDIS`. The status query lets you check provisioning progress; the group must be ready before connecting.

```bash
aws elasticache create-replication-group \
  --replication-group-id eventflow-dev-redis \
  --replication-group-description "EventFlow Redis 7 seat locks and ticket:jobs queue" \
  --engine redis \
  --engine-version 7.1 \
  --cache-node-type cache.t4g.micro \
  --num-cache-clusters 1 \
  --port 6379 \
  --cache-subnet-group-name eventflow-redis-subnets \
  --security-group-ids "$SG_REDIS" \
  --at-rest-encryption-enabled \
  --transit-encryption-enabled \
  --tags Key=Project,Value=eventflow Key=Env,Value=dev

aws elasticache describe-replication-groups \
  --replication-group-id eventflow-dev-redis \
  --query 'ReplicationGroups[0].Status' --output text
```

> **Production HA Upgrade Notes (`eventflow-prod`):** Set `--num-cache-clusters 2`, `--automatic-failover-enabled`, and `--multi-az-enabled` across `us-east-1a` and `us-east-1b` so seat locks survive a primary AZ outage.

### 4. Connection Smoke Tests (Run from Bastion / Pod Inside VPC)

The endpoint queries retrieve the private service addresses from AWS. The PostgreSQL test reads the managed secret only for the duration of the connection check, then unsets the exported password. The Redis commands check TLS connectivity, acquire a short-lived test lock, and remove it; run them from a trusted host inside the VPC.

```bash
PG_HOST=$(aws rds describe-db-instances --db-instance-identifier eventflow-dev-pg \
  --query 'DBInstances[0].Endpoint.Address' --output text)
REDIS_HOST=$(aws elasticache describe-replication-groups --replication-group-id eventflow-dev-redis \
  --query 'ReplicationGroups[0].NodeGroups[0].PrimaryEndpoint.Address' --output text)

# PostgreSQL 16 connectivity & TLS check (password retrieved from Secrets Manager)
SECRET_ARN=$(aws rds describe-db-instances --db-instance-identifier eventflow-dev-pg \
  --query 'DBInstances[0].MasterUserSecret.SecretArn' --output text)
PGPASSWORD=$(aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" \
  --query 'SecretString' --output text | jq -r '.password')
export PGPASSWORD

psql "host=${PG_HOST} port=5432 dbname=eventflow user=eventflow_admin sslmode=require" \
  -c "SELECT version(), current_database();"
unset PGPASSWORD

# Redis 7 TLS connectivity + seat-lock pattern test
redis-cli -h "$REDIS_HOST" -p 6379 --tls PING
redis-cli -h "$REDIS_HOST" -p 6379 --tls SET seat_lock:evt1:A12 smoke-test NX PX 10000
redis-cli -h "$REDIS_HOST" -p 6379 --tls DEL seat_lock:evt1:A12
```

---

## Verification Checklist

The RDS query reports its engine, version, port, public-access flag, encryption state, and status. The ElastiCache query reports group status, encryption settings, and its primary endpoint port. The separate smoke tests verify connections from inside the VPC.

```bash
# 1. RDS verification
aws rds describe-db-instances --db-instance-identifier eventflow-dev-pg \
  --query 'DBInstances[0].{Engine:Engine,Version:EngineVersion,Port:Endpoint.Port,Public:PubliclyAccessible,Encrypted:StorageEncrypted,Status:DBInstanceStatus}' \
  --output table

# 2. ElastiCache verification
aws elasticache describe-replication-groups --replication-group-id eventflow-dev-redis \
  --query 'ReplicationGroups[0].{Status:Status,AtRest:AtRestEncryptionEnabled,InTransit:TransitEncryptionEnabled,Port:NodeGroups[0].PrimaryEndpoint.Port}' \
  --output table
```

**Expected output:**

```text
-----------------------------------------------------------------------
|                         DescribeDBInstances                         |
+-----------+---------+----------+---------+------------+-------------+
| Encrypted | Engine  |  Port    | Public  |   Status   |   Version   |
+-----------+---------+----------+---------+------------+-------------+
|  True     | postgres|  5432    |  False  |  available |  16.4       |
+-----------+---------+----------+---------+------------+-------------+
```

`Public: False`, `Encrypted: True`, PostgreSQL `16.4`, port `5432`, and status `available` confirm the displayed RDS settings. The query does not prove client connectivity; the VPC smoke tests provide that check. A successful PostgreSQL query prints the server version and `eventflow` database name. Redis should answer `PONG`, return `OK` when the test lock is created, and return `(integer) 1` when it is deleted.

---

## Production Gotchas

1. **Forgetting `--tls` in `redis-cli` or `rediss://` in `REDIS_URL`.**
   - *Symptom:* `booking-api` (`:4000`) and `ticket-worker` (`:5000`) hang or receive `Connection reset by peer` when connecting to ElastiCache with transit encryption enabled.
   - *Fix:* Use the `rediss://` scheme (double `s`) in `REDIS_URL` for both Node.js (`ioredis`) and Python (`redis-py`), and pass `--tls` with `redis-cli`.
2. **Expecting `eventflow-dev-pg` to be reachable from your laptop.**
   - *Symptom:* `psql` times out from outside AWS because `PubliclyAccessible=False` and `eventflow-rt-data-isolated` has zero IGW route.
   - *Fix:* Connect through the hardened bastion host / AWS SSM port-forwarding tunnel (covered in Phase 07) — **never** flip `publicly-accessible` to `true` as a workaround.
3. **Redis lock keys leaking or evicting `ticket:jobs` under memory pressure.**
   - *Symptom:* Under heavy ticket drops, `allkeys-lru` silently evicts queued `ticket:jobs` items, leaving paid bookings stuck without QR codes.
   - *Fix:* Use `noeviction` (or `volatile-lru` strictly for TTL keys) on the Redis parameter group so non-expiring `ticket:jobs` queue items are never dropped.

## Takeaways

- Keep databases and caches in isolated subnets, behind data-tier Security Groups, and use encrypted connections.
- Use managed secrets instead of placing database passwords in source or shell commands; validate connectivity from inside the VPC.
- Phase 05 establishes the AWS foundations used by the next phase's infrastructure-as-code work.

