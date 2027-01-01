# Phase 08: Kubernetes Core and Amazon EKS Deployment

## Outcome

Render and deploy the seven TicketFlow workloads to the private EKS cluster created
in Phase 6. The manifests enforce non-root execution, resource bounds, probes,
graceful termination, and disruption budgets. They expose only ClusterIP services;
Phase 9 adds ALB ingress and public DNS.

## Prerequisites

- Phase 6 infrastructure applied in the approved AWS account, including ECR repos
- `kubectl` compatible with the cluster minor version
- AWS CLI v2 SSO profile and network access to the private EKS API
- Docker and Python 3.10+ (standard library only)

Do not open the cluster API publicly to make a local client work. Use an approved
VPN-connected or SSM-managed runner.

## Build and publish immutable images

Run from this directory after Phase 6 has created ECR:

```sh
export AWS_PROFILE=ticketflow-dev
export AWS_REGION=us-east-1
terraform -chdir=../phase-06-terraform-infrastructure \
  output -json ecr_repository_urls > .ecr-repository-urls.json
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
aws ecr get-login-password --region "$AWS_REGION" |
  docker login --username AWS --password-stdin \
    "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
docker build \
  -t ticketflow/service:0.1.0 \
  -f ../phase-04-docker-containerization/Dockerfile \
  ../phase-04-docker-containerization
for service in frontend gateway user event booking payment notification; do
  repository="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))[sys.argv[2]])' .ecr-repository-urls.json "$service")"
  docker tag ticketflow/service:0.1.0 "$repository:0.1.0"
  docker push "$repository:0.1.0"
done
```

`0.1.0` is an immutable example release tag. If it already exists, choose a new
version and use that exact tag for every command below; never overwrite a release tag
or use `latest`. Review the Terraform output before pushing so the account and
repository prefix are the intended environment.

## Render, review, and deploy

```sh
python3 -m unittest discover -s tests -v
python3 scripts/render_manifests.py \
  --repositories .ecr-repository-urls.json \
  --tag 0.1.0 > .rendered.yaml
CLUSTER_NAME="$(terraform -chdir=../phase-06-terraform-infrastructure output -raw eks_cluster_name)"
aws eks update-kubeconfig \
  --profile "$AWS_PROFILE" \
  --region "$AWS_REGION" \
  --name "$CLUSTER_NAME"
kubectl get nodes
kubectl apply -f manifests/namespace.yaml
kubectl apply --dry-run=server -f .rendered.yaml
kubectl apply -f .rendered.yaml
for service in frontend gateway user event booking payment notification; do
  kubectl -n ticketflow-dev rollout status "deployment/$service" --timeout=5m
done
  kubectl -n ticketflow-dev get deployments,services,pdb
```

Expected: seven Deployments each reach `AVAILABLE` replicas, seven ClusterIP Services
are created, each service has a disruption budget, and no workload has a public
address. The server-side dry run checks the actual cluster API before apply. The
namespace quota limits aggregate requests; scale or resize it only with a reviewed
capacity plan.

The renderer accepts only the seven canonical service names, the Terraform ECR
repository URLs, and an explicit non-`latest` image tag. It reads the Phase 1 service
catalog so ports cannot silently diverge.

## Workload reliability and security

- Each workload has two replicas spread across zones when capacity allows.
- Liveness, readiness, and startup probes are separate and use the Phase 4 endpoints.
- CPU/memory requests and limits are explicit; the namespace has a bounded quota.
- Containers run as UID/GID `65532`, read-only, with all Linux capabilities dropped.
- The default service account token is not mounted; no service needs Kubernetes API
  access in this scaffold.
- Services are internal `ClusterIP`; do not add `NodePort` or public `LoadBalancer`.
- ECR tags are immutable; pod image references use the exact published release.
- `PodDisruptionBudget` keeps at least one replica available during voluntary changes.
- Database/message integrations are not enabled in the health endpoint until the
  application actually checks those dependencies.

## Verification

Run the unit tests and rendering command before contacting the cluster. After apply,
run the per-service rollout checks and inspect
`kubectl -n ticketflow-dev get deployments,services,pdb`. No AWS resource is created by
rendering or dry-run; applying requires the already provisioned cluster.

## Rollback and cleanup

Roll back a deployment to its previous ReplicaSet:

```sh
kubectl -n ticketflow-dev rollout undo deployment/frontend
```

Repeat for the affected service only. To remove the lab namespace and all workloads,
review the target context and then run `kubectl delete namespace ticketflow-dev`; this
deletes namespaced objects and any future namespaced data. Do not remove the cluster
or Terraform state as part of this phase cleanup.
