# Phase 08 • Page 8.2 — Deployments, ClusterIP Services & Health Probes

> **Goal:** Deploy EventFlow's three stateless services (`web`, `booking-api`, and `ticket-worker`) with non-root hardened security contexts, internal ClusterIP Services, and distinct startup, readiness, and liveness probes.

## Mental Model / Visual Diagram

Each Deployment keeps the requested number of interchangeable Pods running. A `ClusterIP` Service gives callers a stable in-cluster address and forwards traffic only to Pods that are ready. A probe is a health check performed by Kubernetes: startup gives slow-starting apps time to initialize, readiness controls whether traffic is sent, and liveness detects a process that should be restarted.

```text
Ingress / Caller ──▶ Service (ClusterIP) ──▶ Ready Pods Only (readinessProbe = 200)
                         ├── web:3000            GET /healthz
                         ├── booking-api:4000    startup: /api/healthz │ ready: /api/readyz │ live: /api/healthz
                         └── ticket-worker:5000  GET /healthz (private — no Ingress exposure)

Container Start ──▶ startupProbe (up to 60s) ──▶ readinessProbe (traffic gate) ──▶ livenessProbe (restart guard)
```

| Service | Port | Image Repo (ECR `us-east-1`) | Startup / Liveness | Readiness | Exposed Publicly? |
| --- | :---: | --- | --- | --- | :---: |
| `web` | `3000` | `eventflow/web:<git-sha>` | `GET /healthz` | `GET /healthz` | Yes (via Ingress `/`) |
| `booking-api` | `4000` | `eventflow/booking-api:<git-sha>` | `GET /api/healthz` | `GET /api/readyz` | Yes (via Ingress `/api`) |
| `ticket-worker` | `5000` | `eventflow/ticket-worker:<git-sha>` | `GET /healthz` | `GET /healthz` | **No** (private only) |

The table's probe endpoints reflect each application's contract. In particular, a dependency failure should make `booking-api` unready so it stops receiving new traffic, not make Kubernetes restart a process that is otherwise responsive.

## Hands-On Implementation

### 1. `web` Deployment & Service (`:3000`)

The Deployment sets two replicas and uses a rolling update that avoids intentionally taking an existing Pod unavailable while replacing it. Its security context runs as an unprivileged UID/GID, disables privilege escalation, drops Linux capabilities, and makes the container filesystem read-only; the `emptyDir` mounts provide writable scratch locations NGINX needs. Requests and limits tell the scheduler the expected baseline and cap CPU/memory use. The startup probe allows initialization time before the other health checks take over.

Save as `k8s/apps/web.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: web
    app.kubernetes.io/part-of: eventflow
spec:
  replicas: 2
  revisionHistoryLimit: 5
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: web
  template:
    metadata:
      labels:
        app.kubernetes.io/name: web
        app.kubernetes.io/part-of: eventflow
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 101
        runAsGroup: 101
        fsGroup: 101
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: web
          image: 123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/web:a1b2c3d
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 3000
              protocol: TCP
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 300m
              memory: 256Mi
          startupProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 3
            failureThreshold: 10
          readinessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
            timeoutSeconds: 2
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 15
            timeoutSeconds: 2
            failureThreshold: 3
          volumeMounts:
            - name: nginx-cache
              mountPath: /var/cache/nginx
            - name: nginx-run
              mountPath: /var/run
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: nginx-cache
          emptyDir: {}
        - name: nginx-run
          emptyDir: {}
        - name: tmp
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: web
    app.kubernetes.io/part-of: eventflow
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: web
  ports:
    - name: http
      port: 3000
      targetPort: http
      protocol: TCP
```

The Service selector matches the Deployment's Pod labels. This makes the web Pods reachable through the stable `web` service name inside the cluster, rather than by their changing Pod IPs.

### 2. `booking-api` Deployment & Service (`:4000`)

The `booking-api` manifest follows the same hardened, two-replica pattern. The environment references connect the app to the non-secret ConfigMap and the Secret prepared on Page 8.3. The readiness probe calls `/api/readyz` (verifying Postgres + Redis connectivity), while liveness calls `/api/healthz` (checking only that the Node.js event loop responds). Keeping those checks separate prevents a temporary dependency outage from triggering unnecessary process restarts.

Save as `k8s/apps/booking-api.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: booking-api
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: booking-api
    app.kubernetes.io/part-of: eventflow
spec:
  replicas: 2
  revisionHistoryLimit: 5
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: booking-api
  template:
    metadata:
      labels:
        app.kubernetes.io/name: booking-api
        app.kubernetes.io/part-of: eventflow
    spec:
      terminationGracePeriodSeconds: 30
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        runAsGroup: 1000
        fsGroup: 1000
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: booking-api
          image: 123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/booking-api:a1b2c3d
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 4000
              protocol: TCP
          envFrom:
            - configMapRef:
                name: eventflow-config
            - secretRef:
                name: eventflow-secrets
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          lifecycle:
            preStop:
              exec:
                command: ["sh", "-c", "sleep 5"]
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              cpu: 1000m
              memory: 512Mi
          startupProbe:
            httpGet:
              path: /api/healthz
              port: http
            periodSeconds: 3
            failureThreshold: 20
          readinessProbe:
            httpGet:
              path: /api/readyz
              port: http
            periodSeconds: 5
            timeoutSeconds: 3
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /api/healthz
              port: http
            periodSeconds: 15
            timeoutSeconds: 2
            failureThreshold: 3
          volumeMounts:
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: tmp
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: booking-api
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: booking-api
    app.kubernetes.io/part-of: eventflow
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: booking-api
  ports:
    - name: http
      port: 4000
      targetPort: http
      protocol: TCP
```

