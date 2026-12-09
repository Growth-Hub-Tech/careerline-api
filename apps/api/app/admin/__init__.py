"""CareerLine staff: admin accounts, their sign-ins and the admin area's rules.

The only writer of platform_admins and admin_sessions. Platform settings admins change (feature
flags, the audit log) stay with their owner, app/platform; admin routes call it.
"""
