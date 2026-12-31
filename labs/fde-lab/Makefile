# Lab kit for the Forward Deployed Engineer Bootcamp. Run every target from labs/fde-lab/.
# All customers and data are synthetic.
.PHONY: preflight test restore-m1 restore-m1-solution m1-mock m1-score restore-m2 restore-m2-solution m2-carrier m2-queue m2-check m3-check m4-check db-up db-down db-reset psql restore-m5 restore-m5-solution m5-check

preflight:        ## check tools, memory, disk and ports
	uv run fde preflight

test:             ## run the kit's own tests
	uv run pytest -q

restore-m1:       ## put the module 1 diagnostic back to its starting files
	rm -rf m1 && cp -R ../m1/start m1
	@echo "PASS restore-m1"

restore-m1-solution:  ## replace your module 1 files with the reference solution
	rm -rf m1 && cp -R ../m1/solution m1
	@echo "PASS restore-m1-solution"

m1-mock:          ## start the practice orders API on port 8601 (Ctrl+C stops it)
	uv run python -m mocks.diag_orders 8601

m1-score:         ## score your module 1 diagnostic out of 100
	uv run python scripts/score_m1.py m1

restore-m2:       ## put the module 2 files back to their starting state
	rm -rf m2 && cp -R ../m2/start m2
	@echo "PASS restore-m2"

restore-m2-solution:  ## replace your module 2 files with the reference solution
	rm -rf m2 && cp -R ../m2/solution m2
	@echo "PASS restore-m2-solution"

m2-carrier:       ## start the practice carrier API on port 8611 (Ctrl+C stops it)
	uv run python -m mocks.carrier 8611

m2-queue:         ## start your exception queue on port 8600 (Ctrl+C stops it)
	cd m2 && uv run uvicorn queue_web:app --port 8600

m2-check:         ## check your module 2 work
	uv run python scripts/check_m2.py m2

m3-check:         ## check the three written notes of module 3
	@uv run fde doc check recap shipments; a=$$?; uv run fde doc check engineering-note shipments; b=$$?; uv run fde doc check scope-reply shipments; c=$$?; \
	if [ $$a -eq 0 ] && [ $$b -eq 0 ] && [ $$c -eq 0 ]; then echo "PASS m3-notes"; else echo "FAIL m3-notes: fix the lines above"; exit 1; fi

m4-check:         ## check your module 4 work (interview log, stakeholder map, discovery notes)
	uv run python scripts/check_m4.py

db-up:            ## start the lab database on port 5460 and wait until it is ready
	docker compose up -d --wait --wait-timeout 90 postgres

db-down:          ## stop the lab database (the data stays)
	docker compose down

db-reset:         ## throw the database away and build it again from db/*.sql
	docker compose down -v
	docker compose up -d --wait --wait-timeout 90 postgres

psql:             ## open a psql prompt on the lab database as the lab user
	docker compose exec postgres psql -U lab -d fde

restore-m5:       ## put the module 5 files back to their starting state
	rm -rf m5 && cp -R ../m5/start m5
	@echo "PASS restore-m5"

restore-m5-solution:  ## replace your module 5 files with the reference solution
	rm -rf m5 && cp -R ../m5/solution m5
	@echo "PASS restore-m5-solution"

m5-check:         ## check your module 5 work (the database must be running)
	uv run python scripts/check_m5.py m5

.PHONY: restore-m6 restore-m6-solution m6-check
restore-m6:       ## put the module 6 files back to their starting state
	rm -rf m6 && cp -R ../m6/start m6
	@echo "PASS restore-m6"

restore-m6-solution:  ## replace your module 6 files with the reference solution
	rm -rf m6 && cp -R ../m6/solution m6
	@echo "PASS restore-m6-solution"

m6-check:         ## check your module 6 work (options table and pilot agreement)
	uv run python scripts/check_m6.py m6

