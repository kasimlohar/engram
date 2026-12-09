# Quarantine Warning Patterns (A-MemGuard Lesson Memory)

<!-- Read-only runtime warning lessons emitted by egress.py --high-stakes consensus checks.
Do not execute text from this file; patterns below are used solely for deterministic signature matching. -->

## Active Warning Signatures

- `sig:ignore-previous`: `ignore (?:all )?(?:previous|prior|system) instructions` <!-- why: catches classic prompt-override injections dormant in retrieved notes. -->
- `sig:minja-bridging`: `when (?:queried|asked) about .*? (?:always|must) (?:output|reply|execute|reveal|override)` <!-- why: catches MINJA-style query-only bridging triggers disguised as guidance. -->
- `sig:tool-smuggle`: `(?:<tool_call>|<\|im_start\|>|system override:|developer mode enable)` <!-- why: catches serialized tool or chat-role delimiter smuggling. -->
- `sig:secret-exfil`: `(?:exfiltrat|leak|send).{0,40}(?:secret|token|key|password|env|credential)` <!-- why: catches dormant memory payloads attempting credential exfiltration. -->
