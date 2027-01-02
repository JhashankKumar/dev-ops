# Phase 08 • Page 8.5 — StatefulSets, `gp3` Storage & Pod Troubleshooting Runbook

> **Goal:** Run PostgreSQL 16 and Redis 7 cleanly as StatefulSets with encrypted `gp3` PVCs inside `eventflow-dev` (while production stays on RDS & ElastiCache), and master a repeatable troubleshooting runbook for `CrashLoopBackOff`, `OOMKilled`, and `ImagePullBackOff`.

## Mental Model / Visual Diagram

Unlike a Deployment's interchangeable replicas, a StatefulSet gives each Pod a stable identity and pairs it with persistent storage. A PersistentVolumeClaim (PVC) is a request for storage; the EBS CSI driver provisions an EBS volume to satisfy it. This page uses that pattern only for the cost-optimized `eventflow-dev` sandbox. Production database durability remains with managed RDS and ElastiCache.

```text
eventflow-dev (Cost-Optimized Sandbox)        eventflow-prod (Managed AWS Durability)
├── StatefulSet: postgres-0 (:5432)           ├── Amazon RDS PostgreSQL 16 (:5432 Multi-AZ)
│     └── PVC (gp3, 10Gi, EBS encrypted)      └── Amazon ElastiCache Redis 7 (:6379 Multi-AZ)
└── StatefulSet: redis-0 (:6379)
      └── PVC (gp3, 2Gi, AOF persistence)     ticket:jobs queue + SET NX PX seat locks

Triage Flow:  Pod Not Ready ──▶ describe pod (Events) ──▶ logs --previous ──▶ Fix Root Cause
```

| Failure State | Signal | Most Common EventFlow Cause | First Command |
| --- | --- | --- | --- |
| `CrashLoopBackOff` | Restart count rising | Bad `DATABASE_URL`, missing Secret key, port conflict | `kubectl logs <pod> --previous -n eventflow-dev` |
| `OOMKilled` | `Last State: Terminated (Exit 137)` | QR image batch spike in `ticket-worker` > memory limit | `kubectl describe pod <pod> -n eventflow-prod` |
| `ImagePullBackOff` | Image pull error event | Wrong SHA tag, missing ECR repo, node IAM pull denied | `kubectl describe pod <pod> -n eventflow-prod \| tail -n 20` |
| `Pending` | Pod never scheduled | AZ PVC affinity mismatch, insufficient CPU/RAM, quota hit | `kubectl get events -n eventflow-dev --sort-by=.lastTimestamp` |

Start with the namespace indicated by the affected workload. The table uses `eventflow-dev` for the sandbox data services and `eventflow-prod` for application workloads; the first command should reveal the current state, while events and previous-container logs usually provide the next clue.

## Hands-On Implementation

### 1. Encrypted `gp3` StorageClass (EBS CSI Driver)

The StorageClass describes how Kubernetes should provision EBS storage. `gp3` is the volume type; encryption and the reclaim policy protect data and avoid deleting a retained disk automatically. `WaitForFirstConsumer` delays volume placement until Kubernetes knows where the consuming Pod will run, so the EBS volume can be created in the matching Availability Zone. Expansion is enabled for supported PVC growth.

Save as `k8s/storage/gp3-storageclass.yaml`:

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: gp3
  annotations:
    storageclass.kubernetes.io/is-default-class: "true"
provisioner: ebs.csi.aws.com
volumeBindingMode: WaitForFirstConsumer
reclaimPolicy: Retain
allowVolumeExpansion: true
parameters:
  type: gp3
  iops: "3000"
  throughput: "125"
  encrypted: "true"
```

### 2. Dev StatefulSet — PostgreSQL 16 (`:5432`)

The headless Service (`clusterIP: None`) supplies stable network identity for the StatefulSet. The `postgres-0` Pod gets a persistent 10Gi claim from the template; the `dev-db-credentials` Secret provides the database username and password. `fsGroup` supports access to the mounted data directory, and `PGDATA` points PostgreSQL to a subdirectory rather than the volume root. The readiness and liveness checks use `pg_isready` to test whether PostgreSQL accepts connections.

Save as `k8s/dev-data/postgres-statefulset.yaml` (strictly for `eventflow-dev` — production connects to Amazon RDS PostgreSQL 16):

```yaml
apiVersion: v1
kind: Service
metadata:
  name: postgres
  namespace: eventflow-dev
  labels:
    app.kubernetes.io/name: postgres
