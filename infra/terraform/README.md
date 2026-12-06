# Oracle demo infrastructure

Terraform for the throwaway Google Cloud Oracle VM used by the hosted Streamlit judge demo.
Passwords live in Secret Manager; the VM reads them at boot. Nothing secret is stored in git
or in instance metadata.

## One-time bootstrap

Do this once in the GCP project (example: `lakeshift-demo-79905`).

### 1. State bucket

```bash
PROJECT_ID=lakeshift-demo-79905
STATE_BUCKET=lakeshift-demo-tf-state   # pick a globally unique name
gcloud config set project "$PROJECT_ID"
gcloud services enable storage.googleapis.com
gcloud storage buckets create "gs://$STATE_BUCKET" --location=asia-south1 --uniform-bucket-level-access
gcloud storage buckets update "gs://$STATE_BUCKET" --versioning
```

### 2. Workload Identity Federation (preferred for GitHub Actions)

```bash
PROJECT_ID=lakeshift-demo-79905
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
REPO=suhail39ahmed/lakeshift
POOL_ID=github-pool
PROVIDER_ID=github-provider
SA_ID=github-terraform

gcloud services enable iam.googleapis.com iamcredentials.googleapis.com \
  compute.googleapis.com secretmanager.googleapis.com cloudresourcemanager.googleapis.com

gcloud iam workload-identity-pools create "$POOL_ID" \
  --location=global \
  --display-name="GitHub Actions"

gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
  --location=global \
  --workload-identity-pool="$POOL_ID" \
  --display-name="GitHub" \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.actor=assertion.actor,attribute.repository_owner=assertion.repository_owner" \
  --attribute-condition="assertion.repository=='$REPO'"

gcloud iam service-accounts create "$SA_ID" --display-name="GitHub Terraform"

SA_EMAIL="$SA_ID@$PROJECT_ID.iam.gserviceaccount.com"

# Scoped roles for plan/apply. Broaden only if something fails.
for ROLE in \
  roles/compute.admin \
  roles/iam.serviceAccountAdmin \
  roles/iam.serviceAccountUser \
  roles/secretmanager.admin \
  roles/serviceusage.serviceUsageAdmin \
  roles/resourcemanager.projectIamAdmin; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:$SA_EMAIL" \
    --role="$ROLE" --condition=None
done

gcloud storage buckets add-iam-policy-binding "gs://$STATE_BUCKET" \
  --member="serviceAccount:$SA_EMAIL" \
  --role=roles/storage.objectAdmin

gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL_ID/attribute.repository/$REPO"

echo "GCP_WORKLOAD_IDENTITY_PROVIDER=projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL_ID/providers/$PROVIDER_ID"
echo "GCP_SERVICE_ACCOUNT=$SA_EMAIL"
```

### 3. GitHub configuration

Create a GitHub Environment named `oracle-demo` (Settings → Environments). Gate deploy and
destroy on that environment so they stay manual.

| Kind | Name | Value |
|---|---|---|
| Variable | `GCP_PROJECT_ID` | `lakeshift-demo-79905` |
| Variable | `TF_STATE_BUCKET` | the bucket from step 1 |
| Variable | `GCP_WORKLOAD_IDENTITY_PROVIDER` | printed above |
| Variable | `GCP_SERVICE_ACCOUNT` | printed above |
| Secret | `ORACLE_ADMIN_PASSWORD` | strong SYSTEM password (letters/numbers) |
| Secret | `ORACLE_DEMO_PASSWORD` | strong password for `lakeshift_demo` |

Optional: `ALLOWED_SOURCE_RANGES` as a JSON array string, e.g. `["203.0.113.10/32"]`. If unset,
Terraform keeps the default `0.0.0.0/0` so Streamlit Cloud can reach the demo.

**Fallback auth (avoid if you can):** store a service-account JSON key as secret
`GCP_SA_KEY` and the workflows will use it when `GCP_WORKLOAD_IDENTITY_PROVIDER` is empty.
Prefer Workload Identity Federation so no long-lived key sits in GitHub.

## Deploy

1. Open **Actions → Deploy Oracle demo → Run workflow**.
2. Choose `apply` (or `destroy` to tear everything down).
3. Confirm in the `oracle-demo` environment if you added a required reviewer.
4. Read `external_ip` from the job summary / Terraform output.
5. Put that IP and `ORACLE_DEMO_PASSWORD` into Streamlit **Settings → Secrets** (see
   `docs/cloud-oracle-setup.md`).

Pull requests that touch `infra/` run `fmt`, `validate`, and `plan` automatically.

## Import existing resources

If the old manually created VM and firewall are still around and you want Terraform to adopt
them instead of creating duplicates:

```bash
cd infra/terraform
export TF_VAR_oracle_admin_password='...'
export TF_VAR_oracle_demo_password='...'
terraform init -backend-config="bucket=$STATE_BUCKET"
terraform import -var="project_id=lakeshift-demo-79905" \
  google_compute_firewall.oracle_demo \
  projects/lakeshift-demo-79905/global/firewalls/allow-oracle-demo
terraform import -var="project_id=lakeshift-demo-79905" \
  google_compute_instance.oracle \
  projects/lakeshift-demo-79905/zones/asia-south1-a/instances/lakeshift-oracle
```

Then run `terraform plan` and reconcile drift. The first apply may replace the VM if boot disk
or metadata differ; that is expected when moving from the hand-built instance to the managed
startup script. If you would rather start clean, delete the old VM and firewall in the console
and run apply with no import.

Secret Manager secrets are new; import is not needed for them.

## Local commands

```bash
cd infra/terraform
terraform fmt -check
terraform init -backend=false
terraform validate
# With credentials + backend:
terraform init -backend-config="bucket=$STATE_BUCKET"
terraform plan -var="project_id=lakeshift-demo-79905"
```

## Stop vs destroy

- **Stop billing for compute only:**  
  `gcloud compute instances stop lakeshift-oracle --zone=asia-south1-a`  
  The public IP can change on the next start; update Streamlit `ORACLE_HOST`.
- **Remove the stack:** run the workflow with `destroy`, or `terraform destroy` locally.
