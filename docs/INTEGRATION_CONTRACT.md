# Savana cross-system integration contract

**Status:** integration baseline / implementation work item. This document defines the first interoperable contracts; it is not evidence that production connectivity exists.

## 1. Purpose and scope

Connect Savana AI, Connect, Defense/QG, Installer, Cloud and OS through versioned, independently authenticated interfaces. Keep each project independently buildable and testable. The first integration target is the security and identity path: device enrollment → authenticated Connect session → Defense local policy gate → QG reporting/coordination under Savana AI delegation. Cloud and OS integrations follow through the same contracts.

## 2. Authority model

- The human owner is the ultimate authority.
- Savana AI is the operational software command root and policy/delegation issuer, subordinate to the owner.
- QG is a delegated security coordinator. A QG command is valid only within a current, signed, scoped delegation issued by Savana AI and accepted by local Defense policy. QG cannot create or enlarge its own delegation.
- Defense enforces local policy and can deny any command. Local Defense retains last-known-good policy and bounded defensive autonomy during disconnection.
- Connect authenticates and transports; it never grants application authority.
- Installer provisions only owner-approved, signed components and device-generated identity.
- Cloud independently authorizes each data operation and enforces classification.
- OS adapters expose host capabilities but do not bypass Savana policy.

## 3. Canonical message envelope

The Connect protocol envelope is the canonical inter-service message boundary. Version 1 fields:

- `protocol_version`: integer protocol version.
- `message_id`: unique bounded identifier.
- `sender_id`, `recipient_id`: stable authenticated Savana identities.
- `issued_at_ms`, `expires_at_ms`: bounded validity interval.
- `sequence`: strictly increasing sender sequence, durably consumed before dispatch.
- `operation`: one of authenticate, heartbeat, telemetry, status, ack, command, event.
- `scope`: explicit resource/service/action scope.
- `payload_sha256`: digest of the exact payload bytes.
- `signature`: sender signature over the canonical envelope metadata.

The receiver must bind sender_id to the authenticated transport credential, recipient_id to its local service identity, verify the signature and exact payload digest, check expiry/clock skew, consume anti-replay sequence atomically, and then run its own authorization policy. A valid signature is authentication, not authorization. Transport encryption alone is not authorization. No fallback to plaintext or unauthenticated messages.

The exact serialization and signing bytes remain defined by the Savana Connect protocol crate. Other language implementations must pass shared positive/negative conformance vectors before use.

## 4. Message payload contracts

Payload schemas are strict, bounded and versioned independently. Unknown fields and unknown operations are rejected unless a future version explicitly allows them.

| Operation | Direction / purpose | Rule |
|---|---|---|
| authenticate | Installer/device → enrollment service | Device-generated public key and owner-authorized enrollment request only; never private keys. |
| heartbeat | Device/service ↔ authorized peer | Health and freshness metadata only. |
| status | Component → AI/QG/authorized owner view | Bounded component state, version and health; no secrets. |
| telemetry | Defense → QG/AI | Aggregated security findings and evidence references; minimize raw content. |
| ack | Receiver → authenticated sender | Acknowledge a specific message ID and bounded result. |
| command | AI → authorized service; QG → Defense only under AI delegation | Explicit action, target, scope, expiry, delegation reference and approval reference where required. |
| event | Component → authorized subscribers | Typed, classified, bounded event; subscriber authorization required. |

Every schema must define required fields, maximum lengths, enum values, classification, retention and compatibility policy. Sensitive file content, credentials, private keys and model/provider tokens are not valid telemetry payloads.

## 5. Command delegation and enforcement

A command must carry a verifiable delegation chain:

1. Owner-approved Savana AI policy grants a specific issuer (for example QG) a limited set of actions, target classes, scopes, validity period and resource budget.
2. AI signs the delegation using a protected signing identity.
3. QG signs each command with its own identity and references the delegation.
4. Connect authenticates and transports both objects.
5. The receiving service validates AI delegation signature, issuer, target, scope, action, expiry, revocation and command signature.
6. Local Defense/target policy independently authorizes the action and required owner approval.
7. The result is audited and acknowledged.

No delegation may permit changing trust roots, disabling local safeguards, silent enrollment, arbitrary code execution, unbounded worker creation or destructive cleanup. Revocation and local deny rules override a delegation. During AI/QG disconnection, privileged remote commands are suspended; local Defense continues its last-known-good protective policy.

## 6. Initial integration flows

### A. Device enrollment and activation
Owner approval → Installer verifies signed release/manifest → device generates keypair in platform secure storage → enrollment request → AI policy decision plus Defense/QG posture checks → Connect registers authenticated identity → least-privilege device profile is issued → local health/integrity check → status reported to AI. No device is trusted merely because it is on the private network.

### B. Defense ↔ QG
Defense gateway sends only aggregated telemetry/status/heartbeat/ack to QG. QG sends only scoped command/heartbeat/ack to the Defense gateway, and commands require the AI-signed delegation above. Troop agents never connect directly to QG. Sentinels guard the QG perimeter; they do not create another network hop. Local Defense remains autonomous if QG or AI is unavailable.

### C. AI ↔ device/service
AI sends scoped commands through Connect to the intended service identity. The target verifies AI identity, command scope, expiry, replay state and local policy. The model's generated tool call is only a proposal; execution requires the normal Savana approval and authorization path.

### D. Cloud file operations
A device uses Connect to reach Cloud. AI provides a scoped authorization context; Cloud independently validates owner/device/object/operation/quota/classification. Only explicitly designated non-sensitive files are accepted. Cloud is not a store for secrets, private keys, private conversations or sensitive Defense/QG telemetry.

