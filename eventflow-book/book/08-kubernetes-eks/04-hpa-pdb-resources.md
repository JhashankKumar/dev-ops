# Phase 08 • Page 8.4 — Resource Requests/Limits, HPA v2 & PodDisruptionBudget

> **Goal:** Right-size CPU and memory contracts for EventFlow services, autoscale `web`, `booking-api`, and `ticket-worker` on real utilization with HPA v2, and guarantee zero-downtime node maintenance using PodDisruptionBudgets and AZ topology spread constraints.

## Mental Model / Visual Diagram

Requests tell the scheduler how much CPU and memory a Pod needs in order to be placed on a node; limits cap what a container can consume. Horizontal Pod Autoscaler (HPA) changes a Deployment's replica count in response to observed metrics. A PodDisruptionBudget (PDB) limits how many matching Pods can be voluntarily disrupted at once, for example during a node drain; topology spread rules guide placement across zones or nodes.

```text
metrics-server (15s scrape) ──▶ HPA v2 Controller ──▶ Scale replicas (min 2 .. max 10)
                                 ├── CPU avg > 70%      booking-api scales up fast (30s)
                                 └── Mem avg > 80%      scales down calmly (5m stabilize)

Node Drain / Spot Reclaim ──▶ PDB (minAvailable: 1) ──▶ Evict 1 pod only when >= 2 Ready
Scheduler                 ──▶ topologySpreadConstraints ──▶ Spread across us-east-1a & us-east-1b
```

| Service | CPU Req / Limit | Mem Req / Limit | HPA Min / Max | PDB `minAvailable` |
| --- | :---: | :---: | :---: | :---: |
| `web` | `100m` / `300m` | `128Mi` / `256Mi` | `2` / `6` | `1` |
| `booking-api` | `250m` / `1000m` | `256Mi` / `512Mi` | `2` / `10` | `1` |
| `ticket-worker` | `200m` / `1000m` | `256Mi` / `512Mi` | `2` / `8` | `1` |

> **Why omit CPU limits?** Some teams omit CPU limits to avoid CFS throttling spikes on latency-sensitive APIs while keeping **CPU requests** set accurately and **memory limits** enforced strictly (memory cannot be throttled cleanly — only OOM-killed). Here we include explicit limits for predictable cost governance and explain how to spot throttling.

The requests and limits shown here are the same starting values used in the Deployments on Page 8.2. HPA utilization is measured relative to requests, so missing or inaccurate requests can make scaling decisions unreliable. The percentages in the HPA manifests are targets, not guaranteed utilization ceilings.

## Hands-On Implementation

### 1. Install `metrics-server` (Required by HPA v2)

HPA needs resource metrics to compare current CPU and memory use with its targets. These commands add the chart repository, refresh its index, and install or upgrade `metrics-server` in `kube-system`; the kubelet address preferences help it reach node metrics, and `--wait` waits for the release resources.

```bash
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo update

helm upgrade --install metrics-server metrics-server/metrics-server \
  --namespace kube-system \
  --set args={--kubelet-insecure-tls=false,--kubelet-preferred-address-types=InternalIP} \
  --wait
```

### 2. HorizontalPodAutoscaler (HPA v2 — CPU + Memory)

Each HPA below targets one Deployment, keeps at least two replicas, and defines an upper bound for scaling. The resource metrics are compared with average utilization targets. The `booking-api` has explicit faster scale-up policies, while the scale-down stabilization windows avoid removing capacity immediately after a short-lived traffic peak.

Save as `k8s/resilience/hpa.yaml`:

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web-hpa
  namespace: eventflow-prod
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web
  minReplicas: 2
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 80
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
        - type: Percent
          value: 50
          periodSeconds: 60
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: booking-api-hpa
  namespace: eventflow-prod
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: booking-api
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 65
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 80
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 30
      policies:
        - type: Pods
          value: 2
          periodSeconds: 30
        - type: Percent
          value: 100
          periodSeconds: 30
      selectPolicy: Max
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
        - type: Pods
          value: 1
          periodSeconds: 60
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: ticket-worker-hpa
  namespace: eventflow-prod
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: ticket-worker
  minReplicas: 2
  maxReplicas: 8
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 80
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
```

### 3. PodDisruptionBudgets (PDB) for Node Upgrades

Each PDB matches one service's Pods by the same application label used by its Deployment. With `minAvailable: 1`, a voluntary eviction is allowed only while at least one matching Pod remains available. A PDB does not control involuntary failures or guarantee that an application never experiences downtime.

Save as `k8s/resilience/pdb.yaml`:

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: web-pdb
  namespace: eventflow-prod
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: web
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: booking-api-pdb
  namespace: eventflow-prod
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: booking-api
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: ticket-worker-pdb
  namespace: eventflow-prod
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: ticket-worker
```