spec:
  clusterIP: None
  selector:
    app.kubernetes.io/name: postgres
  ports:
    - name: postgres
      port: 5432
      targetPort: 5432
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: postgres
  namespace: eventflow-dev
  labels:
    app.kubernetes.io/name: postgres
spec:
  serviceName: postgres
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: postgres
  template:
    metadata:
      labels:
        app.kubernetes.io/name: postgres
    spec:
      securityContext:
        fsGroup: 999
      containers:
        - name: postgres
          image: postgres:16-alpine
          ports:
            - name: postgres
              containerPort: 5432
          env:
            - name: POSTGRES_DB
              value: eventflow
            - name: POSTGRES_USER
              valueFrom:
                secretKeyRef:
                  name: dev-db-credentials
                  key: username
            - name: POSTGRES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: dev-db-credentials
                  key: password
            - name: PGDATA
              value: /var/lib/postgresql/data/pgdata
          resources:
            requests:
              cpu: 200m
              memory: 256Mi
            limits:
              cpu: 1000m
              memory: 1Gi
          readinessProbe:
            exec:
              command: ["pg_isready", "-U", "eventflow", "-d", "eventflow"]
            initialDelaySeconds: 10
            periodSeconds: 5
          livenessProbe:
            exec:
              command: ["pg_isready", "-U", "eventflow", "-d", "eventflow"]
            initialDelaySeconds: 20
            periodSeconds: 15
          volumeMounts:
            - name: data
              mountPath: /var/lib/postgresql/data
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes: ["ReadWriteOnce"]
        storageClassName: gp3
        resources:
          requests:
            storage: 10Gi
```

### 3. Dev StatefulSet — Redis 7 (`:6379`, Seat Locks + `ticket:jobs`)

Redis also uses a headless Service and a stable StatefulSet identity. Its 2Gi claim persists data under `/data`; the command enables append-only-file (AOF) persistence and periodic snapshots. The Redis PING probes confirm that the server responds. This development Redis instance is not a replacement for production ElastiCache.

Save as `k8s/dev-data/redis-statefulset.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: redis
  namespace: eventflow-dev
  labels:
    app.kubernetes.io/name: redis
spec:
  clusterIP: None
  selector:
    app.kubernetes.io/name: redis
  ports:
    - name: redis
      port: 6379
      targetPort: 6379
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: redis
  namespace: eventflow-dev
  labels:
    app.kubernetes.io/name: redis
spec:
  serviceName: redis
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: redis
  template:
    metadata:
      labels:
        app.kubernetes.io/name: redis
    spec:
      containers:
        - name: redis
          image: redis:7-alpine
          command: ["redis-server", "--appendonly", "yes", "--save", "60", "1"]
          ports:
            - name: redis
              containerPort: 6379
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
          readinessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 5
            periodSeconds: 5
          livenessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 15
            periodSeconds: 15
          volumeMounts:
            - name: redis-data
              mountPath: /data
  volumeClaimTemplates:
    - metadata:
        name: redis-data
      spec:
        accessModes: ["ReadWriteOnce"]
        storageClassName: gp3
        resources:
          requests:
            storage: 2Gi
```

Create `dev-db-credentials` out-of-band or via ESO before applying the PostgreSQL manifest. Then apply the StorageClass and both `eventflow-dev` StatefulSets:

```bash
kubectl apply -f k8s/storage/gp3-storageclass.yaml
kubectl apply -f k8s/dev-data/postgres-statefulset.yaml
kubectl apply -f k8s/dev-data/redis-statefulset.yaml
```

Applying the StorageClass makes it available for PVC provisioning; applying each StatefulSet creates its Service, Pod, and storage claim. The Pod may remain pending while the EBS CSI driver provisions and attaches the volume. Use the verification commands to confirm the claims bind and the Pods become ready.

### 4. Rapid Triage Runbook Commands

Use these checks in order to narrow down common failures: find unhealthy Pods and recent events, inspect the last crashed container, confirm an OOM termination, check whether an image tag exists, and test whether the dev services accept network connections. Substitute the actual Pod name where shown. The debug Pod is temporary and is removed when the command exits because `--rm` is set.

```bash
# 1. Overview of non-healthy pods and recent events
kubectl get pods -n eventflow-prod --field-selector=status.phase!=Running
kubectl get events -n eventflow-prod --sort-by=.lastTimestamp | tail -n 25

