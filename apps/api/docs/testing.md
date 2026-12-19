# Testing

This page says which tests prove each business workflow, and how to run them. `tests/test_testing_doc.py` fails if a test named here is renamed or deleted, so the map stays true.

## Running the tests

- **Everything, the way CI runs it:** run `make db-up`, export the `TEST_DATABASE_URL` it prints, then run `make test`.
- **The API only:** from `apps/api`, run `scripts/py pytest`. Unit tests need no database; `tests/integration/` needs `TEST_DATABASE_URL`.
- **One file:** `scripts/py pytest tests/integration/test_concurrency.py`.
- **The browser journeys:** `make e2e`. These run locally and never in CI (see `apps/e2e/README.md`).

The tests never reach a real outside service. The AI provider is a fake (`tests/ai_fakes.py`), and so is Paystack (`tests/integration/test_payments.py`, `tests/integration/test_billing.py`).

## Business workflows

| #   | Workflow                                    | Proven by                                                                                                                                                                                       |
| --- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Individual registration and login           | `tests/integration/test_auth.py::test_register_returns_a_token_that_works`, `tests/integration/test_auth.py::test_login_with_the_oauth2_form_returns_a_plain_token_body`                        |
| 2   | Organisation registration and login         | `tests/integration/test_organisation_signup.py::test_an_organisation_sign_up_creates_the_organisation_with_its_owner`                                                                           |
| 3   | Organisation name uniqueness                | `tests/integration/test_organisation_signup.py::test_a_taken_name_is_409_and_leaves_no_account_behind`, `tests/integration/test_organisation_signup.py::test_names_are_compared_without_case_spacing_or_unicode_form` |
| 4   | Organisation membership and access isolation | `tests/integration/test_organisation_users.py::test_adding_needs_an_existing_account_in_no_other_organisation`, `tests/integration/test_route_access.py::test_another_organisation_is_out_of_reach_even_for_its_owner` |
| 5   | Invitation creation                         | `tests/integration/test_billing.py::test_an_invitation_costs_a_credit_and_a_revoked_one_gives_it_back_once`, `tests/integration/test_invitation_management.py::test_bulk_invitations_go_through_the_queue_and_never_twice` |
| 6   | Invitation acceptance                       | `tests/integration/test_invitation_links.py::test_only_the_invited_account_can_accept`, `tests/integration/test_invitation_links.py::test_revoked_and_expired_invitations_cannot_be_accepted`   |
| 7   | Invitation consent                          | `tests/integration/test_org_assessments.py::test_invite_accept_with_consents_take_and_see_results`, `tests/integration/test_privacy.py::test_consents_are_per_person_and_checked`               |
| 8   | Assessment creation                         | `tests/integration/test_org_assessments.py::test_build_approve_publish_and_versions_never_change`                                                                                               |
| 9   | Question generation                         | `tests/integration/test_org_assessments.py::test_generating_with_ai_writes_the_draft`, `tests/integration/test_question_bank.py::test_generated_questions_are_checked_deduplicated_reviewed_and_stored` |
| 10  | Question validation                         | `tests/test_question_bank_unit.py::test_generated_questions_that_break_the_rules_are_dropped`, `tests/integration/test_question_gate.py::test_questions_that_are_not_active_are_never_served`    |
| 11  | Assessment versioning                       | `tests/integration/test_engine_core.py::test_only_a_published_version_starts_and_sent_invitations_keep_theirs`, `tests/integration/test_question_bank.py::test_an_edit_adds_a_version_and_an_unchanged_question_does_not` |
| 12  | Assessment attempt creation                 | `tests/integration/test_invitation_links.py::test_accepting_starts_the_test_for_free`, `tests/integration/test_credits_for_tests.py::test_starting_a_paid_test_takes_its_credits_once`          |
| 13  | Assessment submission                       | `tests/integration/test_engine_core.py::test_saves_and_submits_are_idempotent`, `tests/integration/test_journey.py::test_full_learner_journey`                                                  |
| 14  | Scoring                                     | `tests/test_adaptive_engine.py::test_the_score_shown_is_right_answers_out_of_all_the_questions`, `tests/test_question_bank_unit.py::test_choice_answers_are_scored_without_ai`                  |
| 15  | AI report generation                        | `tests/integration/test_ai_candidate_reports.py::test_the_report_is_written_once_after_scoring_and_never_changes_the_result`, `tests/integration/test_results_and_reports.py::test_asking_twice_makes_one_report` |
| 16  | Learning-path generation                    | `tests/integration/test_learning_paths.py::test_a_test_with_weaknesses_builds_a_path_of_those_weaknesses_only`, `tests/integration/test_learning_paths.py::test_the_ai_job_replaces_the_plain_plan` |
| 17  | Public result verification                  | `tests/integration/test_result_verification.py::test_a_public_result_verifies_with_its_signature_and_withdrawing_revokes_it`                                                                    |
| 18  | Paystack payment verification               | `tests/integration/test_payments.py::test_coming_back_from_paystack_checks_the_payment`, `tests/integration/test_payments.py::test_a_wrong_amount_does_not_pay`                                 |
| 19  | Webhook idempotency                         | `tests/integration/test_payments.py::test_the_webhook_pays_once_and_adds_the_credits_once`, `tests/integration/test_billing.py::test_an_organisation_buys_credits_once_however_often_it_is_told` |
| 20  | Credit allocation and deduction             | `tests/integration/test_billing_journey.py::test_buy_invite_refund`, `tests/integration/test_credits_for_tests.py::test_a_paid_test_without_credits_is_a_402_and_starts_nothing`               |
| 21  | Admin login                                 | `tests/integration/test_admin.py::test_sign_in_sets_a_strict_admin_only_cookie`, `tests/integration/test_admin.py::test_only_the_password_change_works_until_the_temporary_password_is_replaced` |
| 22  | Admin access restrictions                   | `tests/integration/test_admin.py::test_a_learners_session_never_opens_the_admin_area`, `tests/integration/test_admin_management.py::test_every_new_route_needs_an_admin_who_replaced_the_password` |
| 23  | AI provider switching                       | `tests/integration/test_ai_gateway.py::test_a_refused_key_goes_to_the_fallback_model`, `tests/integration/test_ai_gateway.py::test_the_admins_task_settings_choose_the_model_and_limits`        |
| 24  | AI usage tracking                           | `tests/integration/test_ai_gateway.py::test_a_call_returns_the_checked_answer_and_records_tokens_and_cost`, `tests/integration/test_admin_ai.py::test_usage_report_and_balance_keep_estimates_apart` |
| 25  | Existing API compatibility                  | `tests/test_check_api_compat.py::test_the_committed_openapi_json_is_compatible_with_itself`, `tests/test_app.py::test_login_keeps_the_standard_oauth2_token_body`; `make api-compat` against `origin/main` |
| 26  | Existing learning-path functionality        | `tests/integration/test_me_routes.py::test_my_attempts_levels_and_pathway`, `tests/integration/test_learning_paths.py::test_items_are_marked_done_and_undone_and_the_target_can_change`         |
| 27  | Existing Netlify deployment                 | `make build` builds web, landing and admin as Netlify does; after a deploy, `SITE_URL=… node apps/web/scripts/live-check.mjs` (the `live-check.yml` workflow) checks the live site            |