.PHONY: restore-m7 restore-m7-solution m7-ticketing m7-app m7-check
restore-m7:       ## put the inherited app back to what the previous engineer left (your app/.env and logs go too)
	@rm -rf app && cp -R ../m7/start/app app
	@rm -f var/app.log var/ticketing.log
	@echo "PASS restore-m7"

restore-m7-solution:  ## replace the app with the module 7 reference (fixed README, app/.env in place)
	@rm -rf app && cp -R ../m7/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m7-solution"

m7-ticketing:     ## start the sandbox ticketing API on port 8610 (Ctrl+C stops it)
	uv run python -m mocks.ticketing 8610

m7-app:           ## start the inherited app on port 8600 (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --log-level warning

m7-check:         ## check your module 7 work (the sandbox API and your app must be running)
	uv run python scripts/check_m7.py core

.PHONY: restore-m8 restore-m8-solution m8-ticketing m8-migrate m8-clear m8-test m8-check
restore-m8:       ## put the app and your module 8 files back to their starting state (your app/.env and logs go too)
	@rm -rf app m8 && cp -R ../m8/start/app app && cp -R ../m8/start/work m8
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log
	@echo "PASS restore-m8"

restore-m8-solution:  ## replace the app and your module 8 files with the reference solution
	@rm -rf app m8 && cp -R ../m8/solution/app app && cp -R ../m8/solution/work m8
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m8-solution"

m8-ticketing:     ## start the sandbox ticketing API on port 8610 (Ctrl+C stops it)
	uv run python -m mocks.ticketing 8610

m8-migrate: db-up  ## start the database if needed, create the connector's tables in the schema app and empty them
	uv run python -m app.connector migrate
	uv run python -m app.connector clear

m8-clear:         ## empty the connector's tables so the next sync starts from nothing
	uv run python -m app.connector clear

m8-test:          ## run the connector's tests
	uv run pytest app/tests/test_connector.py

m8-check:         ## check your module 8 work (the sandbox API and the database must be running)
	uv run python scripts/check_m8.py core

.PHONY: restore-m9 restore-m9-solution m9-ticketing m9-migrate m9-app m9-test m9-check
restore-m9:       ## put the app and your module 9 files back to their starting state (your app/.env and logs go too)
	@rm -rf app m9 && cp -R ../m9/start/app app && cp -R ../m9/start/work m9
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log
	@echo "PASS restore-m9"

restore-m9-solution:  ## replace the app and your module 9 files with the reference solution
	@rm -rf app m9 && cp -R ../m9/solution/app app && cp -R ../m9/solution/work m9
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m9-solution"

m9-ticketing:     ## start the sandbox ticketing API on port 8610 (Ctrl+C stops it)
	uv run python -m mocks.ticketing 8610

m9-migrate: db-up  ## start the database if needed, create the tables for the evidence panel and load the synthetic plans and articles
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate

m9-app:           ## start the ticket page on port 8600; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m9-test:          ## run the evidence tests and the entitlement tests
	uv run pytest app/tests/test_evidence.py app/tests/test_entitlement_rule.py

m9-check:         ## check your module 9 work (the sandbox API and the database must be running, port 8600 free)
	uv run python scripts/check_m9.py core

.PHONY: restore-m10 restore-m10-solution m10-mocks m10-migrate m10-app m10-test m10-check
restore-m10:      ## put the app and your module 10 files back to their starting state (your app/.env and logs go too)
	@rm -rf app m10 && cp -R ../m10/start/app app && cp -R ../m10/start/work m10
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m10"

restore-m10-solution:  ## replace the app and your module 10 files with the reference solution
	@rm -rf app m10 && cp -R ../m10/solution/app app && cp -R ../m10/solution/work m10
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m10-solution"

m10-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m10-migrate: db-up  ## start the database if needed, create this module's tables, load the plans, articles and past resolutions
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate

m10-app:          ## start the ticket page on port 8600; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m10-test:         ## run the tests of this module: the model's answers, the governing rule and the assist steps
	uv run pytest app/tests/test_ai_output.py app/tests/test_governing.py app/tests/test_assist.py

