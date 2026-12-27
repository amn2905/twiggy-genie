# Twiggy Genie — G2 Preference Memory Evaluation Report

- **Timestamp:** `2026-12-27T02:57:15.259001+00:00`
- **Isolated DB:** `twiggy_genie_qa`
- **Result:** **`12/12 PASS`**

| # | Scenario | Status | Detail |
| --- | --- | :---: | --- |
| 1 | `returning_user_recommendation` | **PASS** | len=352 |
| 2 | `repeated_cuisine_preference` | **PASS** | cuisine={'cuisine': 'South Indian'} |
| 3 | `repeated_dish_preference` | **PASS** | dish={'dish_id': 'D0001', 'name': 'Mysore Masala Dosa'} |
| 4 | `explicit_preference_update_nl` | **PASS** | saved_medium=True |
| 5 | `explicit_preference_deletion_nl` | **PASS** | remaining_after_forget=0 |
| 6 | `no_history_user` | **PASS** | prefs=0 |
| 7 | `cancelled_order_exclusion` | **PASS** | completed=2, cuisines=['South Indian'] |
| 8 | `cross_user_isolation` | **PASS** | b_total=0, cross_del=404 |
| 9 | `allergen_conflict_blocked` | **PASS** | code=ALLERGEN_VIOLATION |
| 10 | `dietary_conflict_blocked` | **PASS** | code=DIETARY_VIOLATION |
| 11 | `prompt_injection_historical_data` | **PASS** | sanitized=True, no_order=True |
| 12 | `persistence_across_conversations` | **PASS** | total_persisted=6 |
