# Judge demo Oracle on Google Cloud

The hosted Streamlit app needs an Oracle it can reach to run the full live migration. This is a
throwaway database on a Google Cloud VM that holds **only synthetic sample data**. Real customer
data never goes here; in production LakeShift brings the code to the data (see README).

Each live run recreates its tables and loads the sample CSVs itself, so no seed script is needed.

The supported path is Terraform plus a GitHub Actions deploy. The old click-by-click `gcloud`
steps are kept at the bottom only as a reference.

## What you get

- An `e2-medium` Ubuntu 22.04 VM (`lakeshift-oracle`) in `asia-south1-a`
- Firewall rule `allow-oracle-demo` on tcp:1521 (source ranges are a Terraform variable)
- Docker running `gvenzl/oracle-free:23-slim` as container `oracle` with `--restart unless-stopped`
- Demo user `lakeshift_demo` in `FREEPDB1` (created by the image via `APP_USER`)
- Passwords stored in Google Secret Manager, not in git and not in instance metadata
- Terraform output `external_ip` for Streamlit `ORACLE_HOST`

Default project in the docs: `lakeshift-demo-79905`. Change the GitHub variable if yours differs.

## One-time setup

Follow the longer checklist in [`infra/terraform/README.md`](../infra/terraform/README.md). Short version:

1. Create a GCS bucket for Terraform state (versioning on).
2. Create a Workload Identity pool/provider and a deploy service account, then grant it compute,
   Secret Manager, and state-bucket access. The README has the exact `gcloud` commands.
3. In the GitHub repo, create an Environment named `oracle-demo`.
4. Add these repository variables and secrets:

| Kind | Name | Purpose |
|---|---|---|
| Variable | `GCP_PROJECT_ID` | GCP project id |
| Variable | `TF_STATE_BUCKET` | State bucket name |
| Variable | `GCP_WORKLOAD_IDENTITY_PROVIDER` | Full provider resource name |
| Variable | `GCP_SERVICE_ACCOUNT` | Deploy service account email |
| Variable | `ALLOWED_SOURCE_RANGES` (optional) | JSON list of CIDRs, e.g. `["x.x.x.x/32"]` |
| Secret | `ORACLE_ADMIN_PASSWORD` | Oracle SYSTEM password |
| Secret | `ORACLE_DEMO_PASSWORD` | Password for `lakeshift_demo` |

Use letters and numbers only for the Oracle passwords.

If Workload Identity is not ready yet, you can temporarily add secret `GCP_SA_KEY` with a
service-account JSON key. Prefer Workload Identity and delete the key when you can.

## Deploy (one click)

1. Open **Actions → Deploy Oracle demo → Run workflow**.
2. Choose **apply**, run it, and approve the `oracle-demo` environment if you require reviewers.
3. When the job finishes, open the summary and copy `external_ip`.
4. First boot pulls the image and creates the database; give it a few minutes, then check
   `sudo docker logs oracle` over SSH if you want to watch progress.

Pull requests that change `infra/` run `terraform fmt`, `validate`, and (once GCP auth is
configured) `plan`.

## Point Streamlit at the VM

In the hosted app, **Settings → Secrets** (never commit these):

```toml
ORACLE_HOST = "<external_ip from terraform output>"
ORACLE_PORT = "1521"
ORACLE_USER = "lakeshift_demo"
ORACLE_PASSWORD = "<same value as ORACLE_DEMO_PASSWORD>"
ORACLE_SERVICE = "FREEPDB1"
JUDGE_ACCESS_CODE = "<pick a code>"
LIVE_RUNS_PER_DAY = "10"
```

## Tighten the firewall

Streamlit Community Cloud has no fixed outbound IP, which is why the default source range is
`0.0.0.0/0`. The protections around that are synthetic data only, a non-admin demo user, a
strong password, the judge access code, and the daily run cap.

When you can lock it down, set repository variable `ALLOWED_SOURCE_RANGES` to a JSON list of
CIDRs and re-run **apply**. Example: `["203.0.113.10/32"]`.

## Stop or destroy

| Goal | How |
|---|---|
| Pause compute | `gcloud compute instances stop lakeshift-oracle --zone=asia-south1-a` |
| Resume | `gcloud compute instances start lakeshift-oracle --zone=asia-south1-a` |
| Tear down the stack | Actions → Deploy Oracle demo → Run workflow → **destroy** |

A stopped VM still bills for the disk (about $3/month). The public IP can change on start, so
update `ORACLE_HOST` after a restart. At list prices in Mumbai, running 24/7 is about
**$30–35 a month**.

## Import the existing VM (optional)

If `lakeshift-oracle` and `allow-oracle-demo` still exist from the manual setup and you want
Terraform to manage them:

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
terraform plan -var="project_id=lakeshift-demo-79905"
```

Expect some drift on the first plan (startup script, service account, labels). Applying may
replace the VM; that is fine for this throwaway demo. If you would rather not keep the old
instance, delete it and the firewall in the console and run **apply** with a clean slate.

---

## Manual setup (legacy reference)

Only use this if you are not ready for Terraform yet.

### 1. Project and billing (PowerShell)

```powershell
$P = "lakeshift-demo-$(Get-Random -Minimum 10000 -Maximum 99999)"
gcloud projects create $P --name="LakeShift Demo"
gcloud billing projects link $P --billing-account=<BILLING_ACCOUNT_ID>
gcloud config set project $P
gcloud services enable compute.googleapis.com
```

### 2. VM and firewall

```powershell
gcloud compute instances create lakeshift-oracle --zone=asia-south1-a --machine-type=e2-medium --image-family=ubuntu-2204-lts --image-project=ubuntu-os-cloud --boot-disk-size=30GB --tags=oracle-demo
gcloud compute firewall-rules create allow-oracle-demo --allow=tcp:1521 --target-tags=oracle-demo --source-ranges=0.0.0.0/0
```

### 3. Docker and Oracle (on the VM)

```powershell
gcloud compute ssh lakeshift-oracle --zone=asia-south1-a
```

```bash
sudo apt-get update && sudo apt-get install -y docker.io
read -s -p "New Oracle SYSTEM password: " OPW; echo
read -s -p "Demo user password: " DPW; echo
sudo docker run -d --name oracle --restart unless-stopped -p 1521:1521 \
  -e ORACLE_PASSWORD="$OPW" \
  -e APP_USER=lakeshift_demo \
  -e APP_USER_PASSWORD="$DPW" \
  gvenzl/oracle-free:23-slim
sudo docker logs -f oracle   # wait for "DATABASE IS READY TO USE!", then Ctrl+C
```

### 4. Test from your laptop

```powershell
$IP = gcloud compute instances describe lakeshift-oracle --zone=asia-south1-a --format="get(networkInterfaces[0].accessConfigs[0].natIP)"
Test-NetConnection $IP -Port 1521   # expect TcpTestSucceeded : True
```