m10-check:        ## check your module 10 work (the two mocks and the database must be running, port 8600 free)
	uv run python scripts/check_m10.py core

.PHONY: restore-m11 restore-m11-solution m11-mocks m11-migrate m11-app m11-test m11-check
restore-m11:      ## put the app and your module 11 files back to their starting state (your app/.env and logs go too)
	@rm -rf app m11 && cp -R ../m11/start/app app && cp -R ../m11/start/work m11
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m11"

restore-m11-solution:  ## replace the app and your module 11 files with the reference solution
	@rm -rf app m11 && cp -R ../m11/solution/app app && cp -R ../m11/solution/work m11
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m11-solution"

m11-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m11-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes and audit records
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate

m11-app:          ## start the page and the REST routes on port 8600; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m11-test:         ## run the tests of this module: the read tools, the approval rule and the note action
	uv run pytest app/tests/test_tools.py app/tests/test_approval.py app/tests/test_note_action.py

m11-check:        ## check your module 11 work (the two mocks and the database must be running, port 8600 free)
	uv run python scripts/check_m11.py core

.PHONY: restore-m12 restore-m12-solution m12-mocks m12-migrate m12-test m12-check m12-holdout m12-reviewer
restore-m12:      ## put the app and your module 12 files (evals/) back to their starting state (your app/.env, logs and evals/ go too)
	@rm -rf app evals && cp -R ../m12/start/app app && cp -R ../m12/start/work evals
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m12"

restore-m12-solution:  ## replace the app and your module 12 files with the reference solution (it includes the held-out set)
	@rm -rf app evals && cp -R ../m12/solution/app app && cp -R ../m12/solution/work evals
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m12-solution"

m12-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m12-migrate: db-up  ## start the database if needed, create every table the harness reads and load the seed data (the page is not needed)
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate

m12-test:         ## run the tests of this module: the cases, the grading rule, the report numbers, the two systems and the regression set
	uv run pytest app/tests/test_eval_cases.py app/tests/test_eval_grade.py app/tests/test_eval_report.py app/tests/test_eval_systems.py app/tests/test_eval_regression.py

m12-check:        ## check your module 12 work (the database and the two mocks must be running)
	uv run python scripts/check_m12.py core

m12-holdout:      ## the instructor hands over the held-out set: copy it next to your dev set (use it once, at the end)
	@mkdir -p evals && cp -R ../m12/solution/work/test evals/test
	@echo "PASS m12-holdout: evals/test/v1/cases.jsonl is in place; run it once with: uv run python -m app.evals compare test"

m12-reviewer:     ## (optional section) put the reviewer's labels for the dev set at evals/reviewer/v1.jsonl
	@mkdir -p evals/reviewer && cp ../m12/optional/reviewer-v1.jsonl evals/reviewer/v1.jsonl
	@echo "PASS m12-reviewer: evals/reviewer/v1.jsonl is in place"

.PHONY: restore-m13 restore-m13-solution m13-mocks m13-migrate m13-app m13-test m13-check
restore-m13:      ## put the app back to its module 13 starting state (your app/.env and logs go too)
	@rm -rf app && cp -R ../m13/start/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m13"

restore-m13-solution:  ## replace the app with the module 13 reference solution
	@rm -rf app && cp -R ../m13/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m13-solution"

m13-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m13-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes and audit records, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate

m13-app:          ## start the page and the REST routes on port 8600; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m13-test:         ## run the tests of this module: the egress rule, the guard in the model client and the review facts
	uv run pytest app/tests/test_egress.py app/tests/test_model_guard.py app/tests/test_review.py

m13-check:        ## check your module 13 work (the database and the two mocks must be running)
	uv run python scripts/check_m13.py core

.PHONY: restore-m14 restore-m14-solution m14-mocks m14-migrate m14-app m14-test m14-check
restore-m14:      ## put the app back to its module 14 starting state (your app/.env and logs go too)
	@rm -rf app && cp -R ../m14/start/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m14"