# 2. CrashLoopBackOff: inspect previous crashed container logs
kubectl logs -n eventflow-prod <pod-name> --previous --tail=100

# 3. OOMKilled: confirm exitCode 137 and current memory limit
kubectl get pod <pod-name> -n eventflow-prod \
  -o jsonpath='{.status.containerStatuses[0].lastState.terminated}{"\n"}'

# 4. ImagePullBackOff: verify image URI & ECR tag exist in us-east-1
aws ecr describe-images \
  --region us-east-1 \
  --repository-name eventflow/booking-api \
  --image-ids imageTag=a1b2c3d

# 5. Ephemeral network debug inside namespace (no extra image changes)
kubectl run net-debug -n eventflow-dev --rm -it --restart=Never \
  --image=busybox:1.36 -- sh -c "nc -zv postgres 5432 && nc -zv redis 6379"
```

## Verification Checklist

Check that the StorageClass is registered, both StatefulSets are ready, and each PVC is bound. `Bound` means Kubernetes matched the claim to a provisioned volume; the displayed IDs are sample values.

```bash
kubectl get storageclass gp3
kubectl get statefulset,pvc -n eventflow-dev
```
Expected output:
```text
NAME            PROVISIONER       RECLAIMPOLICY   VOLUMEBINDINGMODE      ALLOWVOLUMEEXPANSION   AGE
gp3 (default)   ebs.csi.aws.com   Retain          WaitForFirstConsumer   true                   2m

NAME                        READY   AGE
statefulset.apps/postgres   1/1     1m
statefulset.apps/redis      1/1     1m

NAME                                STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   AGE
persistentvolumeclaim/data-postgres-0       Bound    pvc-9b2a1c4f-51e2-4a80-b123-8d9e0f   10Gi       RWO            gp3            1m
persistentvolumeclaim/redis-data-redis-0    Bound    pvc-4c7d8e1a-22f9-4b11-a456-7f8a9b   2Gi        RWO            gp3            1m
```

Finally, use Redis' own ping command to confirm the process responds over its Pod interface. The expected `PONG` indicates the server answered this check; it does not by itself test every application-level operation.

```bash
kubectl exec -n eventflow-dev redis-0 -- redis-cli PING
```
Expected output:
```text
PONG
```

## Production Gotchas

1. **PVC stuck in `Pending` due to `Multi-Attach error` or wrong AZ**
   - **Cause:** EBS volumes are single-AZ (`ReadWriteOnce`). Using `Immediate` binding creates the volume in `us-east-1a` while the pod gets scheduled in `us-east-1b`.
   - **Fix/Debug:** Always set `volumeBindingMode: WaitForFirstConsumer` on `gp3` StorageClass so EBS creates the volume in the pod's exact AZ. Inspect with `kubectl describe pvc data-postgres-0 -n eventflow-dev`.
2. **Postgres fails to initialize on fresh EBS volume (`lost+found` directory)**
   - **Cause:** EBS `ext4` volumes contain a root-owned `lost+found` directory directly inside `/var/lib/postgresql/data`.
   - **Fix/Debug:** Always set `PGDATA=/var/lib/postgresql/data/pgdata` so Postgres initializes inside a clean subdirectory.
3. **Deleted StatefulSet orphans expensive EBS volumes (`reclaimPolicy: Retain`)**
   - **Cause:** `Retain` protects against accidental data loss, so deleted PVCs leave unattached EBS disks billing your account.
   - **Fix/Debug:** Periodically audit orphaned PVs with `kubectl get pv | grep Released` and delete verified sandbox volumes explicitly in AWS EC2 → Volumes.

## Takeaways

- Use StatefulSets and PVCs when a workload needs stable identity and persistent storage; this example is for development only.
- `WaitForFirstConsumer` aligns EBS provisioning with the Pod's scheduled zone, while `Retain` protects data but requires volume cleanup.
- Troubleshoot from observable state: Pod status, events, previous logs, resource termination details, image availability, and network reachability.