## Risk areas

| Risk                              | Proven by                                                                                                                                                                                          |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Race conditions                   | `tests/integration/test_organisation_signup.py::test_two_sign_ups_for_one_name_at_the_same_moment_make_one_organisation`, `tests/integration/test_login_limits.py::test_parallel_wrong_passwords_cannot_get_past_the_limit` |
| Duplicate invitations             | `tests/integration/test_concurrency.py::test_the_same_invitation_sent_twice_at_once_is_made_and_paid_once`, `tests/integration/test_recruiter.py::test_the_same_email_twice_is_a_409`             |
| Duplicate submissions             | `tests/integration/test_engine_core.py::test_saves_and_submits_are_idempotent`, `tests/integration/test_engine_core.py::test_an_adaptive_answer_sent_again_is_not_applied_twice`                   |
| Duplicate payment processing      | `tests/integration/test_concurrency.py::test_a_payment_told_three_times_at_once_adds_its_credits_once`, `tests/integration/test_renewals.py::test_a_renewal_paid_by_webhook_later_counts_once`      |
| Cross-organisation data access    | `tests/integration/test_org_assessments.py::test_viewers_read_and_other_organisations_get_404`, `tests/integration/test_privacy.py::test_someone_elses_export_is_a_404`                          |
| Concurrent credit deductions      | `tests/integration/test_concurrency.py::test_two_invitations_at_once_spend_the_last_credit_once`, `tests/integration/test_concurrency.py::test_a_paid_test_started_twice_at_once_is_one_attempt_and_one_charge` |
| AI failures during generation     | `tests/integration/test_org_assessments.py::test_when_the_ai_is_down_generation_fails_visibly_and_can_be_asked_again`, `tests/integration/test_ai_gateway.py::test_when_every_try_fails_the_caller_gets_ai_unavailable` |
| AI failures during results        | `tests/integration/test_engine_core.py::test_an_unavailable_ai_is_tried_again_later_without_grading_twice`, `tests/integration/test_results_and_reports.py::test_a_report_that_cannot_be_made_is_failed_until_asked_again`, `tests/integration/test_learning_paths.py::test_when_the_ai_fails_the_plain_plan_stays` |
| Network interruptions             | `tests/integration/test_payments.py::test_paystack_down_at_checkout_is_a_503_and_saves_nothing`, `tests/integration/test_errors_and_validation.py::test_a_failed_save_is_not_reported_as_success` |
| Assessment timeout behaviour      | `tests/integration/test_test_taking.py::test_an_expired_test_with_enough_answers_is_scored`, `tests/integration/test_engine_core.py::test_answers_arriving_within_the_grace_still_count`, `tests/integration/test_engine_core.py::test_the_sweeper_closes_attempts_nobody_has_open` |

The browser journeys in `apps/e2e/` also pay through a fake Paystack and get AI answers from a fake OpenAI (`apps/e2e/fake-services.ts`). Failures, retries and races on those paths are proven only by the tests above.
