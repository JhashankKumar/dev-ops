#!/usr/bin/env bash
set -Eeuo pipefail

required_variables=(
  AWS_PROFILE
  AWS_REGION
  EXPECTED_AWS_ACCOUNT_ID
  SOURCE_DB_IDENTIFIER
  RESTORE_DB_IDENTIFIER
  DB_SUBNET_GROUP
  RDS_SECURITY_GROUP_ID
)

for variable in "${required_variables[@]}"; do
  if [[ -z "${!variable:-}" ]]; then
    printf 'required environment variable is missing: %s\n' "$variable" >&2
    exit 2
  fi
done

if [[ ! "$EXPECTED_AWS_ACCOUNT_ID" =~ ^[0-9]{12}$ ]]; then
  printf 'EXPECTED_AWS_ACCOUNT_ID must contain exactly 12 digits\n' >&2
  exit 2
fi

if [[ "${CONFIRM_NONPRODUCTION_RESTORE:-}" != "I_APPROVE_NONPRODUCTION_RESTORE" ]]; then
  printf 'set CONFIRM_NONPRODUCTION_RESTORE only after approving a non-production restore\n' >&2
  exit 2
fi

if [[ ! "$RESTORE_DB_IDENTIFIER" =~ ^ticketflow-drill-[a-z0-9-]+$ ]] ||
  [[ "$RESTORE_DB_IDENTIFIER" == "$SOURCE_DB_IDENTIFIER" ]]; then
  printf 'RESTORE_DB_IDENTIFIER must be a new ticketflow-drill-* identifier\n' >&2
  exit 2
fi

if [[ ! "$RDS_SECURITY_GROUP_ID" =~ ^sg-[0-9a-f]+$ ]]; then
  printf 'RDS_SECURITY_GROUP_ID must be an AWS security group ID\n' >&2
  exit 2
fi

actual_account_id="$(
  aws sts get-caller-identity \
    --profile "$AWS_PROFILE" \
    --region "$AWS_REGION" \
    --query Account \
    --output text
)"
if [[ "$actual_account_id" != "$EXPECTED_AWS_ACCOUNT_ID" ]]; then
  printf 'AWS account mismatch: expected %s, received %s\n' \
    "$EXPECTED_AWS_ACCOUNT_ID" "$actual_account_id" >&2
  exit 2
fi

existing_target="$(
  aws rds describe-db-instances \
    --profile "$AWS_PROFILE" \
    --region "$AWS_REGION" \
    --query "DBInstances[?DBInstanceIdentifier=='${RESTORE_DB_IDENTIFIER}'].DBInstanceIdentifier | [0]" \
    --output text
)"
if [[ "$existing_target" != "None" ]]; then
  printf 'restore target already exists: %s\n' "$RESTORE_DB_IDENTIFIER" >&2
  exit 2
fi

printf 'Creating private restore target %s in account %s, region %s\n' \
  "$RESTORE_DB_IDENTIFIER" "$actual_account_id" "$AWS_REGION"
aws rds restore-db-instance-to-point-in-time \
  --profile "$AWS_PROFILE" \
  --region "$AWS_REGION" \
  --source-db-instance-identifier "$SOURCE_DB_IDENTIFIER" \
  --target-db-instance-identifier "$RESTORE_DB_IDENTIFIER" \
  --use-latest-restorable-time \
  --db-subnet-group-name "$DB_SUBNET_GROUP" \
  --vpc-security-group-ids "$RDS_SECURITY_GROUP_ID" \
  --no-publicly-accessible

aws rds wait db-instance-available \
  --profile "$AWS_PROFILE" \
  --region "$AWS_REGION" \
  --db-instance-identifier "$RESTORE_DB_IDENTIFIER"

aws rds describe-db-instances \
  --profile "$AWS_PROFILE" \
  --region "$AWS_REGION" \
  --db-instance-identifier "$RESTORE_DB_IDENTIFIER" \
  --query 'DBInstances[0].[DBInstanceStatus,Endpoint.Address,PubliclyAccessible]' \
  --output table