`terminationGracePeriodSeconds` and the `preStop` hook give the process time to stop accepting new work and drain in-flight requests during termination. The Service again selects only Pods labeled for `booking-api`.

### 3. `ticket-worker` Deployment & Private Service (`:5000`)

The worker uses a longer termination grace period so it has time to finish work while shutting down. Its service is `ClusterIP`, not a public load balancer: the worker remains private, even though its health endpoint is available to Kubernetes. Resource requests/limits and the non-root, restricted container settings follow the same principles as the API.

Save as `k8s/apps/ticket-worker.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ticket-worker
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: ticket-worker
    app.kubernetes.io/part-of: eventflow
spec:
  replicas: 2
  revisionHistoryLimit: 5
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: ticket-worker
  template:
    metadata:
      labels:
        app.kubernetes.io/name: ticket-worker
        app.kubernetes.io/part-of: eventflow
    spec:
      terminationGracePeriodSeconds: 45
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        runAsGroup: 1000
        fsGroup: 1000
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: ticket-worker
          image: 123456789012.dkr.ecr.us-east-1.amazonaws.com/eventflow/ticket-worker:a1b2c3d
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 5000
              protocol: TCP
          envFrom:
            - configMapRef:
                name: eventflow-config
            - secretRef:
                name: eventflow-secrets
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 200m
              memory: 256Mi
            limits:
              cpu: 1000m
              memory: 512Mi
          startupProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 3
            failureThreshold: 20
          readinessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
            timeoutSeconds: 2
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 15
            timeoutSeconds: 3
            failureThreshold: 3
          volumeMounts:
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: tmp
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: ticket-worker
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/name: ticket-worker
    app.kubernetes.io/part-of: eventflow
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: ticket-worker
  ports:
    - name: http
      port: 5000
      targetPort: http
      protocol: TCP
```

Apply the three workload manifests after the ConfigMap and Secret on Page 8.3 are available in `eventflow-prod`. Apply each file explicitly so Kubernetes reports the status of each resource separately:

```bash
kubectl apply -f k8s/apps/web.yaml
kubectl apply -f k8s/apps/booking-api.yaml
kubectl apply -f k8s/apps/ticket-worker.yaml
```

The apply commands create or update the Deployments and Services. Wait for Pods to pass startup and readiness checks before treating a deployment as available; the verification commands below show rollout state and the Service endpoints that can receive traffic.

## Verification Checklist

First inspect Deployments, Services, and endpoints together. `READY` indicates the requested Pods are available; `ENDPOINTS` should list ready Pod addresses behind each Service. The sample addresses are illustrative and will differ in a live cluster.

```bash
kubectl get deployments,services,endpoints -n eventflow-prod
```
Expected output:
```text
NAME                            READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/booking-api     2/2     2            2           1m
deployment.apps/ticket-worker   2/2     2            2           1m
deployment.apps/web             2/2     2            2           1m

NAME                    TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)    AGE
service/booking-api     ClusterIP   172.20.114.21    <none>        4000/TCP   1m
service/ticket-worker   ClusterIP   172.20.88.14     <none>        5000/TCP   1m
service/web             ClusterIP   172.20.42.190    <none>        3000/TCP   1m

NAME                      ENDPOINTS                           AGE
endpoints/booking-api     10.0.11.55:4000,10.0.12.71:4000     1m
endpoints/ticket-worker   10.0.11.61:5000,10.0.12.19:5000     1m
endpoints/web             10.0.11.12:3000,10.0.12.44:3000     1m
```

The port-forward opens a temporary path from your local machine to the in-cluster Service, without exposing the Service publicly. Run the first command in one terminal and the `curl` in another. A successful response matching the expected JSON proves the API's readiness endpoint is reachable through the Service and reports both dependencies as healthy.

```bash
kubectl port-forward -n eventflow-prod svc/booking-api 4000:4000
# In a second terminal:
curl -fsS http://127.0.0.1:4000/api/readyz
```
Expected output:
```json
{"status":"ready","postgres":"ok","redis":"ok"}
```

## Production Gotchas

1. **Checking Postgres/Redis inside `livenessProbe`**
   - **Cause:** A brief RDS failover or Redis blip fails `livenessProbe`, causing kubelet to kill and restart *every* `booking-api` pod simultaneously (thundering herd outage).
   - **Fix/Debug:** Keep `livenessProbe` strictly pointed at `/api/healthz` (in-process ping) and reserve dependency checks for `readinessProbe` (`/api/readyz`). Inspect with `kubectl describe pod -l app.kubernetes.io/name=booking-api -n eventflow-prod | grep -A 5 -E "Liveness|Readiness"`.
2. **NGINX fails to start when `readOnlyRootFilesystem: true`**
   - **Cause:** NGINX writes PID and temp proxy buffers to `/var/run` and `/var/cache/nginx`.
   - **Fix/Debug:** Mount `emptyDir` volumes on `/var/cache/nginx`, `/var/run`, and `/tmp` exactly as shown in `web.yaml`. Check `kubectl logs deploy/web -n eventflow-prod` for `Read-only file system`.
3. **502 errors during rolling deployments**
   - **Cause:** kubelet sends `SIGTERM` to the terminating pod before the ALB / `kube-proxy` removes its IP from endpoints.
   - **Fix/Debug:** Combine `maxUnavailable: 0`, `terminationGracePeriodSeconds: 30`, and the `preStop: sleep 5` hook so in-flight requests drain cleanly.

## Takeaways

- Deployments manage stateless replicas; Services provide stable in-cluster addressing.
- Readiness gates traffic, liveness triggers restart, and startup protects slow initialization.
- A `ClusterIP` Service keeps the worker private; later ingress configuration controls public entry points.