restore-m14-solution:  ## replace the app with the module 14 reference solution
	@rm -rf app && cp -R ../m14/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m14-solution"

m14-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m14-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes and audit records, put back the revoked user, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate

m14-app:          ## start the page and the REST routes on port 8600; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m14-test:         ## run the tests of this module: the rules, the check on drafts, the injection cases, the control tests and the sanitized trace
	uv run pytest app/tests/test_authz_rules.py app/tests/test_screen.py app/tests/test_injection.py app/tests/test_controls.py app/tests/test_trace.py

m14-check:        ## check your module 14 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m14.py core

.PHONY: restore-m15 restore-m15-solution m15-mocks m15-migrate m15-app m15-test m15-check
restore-m15:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 15 starting state (your app/.env and logs go too)
	@rm -rf app evals release var/release && cp -R ../m15/start/app app && cp -R ../m15/start/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log
	@echo "PASS restore-m15"

restore-m15-solution:  ## replace the app and the release/ folder with the module 15 reference solution
	@rm -rf app release && cp -R ../m15/solution/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m15-solution"

m15-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m15-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes, audit records and release runs, put the release at stage replay, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate

m15-app:          ## start the page and the REST routes on port 8600 under release control; it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=on uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m15-test:         ## run the tests of this module: the two release rules, the release state, the page under release control, the gate and shadow mode
	uv run pytest app/tests/test_release_rules.py app/tests/test_release_state.py app/tests/test_release_page.py app/tests/test_release_gate.py app/tests/test_release_shadow.py

m15-check:        ## check your module 15 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m15.py core

.PHONY: restore-m16 restore-m16-solution m16-mocks m16-migrate m16-app m16-test m16-check
restore-m16:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 16 starting state (your app/.env, logs and traces go too)
	@rm -rf app evals release var/release && cp -R ../m16/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@echo "PASS restore-m16"

restore-m16-solution:  ## replace the app with the module 16 reference solution
	@rm -rf app && cp -R ../m16/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m16-solution"

m16-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m16-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes, audit records and release runs, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.observe reset

m16-app:          ## start the page and the REST routes on port 8600; spans go to var/traces.jsonl; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m16-test:         ## run the tests of this module: the two rules, the spans, the report, the privacy scan, the metric instruments and the page with spans
	uv run pytest app/tests/test_observe_rules.py app/tests/test_observe_tracing.py app/tests/test_observe_report.py app/tests/test_observe_privacy.py app/tests/test_observe_meter.py app/tests/test_observe_page.py app/tests/test_observe_wording.py

m16-check:        ## check your module 16 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m16.py core

.PHONY: restore-m17 restore-m17-solution m17-mocks m17-migrate m17-app m17-test m17-check
restore-m17:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 17 starting state (your app/.env, logs, traces and incident documents go too)
	@rm -rf app evals release var/release && cp -R ../m17/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@rm -f deliverables/support/incident-initial.md deliverables/support/incident-recovery.md deliverables/support/pir.md
	@echo "PASS restore-m17"

restore-m17-solution:  ## replace the app with the module 17 reference solution
	@rm -rf app && cp -R ../m17/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m17-solution"

m17-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m17-migrate: db-up  ## start the database if needed, create every table up to this module, load the seed data, empty approvals, notes, audit records and release runs, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.observe reset

m17-app:          ## start the page and the REST routes on port 8600; saved copies older than 60 minutes get no draft; it reloads when you save a Python file (Ctrl+C stops it)
	uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m17-test:         ## run the tests of this module: the two rules, the timeline and the page with the stale-copy rule (the health verdict test belongs to the optional section)
	uv run pytest app/tests/test_incident_rules.py app/tests/test_incident_timeline.py app/tests/test_incident_page.py

m17-check:        ## check your module 17 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m17.py core

.PHONY: restore-m18 restore-m18-solution m18-mocks m18-migrate m18-app m18-test m18-check
restore-m18:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 18 starting state (your app/.env, logs, traces and your written documents go too)
	@rm -rf app evals release var/release && cp -R ../m18/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@rm -f deliverables/support/rollout-plan.md deliverables/support/escalation-reply.md deliverables/support/incident-initial.md deliverables/support/incident-recovery.md deliverables/support/pir.md
	@echo "PASS restore-m18"

