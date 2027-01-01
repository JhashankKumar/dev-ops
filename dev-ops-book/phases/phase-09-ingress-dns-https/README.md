# Phase 09: Ingress, Route 53, ALB, and HTTPS

## Outcome

Expose only the TicketFlow `frontend` through an internet-facing AWS Application Load
Balancer, terminate public TLS with an ACM certificate validated through Route 53,
and keep all domain services private. Cert-manager separately demonstrates issuance
of an internal service certificate; it does not provision the ALB's ACM certificate.

## Prerequisites

- Phase 6 EKS/VPC/ECR resources and Phase 8 workloads
- A Route 53 public hosted zone for a domain you control
- `kubectl`, Helm 3, AWS CLI v2, `eksctl` 0.202.0, and Python 3.10+
- Network access to the private EKS API
- An approved IAM role for AWS Load Balancer Controller using the upstream policy
  for controller release v2.11.0

ALB controller changes and ACM/Route 53 operations require AWS permissions. Review
cost and access policy before installation.

## Install AWS Load Balancer Controller

The controller requires an IAM role that is trusted by the cluster's OIDC provider
and carries the matching upstream policy. Use the policy shipped with the pinned
controller release; do not broaden it to `AdministratorAccess`.

```sh
export AWS_PROFILE=ticketflow-dev
export AWS_REGION=us-east-1
CLUSTER_NAME="$(terraform -chdir=../phase-06-terraform-infrastructure output -raw eks_cluster_name)"
VPC_ID="$(terraform -chdir=../phase-06-terraform-infrastructure output -raw vpc_id)"
eksctl utils associate-iam-oidc-provider \
  --cluster "$CLUSTER_NAME" \
  --region "$AWS_REGION" \
  --approve
curl --fail --silent --show-error --location \
  https://raw.githubusercontent.com/kubernetes-sigs/aws-load-balancer-controller/v2.11.0/docs/install/iam_policy.json \
  --output /tmp/ticketflow-aws-lbc-policy.json
aws iam create-policy \
  --policy-name TicketFlowAwsLoadBalancerController \
  --policy-document file:///tmp/ticketflow-aws-lbc-policy.json
```

Attach the created policy to a dedicated controller role through the organization's
approved IAM process. Then create the IRSA service account and install the pinned
chart:

```sh
eksctl create iamserviceaccount \
  --cluster "$CLUSTER_NAME" \
  --region "$AWS_REGION" \
  --namespace kube-system \
  --name aws-load-balancer-controller \
  --attach-policy-arn "$AWS_LBC_POLICY_ARN" \
  --approve
helm repo add eks https://aws.github.io/eks-charts
helm repo update eks
helm upgrade --install aws-load-balancer-controller \
  eks/aws-load-balancer-controller \
  --version 1.11.0 \
  --namespace kube-system \
  --set clusterName="$CLUSTER_NAME" \
  --set region="$AWS_REGION" \
  --set vpcId="$VPC_ID" \
  --set serviceAccount.create=false \
  --set serviceAccount.name=aws-load-balancer-controller
kubectl -n kube-system rollout status \
  deployment/aws-load-balancer-controller --timeout=5m
```

`AWS_LBC_POLICY_ARN` must be the exact ARN returned by the IAM policy creation.
Remove `/tmp/ticketflow-aws-lbc-policy.json` after review. The controller's role must
be isolated from application roles.

## Request and validate the public certificate

The ALB listener uses ACM. ACM certificate validation is performed by Route 53
records managed in [`terraform/tls/`](terraform/tls/); cert-manager cannot directly
provide a Kubernetes TLS Secret to an ALB listener.

1. Copy Phase 6's backend setup into this Terraform root using a distinct state key.
2. Set `TF_VAR_domain_name` to a hostname in your public zone and
   `TF_VAR_hosted_zone_id` to that zone's ID.
3. Run `terraform init -backend=false -input=false`, `terraform fmt -check`, and
   `terraform validate`; then initialize the protected backend and apply the reviewed
   certificate plan.
4. Wait until ACM reports the certificate as `ISSUED`, then obtain its ARN:

```sh
terraform -chdir=terraform/tls output -raw certificate_arn
```

