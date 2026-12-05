=========================================
Code Craft AI Interop - Crusoe Cloud
=========================================

The ``codecraftai-restclient-crusoe`` package is the venue-specific REST client for Crusoe
Cloud, a GPU-first cloud whose API at ``api.crusoecloud.com`` is closely AWS-shaped: VPCs,
subnets, security groups, virtual machines, disks, and InfiniBand-enabled placement
groups. Crusoe's relatively conventional shape makes it the simplest cloud-shaped AI venue
to slot into the neutral ``CloudProvisioner`` model defined in ``codecraftai-provisioning``.

Highlights
==========

- ``CrusoeClient`` — a ``RestClientBase`` subclass covering compute, networking, storage, SSH-key, and image lookups.
- Crusoe v1alpha5 resource layout — requests go to ``https://api.crusoecloud.com/v1alpha5`` with the paths of Crusoe's own client (``/projects/{project_id}/compute/vms/instances``, ``.../storage/disks``, ``.../networking/vpc-networks``, ``.../networking/vpc-subnets``, ``/users/ssh-keys``, ``/compute/images``); operations are polled per project and resource collection.
- Security groups and placement groups — Crusoe v1alpha5 has no such resources, so ``SecurityGroupsGroup`` and ``PlacementGroupsGroup`` methods raise ``NotImplementedError`` with the reason.
- Typed task handles — long-running operations (instance create, disk attach, snapshot) return typed task handles so the provisioner's verify stage can wait on them with caller-controlled aspects.
- Neutral provisioning model — exercises the ``CloudAcceleratorSpec`` + ``CloudInterconnect`` extensions defined in §7.1 of the design plan.
- Aspects-driven transport — every behaviour-bearing call accepts ``aspects: Optional[AspectsCrusoe] = None`` (``None`` applies the constructor's aspects, default ``DEFAULT_CRUSOE_ASPECTS``); credentials enter as typed ``CrusoeApiKeyCredential`` instances from ``codecraftai-credentials``.

Repository Structure
====================

- ``development/`` - Runtime environment scripts.
- ``repository-setup/`` - Repository homing and setup scripts.
- ``source/packages/ccai/restclient/crusoe/`` - Package source code.
- ``source/testroots/testbase/ccai/tests/restclient/crusoe/`` - TestBase test roots.
- ``specs/`` - Requirements, design, and task documentation (Kiro-style).
- ``userguide/`` - Standards, conventions, and documentation.

Environment Setup
=================

When working in a Codex container:

.. code-block:: bash

   ./development/setup-agent-container

For local development:

.. code-block:: bash

   ./repository-setup/rehome-repository
   ./development/setup-environment

Running Tests
=============

.. code-block:: bash

   source .venv/bin/activate
   testbase testing run --root ./source/testroots/testbase --includes=testbase.ccai.tests

Standards and Conventions
=========================

- Naming conventions: ``userguide/10-02-naming-conventions.rst``
- Code organization: ``userguide/10-01-code-organization.rst``
- Coding standards: ``userguide/10-00-coding-standards.rst``

Additional Resources
====================

- User guide entry point: ``userguide/userguide.rst``
