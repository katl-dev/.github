# Katl

Katl builds **KatlOS**: an installable, upgradeable, systemd-native operating
system for Kubernetes nodes.

> [!IMPORTANT]
> KatlOS is in early development. Current releases are development builds for
> evaluation and testing, not production clusters.

[Download KatlOS](https://github.com/katl-dev/katl/releases/tag/v2026.7.0-dev.3)
· [Installation guide](https://github.com/katl-dev/katl/blob/main/docs/installing.md)
· [Kubernetes bundles](https://github.com/orgs/katl-dev/packages/container/package/kubernetes)
· [Source](https://github.com/katl-dev/katl)

## KatlOS in one minute

KatlOS provides a small, immutable, versioned node OS built around modern
systemd primitives. Katl owns installation, OS updates, rollback, and
generation-scoped node configuration. Kubernetes remains an independently
versioned system extension, so operators can select an exact Kubernetes patch
without rebuilding or redistributing the base OS.

- **Self-contained installation media.** The installer ISO includes the matching
  KatlOS root image.
- **Immutable and recoverable.** Versioned roots, UKIs, systemd-sysext, and
  explicit generations make upgrades and rollback observable.
- **Kubeadm-ready, not a Kubernetes distribution.** Katl prepares and manages
  the node lifecycle; kubeadm and your GitOps stack manage the cluster.
- **Native systemd configuration.** Katl compiles user configuration into
  systemd sysext/confext payloads instead of hiding the host behind a lossy
  abstraction.

## Get started

1. Download the `katl-installer.iso` asset from the
   [current KatlOS development release](https://github.com/katl-dev/katl/releases/tag/v2026.7.0-dev.3).
2. Follow the [installation guide](https://github.com/katl-dev/katl/blob/main/docs/installing.md)
   to install KatlOS and provide node bootstrap configuration.
3. Select a published Kubernetes bundle, for example:

   ```text
   ghcr.io/katl-dev/kubernetes:v1.36.0-katl.3
   ```

   Katl accepts the readable tag, but pinning its OCI manifest digest is
   strongly recommended for reproducible provisioning:

   ```text
   ghcr.io/katl-dev/kubernetes:v1.36.0-katl.3@sha256:<manifest-digest>
   ```

Katl verifies the OCI manifest, bundle metadata, payload digest, size, and
KatlOS runtime compatibility before staging the Kubernetes extension.

## What we publish

| Artifact | Purpose | Location |
| --- | --- | --- |
| KatlOS installer ISO | Self-contained install media | [GitHub Releases](https://github.com/katl-dev/katl/releases) |
| KatlOS install and upgrade images | PXE, installation, and OS updates | [GitHub Releases](https://github.com/katl-dev/katl/releases) |
| Kubernetes extension bundles | Exact, independently versioned Kubernetes payloads | [GHCR](https://github.com/orgs/katl-dev/packages/container/package/kubernetes) |

## Project and support

- Read the [Katl repository](https://github.com/katl-dev/katl) for source and
  architecture documentation.
- Use the [developer guide](https://github.com/katl-dev/katl/blob/main/docs/developing.md)
  to build, test, and contribute.
- Report defects or propose work through
  [GitHub Issues](https://github.com/katl-dev/katl/issues).
- Katl is available under the [MIT License](https://github.com/katl-dev/katl/blob/main/LICENSE).
