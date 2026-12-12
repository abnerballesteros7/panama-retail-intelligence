# PRI Demo Center

The public route `?demo=1` is gated by one shared email/password pair stored in Streamlit secrets. It does not create a Supabase client and does not read or write customer tables.

## Streamlit secrets

```toml
PRI_DEMO_EMAIL = "demo@pri.local"
PRI_DEMO_PASSWORD = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
```

Set a unique password of at least 20 characters. Never commit the password to GitHub or share it in this document.

## Data isolation and persistence

The interactive Demo Center uses a dedicated SQLite database. It is separate from all Supabase projects and is populated only with synthetic starter records. The database path can be configured with `PRI_DEMO_DB_PATH`.

For durable persistence on Streamlit Community Cloud, mount or provision a persistent volume and point `PRI_DEMO_DB_PATH` to it. The default repository-local path is suitable for local development and testing only; Community Cloud local files must not be assumed to survive restarts or redeployments.

## Current interactive modules

- Summary and low-stock alerts
- Product creation, editing, activation/deactivation and search
- Sales tickets with automatic stock deduction
- Inventory entries and exits with negative-stock protection
- CSV product import with row-level validation feedback
- Price updates and history storage
- CSV exports for products, sales and movements
- FoodTrace lot receiving, expiry tracking, transfers and dispatches, with movements reflected in general inventory
- PRI AI natural-language analysis through the registered Qwen adapter, using only a bounded synthetic snapshot from the DemoStore; no Supabase client, customer tables, or write tools are available in this route
- Reset to the synthetic baseline

## PRI AI Demo configuration

The conversational demo assistant reuses `QWEN_API_KEY` and `QWEN_BASE_URL` from Streamlit Secrets and the registered model `@cf/qwen/qwen3.8-27b`. It does not load the production global model setting or call the authenticated PRI AI orchestrator. Provider quota and availability still apply; no unlimited usage is promised. If the provider is not configured, the assistant reports that it is unavailable.