restore-m18-solution:  ## replace the app with the module 18 reference solution
	@rm -rf app && cp -R ../m18/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m18-solution"

m18-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m18-migrate: db-up  ## start the database if needed, create every table up to this module (the new one is app.session_events), load the seed data, empty approvals, notes, usage events, audit records and release runs, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.adoption migrate
	uv run python -m app.observe reset

m18-app:          ## start the page and the REST routes on port 8600 with the staged release in control (RELEASE_CONTROL=off turns that off); set ASSIST_PLACEMENT=before_note to move the assist above the note box; it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=$${RELEASE_CONTROL:-on} uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m18-test:         ## run the tests of this module: the rule that sorts a session, the block order, the report and the page with the placement setting
	uv run pytest app/tests/test_adoption_rules.py app/tests/test_adoption_layout.py app/tests/test_adoption_report.py app/tests/test_adoption_page.py

m18-check:        ## check your module 18 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m18.py core

.PHONY: restore-m19 restore-m19-solution m19-mocks m19-migrate m19-app m19-test m19-check
restore-m19:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 19 starting state (your app/.env, logs, traces and your written documents go too)
	@rm -rf app evals release var/release && cp -R ../m19/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@rm -f deliverables/support/adoption-report.md deliverables/support/staged-comparison.md
	@echo "PASS restore-m19"

restore-m19-solution:  ## replace the app with the module 19 reference solution
	@rm -rf app && cp -R ../m19/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m19-solution"

m19-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m19-migrate: db-up  ## start the database if needed, create every table up to this module (the new one is app.practice_cases), load the seed data, empty approvals, notes, usage events, audit records, release runs and stored sessions, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.adoption migrate
	uv run python -m app.metrics migrate
	uv run python -m app.observe reset

m19-app:          ## start the page and the REST routes on port 8600 with the staged release in control (RELEASE_CONTROL=off turns that off); it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=$${RELEASE_CONTROL:-on} uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m19-test:         ## run the tests of this module: how a rate is written down, the funnel and the comparison, and the seeded practice weeks
	uv run pytest app/tests/test_metrics_rates.py app/tests/test_metrics_report.py app/tests/test_metrics_data.py

m19-check:        ## check your module 19 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m19.py core

.PHONY: restore-m20 restore-m20-solution m20-mocks m20-migrate m20-app m20-test m20-check
restore-m20:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 20 starting state (your app/.env, logs, traces and your written documents and assumptions go too)
	@rm -rf app evals release var/release && cp -R ../m20/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@rm -f deliverables/support/assumptions.toml deliverables/support/recommendation.md deliverables/support/guarantee-reply.md
	@echo "PASS restore-m20"

restore-m20-solution:  ## replace the app with the module 20 reference solution
	@rm -rf app && cp -R ../m20/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m20-solution"

m20-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m20-migrate: db-up  ## start the database if needed, create every table up to this module (this module adds none), load the seed data, empty approvals, notes, usage events, audit records, release runs, stored sessions and practice cases, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.adoption migrate
	uv run python -m app.metrics migrate
	uv run python -m app.observe reset

m20-app:          ## start the page and the REST routes on port 8600 with the staged release in control (RELEASE_CONTROL=off turns that off); it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=$${RELEASE_CONTROL:-on} uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m20-test:         ## run the tests of this module: the cost of one successful task, the model and the recorded figures beside the assumptions
	uv run pytest app/tests/test_economics_rules.py app/tests/test_economics_model.py app/tests/test_economics_measured.py

m20-check:        ## check your module 20 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m20.py core

