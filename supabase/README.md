# Database migrations

Raikou's Postgres schema lives in [`migrations/`](migrations) and is applied to the Supabase project **in filename order**.

```bash
supabase db push          # Supabase CLI, linked to the project
```

Or run each new file in the Supabase SQL editor, oldest first.

## Naming

```
<UTC timestamp>_m<milestone>_<what it does>.sql
20261118000000_m9_optical_selection_chat_modes.sql
```

Milestones (`m1`–`m9`) are explained in the [glossary](../docs/system-design.md#20-glossary-and-milestone-names).

## Rules

- Never edit a migration that has been applied; add a new one.
- Make migrations idempotent (`if not exists`, `add value if not exists`, `create or replace`).
- Apply migrations **before** deploying code that depends on them, and keep them backward-compatible with the code already running.
- A new enum value used from Python needs the matching Python constant and the stage-enum parity test updated in the same change.

Table-by-table reference: [docs/data-model.md](../docs/data-model.md).
