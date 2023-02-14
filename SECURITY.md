# Security

AegisEye is a research prototype. I haven't connected it to any real door or access hardware, and it isn't meant for real identity decisions.

## Reporting a vulnerability

If you find a security problem, I'd like to hear about it privately first. You can reach me through my GitHub profile, and we can work out a private way to share the details.

A good report names the affected component, shows how to reproduce the issue with synthetic data, and says what you expected and what happened. Logs help too, with personal details removed. Working exploits, credentials and biometric samples are better kept out of public issues.

## Sensitive data

This repo shouldn't hold raw face or eye images, voice recordings, template encryption keys, app secrets, database exports or biometric vectors from real people. The `.gitignore` blocks most of those file types.

If a secret ever leaks, removing it in the next commit doesn't undo the leak. The key has to be revoked, the history checked, and any copies people already pulled treated as exposed.

## What I'm still hardening

Enrollment authorization, replay resistance, liveness checks, audit integrity, matching evaluation, and keeping experimental capture apart from access decisions.
