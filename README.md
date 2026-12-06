# LakeShift

![LakeShift: PL/SQL to Snowflake SQL, proven row by row](docs/cover.jpg)

**Migrate legacy Oracle PL/SQL to Snowflake SQL, and prove every result row by row.**

LakeShift reads Oracle ETL (procedures, packages, cursor loops, hierarchical queries),
translates it to Snowflake SQL, then runs both versions on the same data and compares every
row. A translation is only done when Snowflake returns exactly what Oracle returns — including
the awkward cases like `''` vs NULL, `CONNECT BY`, and date arithmetic.

Built for the **Nebius × NVIDIA Hackathon 2026**. Default models are NVIDIA Nemotron on Nebius
Token Factory; you can point the same ladder at Azure OpenAI, Anthropic, Gemini, or any
OpenAI-compatible endpoint.

**Live demo:** https://lakeshift-nebius-nemotron.streamlit.app/

**Demo video:** https://youtu.be/EiQDrdxvawM

## How it works

![LakeShift architecture](docs/architecture.png)

```mermaid
flowchart LR
    A[Legacy PL/SQL] --> B[Planner]
    B --> C[Translators]
    C --> D[Verifier]
    D -- PASS --> E[Migrated SQL + scorecard]
    D -- FAIL --> F[Researcher]
    F --> G[Fixer]
    G --> D
```

1. **Planner** — finds objects, risks, and run order.
2. **Translators** — draft one Snowflake `SELECT` per object (nano model, in parallel).
3. **Verifier** — runs Oracle and Snowflake on the same sample data and diffs every row (including day-2 increments).
4. **Researcher** — on failure, cites official Oracle / Snowflake docs via Tavily.
5. **Fixer** — repairs with nano → super → ultra only as needed, then verifies again.

On the recorded run: **6/6 objects PASS**, 5,685 rows compared, ~$0.06 on Nebius serverless.

## Quickstart

```bash
git clone https://github.com/suhail39ahmed/lakeshift.git
cd lakeshift
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # fill in keys (see below)
```

Minimal `.env` for the default Nebius provider:

```bash
LLM_PROVIDER=nebius
NEBIUS_API_KEY=...
ORACLE_PASSWORD=...          # local Docker Oracle
# Snowflake account vars — see Configuration
```

Start a private Oracle on loopback, then run the pipeline or the Streamlit UI:

```bash
docker compose up -d         # Oracle on 127.0.0.1:1521 only
python -m lakeshift run      # plan → translate → verify → fix
streamlit run app.py         # browse the last scorecard / try a live snippet
```

## Choose a model provider

Set `LLM_PROVIDER` in `.env` or Streamlit secrets. Three roles: **nano** (first drafts),
**super** (second repair), **ultra** (planner + hardest repairs).

| `LLM_PROVIDER` | Talks to | Required keys |
|---|---|---|
| `nebius` (default) | Nebius Token Factory | `NEBIUS_API_KEY` |
| `azure_openai` | Azure OpenAI | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT_NANO` / `_SUPER` / `_ULTRA` |
| `anthropic` | Anthropic Claude | `ANTHROPIC_API_KEY` |
| `gemini` | Google Gemini | `GEMINI_API_KEY` |
| `openai_compatible` | OpenAI, vLLM, Ollama, OpenRouter, … | `OPENAI_COMPAT_BASE_URL`, `OPENAI_COMPAT_API_KEY` (or `OPENAI_API_KEY`) |

Optional for every provider: `LLM_MODEL_NANO`, `LLM_MODEL_SUPER`, `LLM_MODEL_ULTRA`.
Full lists: [`.env.example`](.env.example), [`.streamlit/secrets.toml.example`](.streamlit/secrets.toml.example).

## Demo Oracle

**Local (private).** `docker compose up -d` runs `gvenzl/oracle-free` bound to `127.0.0.1:1521`
on an isolated Docker network. Use this for real or sample data that must not leave the machine.

**GCP (judge demo).** A throwaway VM with synthetic data only — Terraform + a manual
**Deploy Oracle demo** GitHub Action. One-time setup, apply/destroy, and Streamlit secrets:
[docs/cloud-oracle-setup.md](docs/cloud-oracle-setup.md) and
[infra/terraform/README.md](infra/terraform/README.md).

## Configuration

| Area | Keys | Notes |
|---|---|---|
| Provider | `LLM_PROVIDER`, role model overrides | See table above |
| Nebius extras | `NEBIUS_DEDICATED_BASE_URL`, `NEBIUS_NANO_MODEL`, `NEBIUS_STRUCTURED`, `NEBIUS_EFFORT_*` | Dedicated Nano endpoint is optional; [docs/dedicated-endpoint.md](docs/dedicated-endpoint.md) |
| Oracle | `ORACLE_HOST` (`127.0.0.1`), `ORACLE_PORT`, `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_SERVICE` (`FREEPDB1`) | Cloud demo uses a non-admin user |
| Snowflake | `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA` | Needed for full verify |
| Research | `TAVILY_API_KEY` | Official-docs lookup on failed objects |
| Hosted demo | `JUDGE_ACCESS_CODE`, `LIVE_RUNS_PER_DAY` | Guards live runs on Streamlit Cloud |

Never commit secrets. Prefer `.env` locally and Streamlit **Settings → Secrets** for the hosted app.

## Tests

```bash
python -m unittest discover -s tests -v
```

Offline tests cover provider selection and config parsing (no network or API keys).

## Project structure

```
app.py                 Streamlit demo UI
lakeshift/             Pipeline: planner, translator, verifier, fixer, llm, privacy, …
legacy/                Sample Oracle PL/SQL
migrated/              Last verified SQL + scorecard artifacts
data/                  Sample CSVs loaded by live runs
infra/terraform/       GCP Oracle demo (VM, firewall, Secret Manager)
docs/                  Cloud setup, dedicated endpoint, architecture assets
tests/                 Unit tests
docker-compose.yml     Local Oracle on 127.0.0.1
```

## Design notes (short)

- **Oracle is the answer key.** Full result-set diffs catch semantics that code review misses.
- **Model ladder.** Cheap nano does most work; super/ultra only after a failed proof.
- **Privacy.** Text values are masked before any model call (`lakeshift/privacy.py`).
- **Production shape.** Bring the code to the data: a worker next to Oracle returns only the scorecard; do not open 1521 for real customer data.

Latest recorded objects (all PASS): `load_stg_customers`, `load_dim_customer`, `load_fct_sales`,
`load_customer_points`, `load_referral_tree`, `load_order_gaps`.

## License

MIT — see [LICENSE](LICENSE). Issues and pull requests welcome.
