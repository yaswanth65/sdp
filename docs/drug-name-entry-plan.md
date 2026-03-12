# Drug Name Entry Plan

## Goal

Replace manual drug ID entry with interactive name-based search while preserving the current model contract, which expects BioKG drug node IDs.

## Current Constraints

- The prediction routes currently require `drug1_id` and `drug2_id`.
- The trained KGNN model uses BioKG graph node indices, not DrugBank IDs or free-text names.
- The repo already has two useful data sources:
  - `dataset/biokg/.../mapping/drug_entidx2name.csv.gz` after the BioKG dataset finishes downloading. This is the source of truth for BioKG drug node ID to graph drug name.
  - `backend/drugbank_data/drugbank_slim.json`, which contains DrugBank metadata such as `name`, `drugbank_id`, and sometimes `pubchem`.

## Recommended Approach

1. Build a local drug search index.
   - Parse the BioKG drug mapping file and load `drug_id -> graph_name`.
   - Normalize names to lowercase and strip punctuation for matching.
   - Store aliases alongside the primary name where possible.

2. Enrich the BioKG mapping with DrugBank metadata.
   - Use PubChem CID when available to connect BioKG names like `CID...` to DrugBank entries.
   - Use exact normalized name matching as a secondary fallback.
   - Produce a unified record such as `bio_kg_id`, `display_name`, `drugbank_id`, `description`, and `match_source`.

3. Expose a search API.
   - Add an endpoint like `/drug_search?q=asp`.
   - Return a small ranked result list with `id`, `label`, and optional metadata.
   - Keep the existing numeric ID API contract unchanged underneath.

4. Update the UI to use interactive search.
   - Replace the two numeric inputs with text search boxes.
   - Add an autosuggest dropdown under each box.
   - Store the selected BioKG ID in hidden inputs that are still posted to `/predict`.
   - Show the selected resolved ID next to the chosen name for transparency.

5. Keep an advanced/manual path.
   - Preserve a collapsible manual ID section for debugging and power users.
   - This avoids blocking development when a name cannot be resolved confidently.

6. Extend batch upload later.
   - Support either `drug1_id,drug2_id` or `drug1_name,drug2_name` columns.
   - Resolve names to IDs server-side before scoring.
   - Include a resolution-status column in the output CSV.

## Implementation Order

1. Finish BioKG download and confirm the drug mapping file path.
2. Create a reusable loader for BioKG drug ID-to-name mappings.
3. Add a normalized in-memory search index and `/drug_search` endpoint.
4. Swap the two home-page fields to name-based autosuggest inputs with hidden IDs.
5. Add batch name resolution support.
6. Add tests for exact match, prefix match, unknown drug names, and ambiguous matches.

## Why This Design

- It keeps the model layer unchanged.
- It uses the repo's real BioKG node IDs instead of inventing a separate ID system.
- It gives users a much better input experience without losing traceability between displayed drug names and model inputs.