### 4. Multi-AZ `topologySpreadConstraints` Patch for `booking-api`

The first spread rule asks the scheduler to keep replica counts balanced across zones; `DoNotSchedule` refuses placement if that balance cannot be met. The second encourages distribution across individual nodes but allows placement when a perfect balance is not possible. The patch targets `booking-api` Pods by label.

Save as `k8s/resilience/booking-api-spread-patch.yaml`:

```yaml
spec:
  template:
    spec:
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: booking-api
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: booking-api
```

Apply the HPA and PDB resources, then patch the existing API Deployment with its placement rules:

```bash
kubectl apply -f k8s/resilience/hpa.yaml
kubectl apply -f k8s/resilience/pdb.yaml
kubectl patch deployment booking-api -n eventflow-prod --patch-file k8s/resilience/booking-api-spread-patch.yaml
```

The first two commands create or update the autoscalers and disruption budgets; the patch updates the Deployment's Pod template. Check the command responses for successful application, then verify the resource metrics and current policy status below.

## Verification Checklist

`kubectl top` queries the resource metrics API. It should return current CPU and memory readings for running Pods; the sample numbers are illustrative and change with workload.

```bash
kubectl top pods -n eventflow-prod
```
Expected output:
```text
NAME                             CPU(cores)   MEMORY(bytes)
booking-api-6f8b9c7d4-9kx2p      42m          118Mi
booking-api-6f8b9c7d4-m4r8v      39m          115Mi
ticket-worker-5c7d8b6f9-p2x7l    28m          132Mi
ticket-worker-5c7d8b6f9-v9q1w    25m          129Mi
web-7d9c6b5f4-j8h3n              6m           24Mi
web-7d9c6b5f4-z5t2k              5m           22Mi
```

The HPA rows show current utilization against each target, plus the configured replica bounds and current count. PDB rows show the minimum available count and how many voluntary disruptions are currently allowed. The sample values show two healthy replicas per service and one disruption allowed; actual values depend on current availability and metrics.

```bash
kubectl get hpa,pdb -n eventflow-prod
```
Expected output:
```text
NAME                                                    REFERENCE                  TARGETS                        MINPODS   MAXPODS   REPLICAS   AGE
horizontalpodautoscaler.autoscaling/booking-api-hpa     Deployment/booking-api     cpu: 16%/65%, memory: 46%/80%  2         10        2          1m
horizontalpodautoscaler.autoscaling/ticket-worker-hpa   Deployment/ticket-worker   cpu: 13%/70%, memory: 51%/80%  2         8         2          1m
horizontalpodautoscaler.autoscaling/web-hpa             Deployment/web             cpu: 5%/70%, memory: 18%/80%   2         6         2          1m

NAME                                         MIN AVAILABLE   MAX UNAVAILABLE   ALLOWED DISRUPTIONS   AGE
poddisruptionbudget.policy/booking-api-pdb   1               N/A               1                     1m
poddisruptionbudget.policy/ticket-worker-pdb 1               N/A               1                     1m
poddisruptionbudget.policy/web-pdb           1               N/A               1                     1m
```

## Production Gotchas

1. **HPA displays `<unknown>/65%` targets**
   - **Cause:** Either `metrics-server` is missing/unhealthy, or a container in the Deployment lacks `resources.requests.cpu` / `resources.requests.memory` (HPA calculates percentages relative to *requests*).
   - **Fix/Debug:** Run `kubectl get apiservice v1beta1.metrics.k8s.io` and `kubectl describe hpa booking-api-hpa -n eventflow-prod`.
2. **EKS node drain hangs indefinitely during upgrades**
   - **Cause:** Setting `minAvailable: 2` on a Deployment with `replicas: 2` leaves `ALLOWED DISRUPTIONS = 0`, blocking `kubectl drain`.
   - **Fix/Debug:** Keep `minAvailable: 1` (or `maxUnavailable: 1`) when `replicas >= 2`, and inspect with `kubectl get pdb -n eventflow-prod`.
3. **Aggressive HPA thrashing after ticket-drop spikes**
   - **Cause:** Default short cooldown scales pods up and down rapidly, causing cold-start latency spikes.
   - **Fix/Debug:** Keep `scaleDown.stabilizationWindowSeconds: 300` (5 minutes) so capacity decays smoothly after peak traffic.

## Takeaways

- Requests influence scheduling and HPA utilization; limits constrain container resource consumption.
- HPA needs metrics and resource requests, and its behavior defines how quickly replica counts change.
- PDBs govern voluntary evictions, while topology spread influences where replicas are scheduled.