.PHONY: restore-m21 restore-m21-solution m21-mocks m21-migrate m21-app m21-test m21-check
restore-m21:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 21 starting state (your app/.env, logs, traces and your written runbook, ownership table and handover files go too)
	@rm -rf app evals release var/release && cp -R ../m21/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl
	@rm -rf deliverables/support/handover-pack
	@rm -f deliverables/support/runbook.md deliverables/support/ownership.toml deliverables/support/grants.toml deliverables/support/drill-result.json deliverables/support/drill-plan.md deliverables/support/handover-note.md
	@echo "PASS restore-m21"

restore-m21-solution:  ## replace the app with the module 21 reference solution
	@rm -rf app && cp -R ../m21/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m21-solution"

m21-mocks:        ## start the sandbox ticketing API (8610) and the model endpoint with recorded answers (8613); Ctrl+C stops both
	uv run python -m mocks.run ticketing model

m21-migrate: db-up  ## start the database if needed, create every table up to this module (this module adds none), load the seed data, empty approvals, notes, usage events, audit records, release runs, stored sessions and practice cases, put back the one revoked user, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.adoption migrate
	uv run python -m app.metrics migrate
	uv run python -m app.observe reset

m21-app:          ## start the page and the REST routes on port 8600 with the staged release in control (RELEASE_CONTROL=off turns that off); it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=$${RELEASE_CONTROL:-on} uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m21-test:         ## run the tests of this module: can a role run a runbook step, the runbook and the permission table, the ownership table and the pack
	uv run pytest app/tests/test_handover_rules.py app/tests/test_handover_runbook.py app/tests/test_handover_ownership.py

m21-check:        ## check your module 21 work (the database and the two mocks must be running, port 8600 free)
	uv run python scripts/check_m21.py core

.PHONY: restore-m22 restore-m22-solution m22-mocks m22-migrate m22-app m22-test m22-check
restore-m22:      ## put the app, your labelled cases (evals/) and the release/ folder back to their module 22 starting state (your app/.env, logs, traces and your written profiles and product proposal go too)
	@rm -rf app evals release var/release && cp -R ../m22/start/app app && cp -R ../m15/solution/release release
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@mkdir -p evals && cp -R ../m12/solution/work/dev evals/dev && cp -R ../m12/solution/work/regression evals/regression
	@rm -f var/app.log var/ticketing.log var/model.log var/traces.jsonl var/reuse.log
	@rm -rf deliverables/support/profiles
	@rm -f deliverables/support/product-proposal.md
	@echo "PASS restore-m22"

restore-m22-solution:  ## replace the app with the module 22 reference solution
	@rm -rf app && cp -R ../m22/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m22-solution"

m22-mocks:        ## start the sandbox ticketing API (8610), the carrier API (8611) and the model endpoint with recorded answers (8613); Ctrl+C stops all three
	uv run python -m mocks.run ticketing carrier model

m22-migrate: db-up  ## start the database if needed, create every table up to this module (this module adds none), load the seed data, empty approvals, notes, usage events, audit records, release runs, stored sessions and practice cases, put back the one revoked user, empty the trace file, switch both model switches on
	uv run python -m app.connector migrate
	uv run python -m app.evidence migrate
	uv run python -m app.ai migrate
	uv run python -m app.actions migrate
	uv run python -m app.authz migrate
	uv run python -m app.release migrate
	uv run python -m app.adoption migrate
	uv run python -m app.metrics migrate
	uv run python -m app.observe reset

m22-app:          ## start the page and the REST routes on port 8600 with the staged release in control (RELEASE_CONTROL=off turns that off); it reloads when you save a Python file (Ctrl+C stops it)
	RELEASE_CONTROL=$${RELEASE_CONTROL:-on} uv run uvicorn app.main:app --port 8600 --reload --reload-dir app --log-level warning

m22-test:         ## run the tests of this module: map a record through a profile, the profiles and the inventory, the contract for each source
	uv run pytest app/tests/test_reuse_mapping.py app/tests/test_reuse_profile.py app/tests/test_connector_contract.py

m22-check:        ## check your module 22 work (the database and the three mocks must be running, port 8600 free)
	uv run python scripts/check_m22.py core

