# Changelog

Recent journal publication notes. The full archive is in [journal/README.md](journal/README.md).

## 2026-12-30

- [Marlin’s Paper Result Isn’t the 4B Model’s Benchmark](journal/2026/12/2026-12-30-marlin-paper-result-isnt-4b-model-benchmark.md) — The paper’s two-hop memory result, Q4 M4 Max speed test, and full-suite accuracy log are separate; the artifact and internal-reasoning budget matter when comparing them.

## 2026-12-28

- [Claude’s 153 System Queries Do Not Equal Uploads](journal/2026/12/2026-12-28-claudes-153-system-queries-do-not-equal-uploads.md) — The independent report separates one Windows capture with 26 server-requested checks and 20 direct facts plus encrypted output from an offline 153-query/136-field run; those offline fields do not establish what a real session uploaded.

## 2026-12-23

- [A ZDR Model Filter Does Not Lock the Route](journal/2026/12/2026-12-23-a-zdr-model-filter-does-not-lock-the-route.md) — The `zdr=true` model catalog identifies models with at least one ZDR endpoint but does not lock request routing; the current API schema exposes a separate `enforce_verified_zdr` guardrail, with Safety Retention controlled separately.

## 2026-12-18

- [Mistral's Open-Weight License Has a $1B or Service Trigger](journal/2026/12/2026-12-18-mistrals-open-weight-license-1b-or-service-trigger.md) — Mistral 5's Nano and Flash licenses have separate service and group-revenue triggers for a commercial license; the service definition includes embedded-product and relay exclusions, with limited testing and official-product exceptions.

## 2026-12-17

- [Redis's New Key Does Not Revoke the Old One](journal/2026/12/2026-12-17-redis-new-key-does-not-revoke-the-old-one.md) — Redis's current APT and RPM guides require different steps to remove the compromised package-signing key before using its replacement.

## 2026-12-16

- [A Siri Patch Does Not Settle the Hotd0g Report](journal/2026/12/2026-12-16-a-siri-patch-does-not-settle-hotd0g.md) — Apple's iOS 27.3 notes list a Siri path-handling fix, while public sources do not establish whether it addresses the hotd0g report.

## 2026-12-15

- [HCP Terraform Is Back, but Auto-Apply Is Off](journal/2026/12/2026-12-15-hcp-terraform-restored-auto-apply-off.md) — HashiCorp restored HCP Terraform but turned off auto-apply across runs and workspaces; the entry distinguishes approval paths and the extended audit-log window.

## 2026-12-11

- [GitLab's New-Contributor Eval Doesn't Test Instruction Safety](journal/2026/12/2026-12-11-gitlab-new-contributor-eval-instruction-safety.md) — The contribution-evaluation scenario measures onboarding guidance, not adversarial instruction safety; a live work item also exposes a hidden agent-context block.

## 2026-12-10

- [This AI Bill Treats People Scored for Others as Third Parties](journal/2026/12/2026-12-10-this-ai-bill-treats-scored-people-as-third-parties.md) — The House-hosted SAFE AI Act text treats some people scored for another party as non-users and third parties, subject to its coverage and injury tests.

## 2026-12-08

- [SO_REUSEPORT's UID Guard Doesn't Stop This Local TCP Hijack](journal/2026/12/2026-12-08-soreuseport-uid-guard-local-tcp-hijack.md) — A bounded bind-only reproduction of CVE-2026-143532 shows invalid local port admission; the entry explains the scope and upstream fix without publishing exploit code.

## 2026-12-07

- [Claude Code May Spend Your Tokens Drafting Feedback](journal/2026/12/2026-12-07-claude-code-may-spend-tokens-drafting-feedback.md) — Claude Code may draft feedback after certain failures, but drafts stay local until sent; a screenshot's token estimate is not a general cost figure.

## 2026-12-04

- [Cloudflare's Post-Quantum TLS Does Not Automatically Protect Your Origin's Identity](journal/2026/12/2026-12-04-cloudflares-post-quantum-tls-does-not-automatically-protect-origin-identity.md) — Cloudflare's origin documentation separates post-quantum key agreement from ML-DSA certificate authentication.