Never put an account ID, private key, or AWS credential in the repository. The
certificate ARN and public DNS name are configuration, not private-key material.

## Install cert-manager for internal certificate lifecycle

```sh
helm repo add jetstack https://charts.jetstack.io
helm repo update jetstack
helm upgrade --install cert-manager jetstack/cert-manager \
  --version v1.17.2 \
  --namespace cert-manager \
  --create-namespace \
  --set crds.enabled=true
kubectl -n cert-manager rollout status \
  deployment/cert-manager --timeout=5m
kubectl apply -f manifests/internal-tls.yaml
kubectl -n ticketflow-dev wait \
  --for=condition=Ready certificate/gateway-internal \
  --timeout=3m
kubectl -n ticketflow-dev get issuer,certificate
```

The self-signed internal CA and `gateway-internal` certificate are lifecycle
exercises stored as Kubernetes Secrets (encrypted at rest by the EKS KMS
configuration). This phase does not make the Phase 4 HTTP server consume the Secret;
wire service TLS/mTLS only with a reviewed application change. Do not confuse this
internal test certificate with the publicly trusted ACM certificate.

## Render and apply HTTPS ingress

Set `HOST` to the exact certificate DNS name and `CERTIFICATE_ARN` to the issued ACM
certificate ARN:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/render_ingress.py \
  --host "$HOST" \
  --certificate-arn "$CERTIFICATE_ARN" > .ingress.yaml
kubectl apply --dry-run=server -f .ingress.yaml
kubectl apply -f .ingress.yaml
kubectl -n ticketflow-dev get ingress ticketflow-edge
```

The Ingress targets only `frontend:3000`. The ALB listens on HTTP 80 for redirect and
HTTPS 443 for application traffic; TLS ends at the ALB and the target connection is
HTTP inside the private VPC. Do not add domain services as internet-facing Ingress
backends.

## Publish the Route 53 alias

After the Ingress has an ALB hostname, supply the ALB DNS name and its canonical hosted
zone ID to the TLS Terraform root as `TF_VAR_alb_alias`. The zone ID is distinct from
your Route 53 zone ID. Then review and apply the alias change:

```sh
ALB_DNS="$(kubectl -n ticketflow-dev get ingress ticketflow-edge \
  -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')"
aws elbv2 describe-load-balancers --region "$AWS_REGION" --output json \
  > /tmp/ticketflow-load-balancers.json
ALB_ZONE_ID="$(python3 scripts/find_alb_zone.py \
  --dns-name "$ALB_DNS" \
  --response /tmp/ticketflow-load-balancers.json)"
export TF_VAR_alb_alias="{\"dns_name\":\"$ALB_DNS\",\"zone_id\":\"$ALB_ZONE_ID\"}"
terraform -chdir=terraform/tls plan -out=/tmp/ticketflow-dns.tfplan
terraform -chdir=terraform/tls show -no-color /tmp/ticketflow-dns.tfplan
# Apply only after reviewer approval of the exact DNS plan.
terraform -chdir=terraform/tls apply /tmp/ticketflow-dns.tfplan
```

The alias record points the validated hostname to the ALB and evaluates target health.
The DNS plan is an external side effect; never auto-approve it. Delete the temporary
files after use.

## Verification

The manifest renderer tests and Terraform validation run without AWS credentials.
Controller installation, certificate issuance, server-side dry run, and DNS lookup
require the approved AWS account and private cluster connection. After DNS TTL
propagation, verify from an authorized client:

```sh
curl --fail --show-error "https://$HOST/health/ready"
curl --silent --show-error --head "https://$HOST/health/ready" |
  grep -Ei '^(strict-transport-security|x-content-type-options|referrer-policy|content-security-policy):'
```

Expected: HTTP 200 with `{"status":"ok"}` and a publicly trusted certificate valid
for `$HOST`; the header check includes HSTS, `nosniff`, a restrictive referrer policy,
and a same-origin content policy.

## Rollback

Remove the Ingress to delete its ALB after confirming it is not shared:

```sh
kubectl delete -f .ingress.yaml
```

Delete the Route 53 alias through a reviewed Terraform plan. Keep the ACM
certificate until no listener uses it. Do not delete the controller IAM role,
certificate, or hosted zone if another workload depends on them.
