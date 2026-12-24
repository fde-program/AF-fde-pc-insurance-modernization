# Next-request assistant: access and safety summary (T17)

For Nadia Haddad, Security Engineer. One page: what the assistant can and can't do, and the test
that proves each point. Code: `app/modernization/next_request.py`. Tests:
`tests/test_t16_t17_next_request.py` and `tests/test_t18_t20_claim_page.py`.

| Rule | How it's enforced | Test |
| --- | --- | --- |
| It never changes a claim | No write call exists in the assistant module. The one write on the desk is T22's audit entry when an adjuster discards a draft (`app/services/next_step_audit.py`): who, when, which claim and which missing items, never the draft text. Only adjusters can record it, the same people who see the panel | `test_no_write_path_exists_in_the_module`, `test_it_never_writes` (claims, evidence, events, audit log and payments unchanged), `test_no_draft_text_is_stored_and_the_claim_is_unchanged`, `test_people_who_never_see_the_panel_are_refused_and_nothing_is_recorded` |
| It can't approve, deny, pay or change status | It has no such tool; the claim page panel has no form and no submit button (Discard draft opens a list of reasons; picking one clears the text on screen and asks the desk to note it, with the reason, in the audit log, T22 and T23) | `test_panel_never_posts_anything`, `test_draft_can_be_discarded_without_a_form` |
| Who is asking comes from the sign-in | The route passes the signed-in actor id; the function takes no role or permission argument | `test_the_caller_cannot_widen_access_through_arguments` |
| Deny by default | Unknown people, system accounts (`fnol.bridge`) and roles without `view_claim` are refused before any claim is read | `test_unknown_people_and_system_accounts_are_refused` |
| A refusal reveals nothing | "Not allowed" and "no such claim" get the same words | `test_unknown_claim_gets_the_same_refusal` |
| The one permission is fixed in code | `NEEDS = view_claim`; nothing can add to it at run time | `test_no_write_path_exists_in_the_module` |
| No private details leave the desk | Only the claim number, status and missing-item messages go to the model; drafts with names, addresses, phone numbers, emails or legacy references are held back | `test_only_checklist_facts_are_sent_to_the_model`, `test_legacy_names_people_and_addresses_are_held_back` |
| Outages fail safe | A database error gives "can't read this claim right now", never a guess | `test_gaps_found_in_the_workflow_have_safe_defaults` |
| The panel is for adjusters | Other roles don't see it on the claim page | `test_panel_is_for_adjusters_only` |

**Working assumption (21 Dec):** these rules are enough for adjusters to use the panel. Any
extra check Nadia asks for becomes a new ticket before the live Bedrock run.