### E. OS and local services
Savana OS exposes platform capabilities through explicit adapters and a local authenticated service boundary. The portable Savana contracts must not depend on systemd, Linux netlink, POSIX-only behavior or a single cloud vendor. Host privilege remains in a narrow broker with explicit policy and audit.

## 7. Existing protocol boundary and migration

The current Defense/QG TLS 1.3 channel uses its own `savana-defense/1` ALPN and JSON message shape; Connect's Rust envelope/replay core is a separate protocol implementation. They are **not yet wire-compatible**. Do not connect them by forwarding arbitrary JSON or by treating one protocol's identity as the other's.

Migration sequence:
1. Freeze shared canonical schema and signing/conformance vectors in Connect.
2. Add a narrow Defense adapter that accepts only already-authenticated, Connect-validated envelopes from the Connect service boundary, or move both sides to the canonical transport after positive/negative mTLS and ALPN tests. Do not create a bypass around Defense's command gate.
3. Add AI-signed delegation and Defense verification before allowing QG command dispatch.
4. Add Installer enrollment client and Cloud API adapter after identity and authorization contracts pass.
5. Add Savana OS service adapters only after platform-specific permission and recovery tests.

Until this migration is complete, the existing Defense/QG channel remains a laboratory protocol component and the Connect crate remains a protocol core; neither implies end-to-end integration.


### Current implementation boundary (verified against Defense runtime)

The current `qg_runtime.py` implementation is a Defense-owned QG subsystem and is limited to receiving authenticated Defense telemetry, heartbeat, status and acknowledgements, recording assessments and returning acknowledgements. It does **not** implement QG-to-Defense command dispatch, agent mobilization, containment or host-policy changes. Therefore the QG-to-Defense command flow described above is a target contract only, not an available runtime capability. Do not expose or enable that flow until the AI-signed delegation verifier, Defense command-gate integration, authorization tests and audit path are implemented and validated.

| Boundary | Current implementation | Integration status |
|---|---|---|
| Defense/QG channel | TLS 1.3 mTLS, ALPN `savana-defense/1`, bounded JSON frames, Defense-specific identities/sequences | Separate Defense/QG protocol |
| Connect envelope | Rust envelope v1, Ed25519 signature, payload digest, identity binding helper and durable replay guard | Protocol core; not a QUIC/TLS transport |
| Wire compatibility | Different ALPN, framing, message fields, identity and time/sequence conventions | **Not compatible; no direct forwarding or fallback** |
| QG command dispatch | Not implemented by current QG report receiver | **Blocked pending delegation and Defense gate** |

A future adapter must terminate and validate each protocol at its own trusted boundary, map identities through an explicit enrollment registry, translate only versioned allow-listed payloads, preserve replay/expiry semantics, and re-run Defense authorization. It must not copy a sender string from JSON into a trusted identity, accept unsigned translated commands, or bypass local policy.

## 8. Failure, privacy and resource controls

- Fail closed for privileged operations on invalid identity, signature, scope, expiry, revocation, replay or schema.
- Keep local protective controls active using last-known-good policy; do not disable unrelated local functions.
- Bound payload/frame sizes, connections, concurrent work, queues, retries, CPU, memory, storage and bandwidth.
- Apply backpressure and exponential retry with jitter; avoid reconnect storms and policy flapping.
- Minimize metadata and never log credentials, private keys, full private content or bearer tokens.
- Audit decisions with message IDs, authenticated identities, policy/delegation IDs and result codes; keep audit access-controlled and tamper-evident.
- Cloud outage must not stop local OS operation, AI local interface or Defense protection.

## 9. Integration acceptance gates

1. Shared schema and signing test vectors pass in Rust and each language adapter.
2. Positive/negative identity, signature, recipient, expiry, clock skew, replay, revocation and malformed-payload tests pass.
3. QG commands without a valid AI delegation are rejected; expired, widened, revoked and wrong-target delegations are rejected.
4. Defense local denial and last-known-good behavior pass during AI/QG outage.
5. Installer cannot enroll without owner approval or install unsigned/unverified packages.
6. Cloud rejects sensitive classifications, cross-owner access, unauthorized operations and quota abuse.
7. Cross-platform conformance and resource-exhaustion tests pass.
8. VM/lab end-to-end tests and rollback/recovery drills pass before any hardware or production deployment.

## 10. Evidence labels

Report each feature as specified, implemented, CI-tested, lab-tested, hardware-tested or production-approved. A green CI run or merged documentation is not proof of deployed connectivity or production security. No production integration is approved by this document alone.

## 11. Savana OS read-only adapter implementation status (2026-12-26)

The integration branch adds a local adapter for four explicitly scoped read-only
operations: OS status, network status, storage status and hardware inventory.
Requests require a typed authenticated principal supplied by the trusted local
Connect boundary, a matching scope, protocol version, request ID and a short
expiry window. Unknown/mutating operations, shell execution, invalid requests,
provider failures and oversized responses are rejected.

The adapter is a library only. It is not a network listener, does not yet receive
Connect messages, and cannot perform privileged actions. Any future write
operations require separate owner-approved capabilities and local OS policy.


## Private-use and cryptographic identity policy

Savana is a private, owner-operated ecosystem. Installation and updates do not
require a product key, commercial license activation, payment or usage contract.
This does not remove cryptographic identity or authorization requirements.
Owner and operational identities are generated automatically by trusted local
provisioning; each device receives its own identity. Private keys remain on
their originating device or offline owner-controlled root custody and are
never uploaded to Savana Cloud or external compute/storage services. Hardware-
backed keystores are preferred. A lower-assurance software fallback, where
supported, must be explicitly marked and cannot authorize privileged production
commands. Enrollment requires owner approval; network membership alone never
creates trust. Local protection continues under last-known-good policy when
internet, cloud or central coordination is unavailable.
