# API (Phase 1)

All paths start with `/api`. JSON keys are camelCase. Layers are numbered from 1;
token indexes are 0-based positions in the sentence.

Send `Authorization: Bearer <accessToken>` from `/auth/login`. While the frontend has no
login screen, set `DEV_USER_EMAIL` in `.env` and requests without a token act as that user.

| Method | Path | Used by | Notes |
|---|---|---|---|
| POST | `/auth/register` | Sign up | `{email, password, displayName}` → `{accessToken, user}`; 409 if email taken |
| POST | `/auth/login` | Sign in | `{email, password}` → `{accessToken, user}` |
| GET | `/auth/me` | Top bar | `{id, email, name, initials}` |
| GET | `/projects?search=` | Home | Projects the user is a member of, with `stats`, `completion` (% of sentences with at least one entity), `annotators`, `role` |
| GET | `/tokenizers` | Step 1 | `[{value, label, description, available}]` |
| POST | `/tokenize` | Step 2 | `{tokenizer, sentences:[{id, text}]}` → `{sentences:[{id, tokens}]}`; 503 if the tokenizer is not installed |
| GET | `/entity-type-catalog` | Step 4 | The 80 guideline types: `{id, code, label, group, color}` |
| POST | `/entity-type-catalog` | Step 4 | `{code, label, group?, color?}`; 409 if the code exists |
| POST | `/projects` | Step 6 | Creates everything in one transaction (below); 409 if the name is taken |
| GET | `/projects/{id}` | Sidebar, header | Same shape as a Home card |
| GET | `/projects/{id}/batches` | Header | Batches the user can open: `{id, name, purpose, sentenceCount, access}` |
| GET | `/projects/{id}/entity-types` | Legend, tag editor | `{id, code, label, group, color, nestable}` |
| GET | `/batches/{id}/sentences?page=&pageSize=&sentenceId=` | Grid | `{items:[{id, text, tokens:[{id, text, tags:[…one per layer]}]}], total, layers}` |
| POST | `/projects/{id}/validate` | Grid (each edit) | `{tags:[[layer1, layer2, …], …]}` → `{valid, errors:[{tokenIndex, layer, code, message}]}` |
| PUT | `/batches/{id}/annotations` | Save | `{changes:[{tokenId, layer, tag}]}` → `{savedAt, created, updated, unchanged}` |

## POST /projects body

```json
{
  "name": "Burmese-NestedNER pilot",
  "description": "…",
  "language": "my",
  "tokenizer": "oppaword",
  "mode": "nested",
  "layers": 3,
  "entityTypes": [{"code": "PER", "label": "Person", "color": "#60a5fa", "nestable": true}],
  "nestingRules": [{"parent": "FAC_BRIDGE", "child": "PER"}],
  "document": {"name": "pilot.csv", "format": "csv", "columnMapping": {"word": "token", "tag1": "layer1"}},
  "sentences": [{"sourceId": "1", "tokens": [{"text": "ဦး", "tags": ["B-PER"]}, {"text": "ပိန်", "tags": ["E-PER"]}]}]
}
```

- `tags` holds the mapped tag columns, one per layer; leave it out when the file has none.
- Each entity type's `nestable` defaults to `true`; the wizard's `nested` field name is accepted too.
- `nestingRules` is optional. Without it any type may be a parent, and only `nestable` types may be children.
- Imported tags that break BIOES rules are kept and show red in the grid. Unparseable tags, unknown
  entity types and tags beyond `layers` are rejected with 422 `{unknownTypes, problems}`.
- The response is a project card plus `defaultBatchId` (the "Default batch" holding every sentence).

## Validation (validate and save)

Error `code`s: `invalid_tag`, `unknown_type`, `not_closed`, `orphan`, `type_mismatch` (BIOES; same
messages as `frontend/src/utils/bioes.ts`), `too_deep` (layer beyond the project),
`no_parent`, `crossing`, `same_boundaries` (a nested span must sit strictly inside a span on the
layer above), `not_nestable`, `nesting_rule`.

Save checks each touched sentence as a whole. If anything is invalid it saves nothing and returns
422 `{message, errors:[{sentenceId, tokenIndex, layer, code, message}]}`. Every created or changed
tag writes an `annotation_audit_log` row in the same transaction.
