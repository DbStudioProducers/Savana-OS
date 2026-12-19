# Technology strategy: measured, selective Rust adoption

**Status:** Accepted
**Decision:** Preserve the existing Savana OS Linux base. Rust is optional for selected components when measured benefits justify its integration and maintenance costs.

## Context

Savana OS is an independent Linux distribution based on Ubuntu 24.04. The project depends on the existing Linux kernel, drivers, boot chain, desktop/session components, and distribution tooling. Replacing mature components or changing languages without a demonstrated need would increase risk to boot, hardware support, installation, and maintenance.

## Decision

- Keep the current Linux distribution base, kernel, drivers, boot tooling, and existing desktop components unless a separate engineering decision justifies a change.
- Do not rewrite the Linux kernel or the operating system in Rust.
- Continue existing components in their current languages and frameworks.
- Consider Rust for new, isolated user-space services (for example selected networking, synchronization, or security services) only when profiling or threat analysis shows a material benefit.
- Rust is not a mandatory language and this project is not Rust-first.
- Savana OS remains independent of Savana AI. Future optional integration must use explicit, versioned Savana Connect contracts.

## Adoption gate

A Rust component may be adopted only after:

1. A reproducible baseline identifies a real performance, reliability, or security problem.
2. A small prototype is compared with the current approach.
3. The result demonstrates a meaningful benefit, including build, packaging, runtime, and maintenance costs.
4. Tests cover behavior, failure modes, permissions, and supported hardware/architectures.
5. The component can be maintained and removed or replaced without destabilizing the distribution.

If the improvement is marginal or uncertain, retain the current implementation.

## Engineering workflow

Preserve working Wi-Fi, boot, installer, and hardware behavior. Test changes in isolated environments before changing ISO or installer workflows. Never run destructive disk operations without identifying the target device and obtaining immediate explicit authorization.

This decision does not block normal Savana OS development or future optional integration with Savana AI.
