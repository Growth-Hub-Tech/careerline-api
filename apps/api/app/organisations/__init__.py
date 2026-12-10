"""Organisations: everything about an organisation, one module per concern.

The only package that writes the organisation tables (app.models.organisations, recruiting and
audits; tests/test_architecture.py). Routes and other services call these modules:

- access: roles, permissions and the account's organisation role (membership_of)
- membership: the organisation's accounts and the "always keep one owner" rule
- team, audits, capability: the team roster, audits, targets and the heatmap
- recruiting: candidates, invitations and candidate reports
- invitation_completion: a finished test completes its invitation
- export: what the privacy export and erasure need

Import the module you need (`from app.organisations import audits`); this file imports nothing,
so a module here can be imported without loading the others.
"""
