"""The shared core of both ways of taking an assessment.

- clock: the server is the only clock; a short grace absorbs network lag; time taken is worked
  out on the server.
- idempotency: a request sent again with the same Idempotency-Key gets the first answer back.
- sweeper: a periodic job closes attempts whose time ran out while nobody had them open.

The two delivery modes use it: the adaptive test (app/assessments/test_taking_service.py, one
question at a time) and the fixed form of an organisation assessment
(app/assessments/fixed_form.py, every question at once).
"""

ENGINE_VERSION = "2026.12"