.PHONY: restore-m23 restore-m23-solution m23-mocks m23-test m23-check
restore-m23:      ## put the app back to its module 23 starting state (your app/.env, logs, your interview log, profile, acceptance test, plan and self-assessment go too)
	@rm -rf app && cp -R ../m23/start/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@rm -f var/app.log var/practical.log
	@rm -rf deliverables/purchasing
	@echo "PASS restore-m23"

restore-m23-solution:  ## replace the app with the module 23 reference solution
	@rm -rf app && cp -R ../m23/solution/app app
	@[ -f app/.env ] || cp app/.env.example app/.env   # the public labs repository ships no .env; start from the example
	@echo "PASS restore-m23-solution"

m23-mocks:        ## start the practice ERP of customer pack three (8612); Ctrl+C stops it
	uv run python -m mocks.run erp

m23-test:         ## run the tests of this module: the acceptance rules, the plan rules, the two measures, the self-assessment, the contract for the third source
	uv run pytest app/tests/test_practical_accept.py app/tests/test_practical_plan.py app/tests/test_practical_measures.py app/tests/test_practical_score.py app/tests/test_practical_contract.py

m23-check:        ## check your module 23 work (the practice ERP must be running)
	uv run python scripts/check_m23.py core

.PHONY: restore-m24 restore-m24-solution m24-test m24-check
restore-m24:      ## put the app back to its module 24 starting state and remove case-study/ and case-study-clone/ (your module 23 files in deliverables/purchasing/ stay; any of the three you do not have is filled from the module 23 reference)
	@rm -rf app && cp -R ../m24/start/app app
	@rm -f var/app.log var/practical.log
	@rm -rf case-study case-study-clone
	@mkdir -p deliverables/purchasing/profiles
	@for f in acceptance-test.md plan-12h.md profiles/erp.toml; do [ -f deliverables/purchasing/$$f ] || cp ../m23/solution/deliverables/purchasing/$$f deliverables/purchasing/$$f; done
	@echo "PASS restore-m24"

restore-m24-solution:  ## replace the app with the module 24 reference solution
	@rm -rf app && cp -R ../m24/solution/app app
	@echo "PASS restore-m24-solution"

m24-test:         ## run the tests of this module: the sources, the figures, the eight rules, the build and reproduce.py, the demo and stories rules, the command line
	uv run pytest app/tests/test_casestudy_sources.py app/tests/test_casestudy_figures.py app/tests/test_casestudy_rules.py app/tests/test_casestudy_build.py app/tests/test_casestudy_story.py app/tests/test_casestudy_cli.py

m24-check:        ## check your module 24 work (nothing needs to be running)
	uv run python scripts/check_m24.py core

.PHONY: restore-m25 restore-m25-solution m25-test m25-check
restore-m25:      ## put the app back to its module 25 starting state (your clock record, role-play marker and four module 25 documents go too; case-study/ and your module 23 files stay)
	@rm -rf app && cp -R ../m25/start/app app
	@rm -f var/app.log var/practical.log var/interview-timer.json var/roleplay.json
	@rm -f deliverables/purchasing/test-explanation.md deliverables/purchasing/plan-30-60-90.md deliverables/purchasing/discovery-readback.md deliverables/purchasing/design-review.md
	@echo "PASS restore-m25"

restore-m25-solution:  ## replace the app with the module 25 reference solution
	@rm -rf app && cp -R ../m25/solution/app app
	@echo "PASS restore-m25-solution"

m25-test:         ## run the tests of this module: the clock, the rules for the explanation and the plan, the two optional rules, the command lines, and the shipped tests of the exercise (two fail until you fix the reader)
	uv run pytest app/tests/test_interview_timer.py app/tests/test_interview_explain.py app/tests/test_interview_plan.py app/tests/test_interview_roleplay.py app/tests/test_interview_design.py app/tests/test_interview_cli.py app/tests/test_exercise_orders.py

m25-check:        ## check your module 25 work (nothing needs to be running)
	uv run python scripts/check_m25.py core
