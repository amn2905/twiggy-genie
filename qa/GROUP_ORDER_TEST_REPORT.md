# Twiggy Genie — Collaborative Group Order QA Report

- **Raw Data:** [qa/results/group_order_results.json](results/group_order_results.json)
- **Automated Tests:** `commerce-api/tests/test_groups_and_suggestions.py` (`PASS`), `test_qa_security_regressions.py` (`PASS`), live QA (`12 / 12 PASS`), Playwright UI flow (`create_group_page_flow` + `invite_link_uses_hash_fragment_only` `PASS`).

## 1. Verified Scenarios

| Check | Result | Detail |
| --- | --- | --- |
| Group creation on open restaurant `R001` | PASS | `201 Created`; closed `R013` rejected `409` |
| Invite security | PASS | Raw `tg_inv_*` returned once, SHA-256 stored; URL uses `#invite=...` fragment only; rotation, revocation, expiration, and usage-limit (`3/3` → `409`) verified |
| Multi-user joining (3+ participants) | PASS | Host (`veg`), authenticated member (`jain`), authenticated allergic member (`veg`, `peanut`), guest (`eggetarian`, `peanut`) via scoped `X-Group-Member-Token` |
| Authenticated safety floor (`QA-005`) | PASS | Authenticated member submitting `diet: "nonveg", allergens: []` retained saved `veg` + `["peanut"]` floor |
| Per-member independent guardrails | PASS | Jain rejected non-Jain dish `409`; peanut-allergic member rejected peanut dish `409`; `NULL` allergen metadata conservatively rejected (`ALLERGEN_DATA_UNKNOWN`) |
| Ownership & isolation | PASS | Outsider blocked `403`; member cannot edit/delete host item `403`; guest cannot lock/checkout |
| Evicted guest SSE revocation (`QA-003`) | PASS | Live stream emitted `event: group.revoked` and closed immediately upon host removal |
| Live approval price-drift check (`QA-004`) | PASS | Changing dish price after preview caused `approve-budget-override` to return `409 CART_MODIFIED_AFTER_PREVIEW` |
| Consolidated checkout & dedup | PASS | Dual independent approvals enforced; exactly one consolidated order placed (`201`, `3` attributed line items); duplicate confirm rejected `409` |

## 2. Limitations

- **Payment splitting** is not implemented (host places a single consolidated order).
- **Group chat / per-item dietary notes** are out of scope.
