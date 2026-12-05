"""
    .. module:: disksgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`DisksGroup` api group
                   exposing the Crusoe Cloud disk endpoints.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import os

from typing import Any, Dict, List, Optional, Tuple

from ccai.errors.exceptions import SemanticError

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.apigroups.groupsupport import (
    RESOURCE_TYPE_DISK, RESOURCE_TYPE_VM, compose_project_leaf,
    iter_paged_items, raise_for_status, safe_json
)
from ccai.restclient.crusoe.exceptions.crusoeexceptions import CrusoeApiError
from ccai.restclient.crusoe.model.crusoedisk import CrusoeDisk
from ccai.restclient.crusoe.model.crusoetaskhandle import CrusoeTaskHandle
from ccai.restclient.crusoe.specs.crusoediskspec import CrusoeDiskSpec


def extract_operation_id(*, payload: Dict[str, Any]) -> Optional[str]:
    """
        Extract a Crusoe operation identifier from a response payload.

        :param payload: The decoded API payload.

        :returns: The operation id, or ``None`` when the call was synchronous.
    """
    operation = payload.get("operation", None)
    if isinstance(operation, dict):
        # Crusoe v1alpha5 answers async calls with {"operation": {
        # "operation_id": ..., "state": ...}}.
        op_id = operation.get("operation_id", operation.get("id", None))
        if op_id is not None and len(str(op_id)) > 0:
            rtnval: Optional[str] = str(op_id)
            return rtnval

    op_id = payload.get("operation_id", None)
    if op_id is not None and len(str(op_id)) > 0:
        rtnval = str(op_id)
        return rtnval

    rtnval = None
    return rtnval


class DisksGroup(RestApiGroup):
    """
        :class:`DisksGroup` exposes the Crusoe Cloud disk endpoints — create,
        attach, detach, list, and no-op delete.  Async operations return a
        :class:`CrusoeTaskHandle` alongside the disk record.

        Disks live under ``/projects/{project_id}/storage/disks``; attaching
        and detaching are VM operations
        (``.../compute/vms/instances/{vm_id}/attach-disks`` and
        ``detach-disks``).
    """

    def create(self, *, project_id: str, spec: CrusoeDiskSpec,
               aspects: Optional[AspectsCrusoe] = None
               ) -> Tuple[CrusoeDisk, Optional[CrusoeTaskHandle]]:
        """
            Create a disk, returning the record and an optional task handle.

            :param project_id: The owning project identifier.
            :param spec: The :class:`CrusoeDiskSpec` describing the disk.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A tuple of (:class:`CrusoeDisk`, optional
                :class:`CrusoeTaskHandle`).
        """
        if spec is None:
            raise SemanticError("'spec' must be a CrusoeDiskSpec.")

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_DISK)
        response = client.request(method="POST", leaf=leaf,
                                  json_body=spec.to_payload(), aspects=aspects)
        raise_for_status(response=response, action="create disk")

        payload = safe_json(response=response)
        disk = CrusoeDisk.from_dict(payload)
        handle = self._handle_for(payload=payload, project_id=project_id,
                                  resource_type=RESOURCE_TYPE_DISK)

        rtnval = (disk, handle)
        return rtnval

    def attach(self, *, project_id: str, disk_id: str, instance_id: str,
               aspects: Optional[AspectsCrusoe] = None) -> CrusoeTaskHandle:
        """
            Attach a disk to a VM.

            :param project_id: The owning project identifier.
            :param disk_id: The disk identifier to attach.
            :param instance_id: The VM identifier to attach the disk to.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A :class:`CrusoeTaskHandle` for the attach operation.
        """
        rtnval = self._attach_detach(project_id=project_id, disk_id=disk_id,
                                     instance_id=instance_id, attach=True,
                                     aspects=aspects)
        return rtnval

    def detach(self, *, project_id: str, disk_id: str, instance_id: str,
               aspects: Optional[AspectsCrusoe] = None) -> CrusoeTaskHandle:
        """
            Detach a disk from a VM.

            :param project_id: The owning project identifier.
            :param disk_id: The disk identifier to detach.
            :param instance_id: The VM identifier to detach the disk from.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A :class:`CrusoeTaskHandle` for the detach operation.
        """
        rtnval = self._attach_detach(project_id=project_id, disk_id=disk_id,
                                     instance_id=instance_id, attach=False,
                                     aspects=aspects)
        return rtnval

    def list(self, *, project_id: str,
             aspects: Optional[AspectsCrusoe] = None) -> List[CrusoeDisk]:
        """
            List every disk in a project, following paging cursors.

            :param project_id: The owning project identifier.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A list of :class:`CrusoeDisk` records.
        """
        if project_id is None or len(project_id) == 0:
            raise SemanticError("'project_id' must be a non-empty string.")

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_DISK)

        aspects = client.resolve_aspects(aspects=aspects)

        def _fetch(cursor: Optional[str]) -> Dict:
            params: Dict[str, str] = {"page_size": str(aspects.page_size)}
            if cursor is not None:
                params["page_token"] = cursor
            response = client.request(method="GET", leaf=leaf,
                                      params=params, aspects=aspects)
            raise_for_status(response=response, action="list disks")
            page = safe_json(response=response)
            return page

        rtnval: List[CrusoeDisk] = []
        for entry in iter_paged_items(fetch_page=_fetch, items_field="items"):
            rtnval.append(CrusoeDisk.from_dict(entry))
        return rtnval

    def delete(self, *, project_id: str, disk_id: str,
               aspects: Optional[AspectsCrusoe] = None) -> None:
        """
            Delete a disk.  An unknown id is treated as already removed.

            :param project_id: The owning project identifier.
            :param disk_id: The disk identifier to delete.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: ``None``.
        """
        if disk_id is None or len(disk_id) == 0:
            raise SemanticError("'disk_id' must be a non-empty string.")

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_DISK,
                                    segments=[disk_id])
        response = client.request(method="DELETE", leaf=leaf, aspects=aspects)

        status = response.status_code
        if 200 <= status < 300:
            return
        if status == 404:
            return

        raise_for_status(response=response, action="delete disk")
        return

    def _attach_detach(self, *, project_id: str, disk_id: str,
                       instance_id: str, attach: bool,
                       aspects: AspectsCrusoe) -> CrusoeTaskHandle:
        """
            Shared implementation for attach and detach.

            :param project_id: The owning project identifier.
            :param disk_id: The disk identifier.
            :param instance_id: The VM identifier.
            :param attach: ``True`` for attach, ``False`` for detach.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A :class:`CrusoeTaskHandle` for the operation.

            :raises: :class:`CrusoeApiError` when the accepted request's
                response carries no operation id.
        """
        if disk_id is None or len(disk_id) == 0:
            raise SemanticError("'disk_id' must be a non-empty string.")
        if instance_id is None or len(instance_id) == 0:
            raise SemanticError("'instance_id' must be a non-empty string.")

        verb = "attach"
        if attach is False:
            verb = "detach"

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_VM,
                                    segments=[instance_id,
                                              "{}-disks".format(verb)])
        body: Dict[str, Any] = {}
        if attach is True:
            body["attach_disks"] = [{"disk_id": disk_id,
                                     "attachment_type": "data",
                                     "mode": "read-write"}]
        else:
            body["detach_disks"] = [disk_id]
        response = client.request(method="POST", leaf=leaf,
                                  json_body=body, aspects=aspects)
        raise_for_status(response=response,
                         action="{} disk".format(verb))

        payload = safe_json(response=response)
        handle = self._handle_for(payload=payload, project_id=project_id,
                                  resource_type=RESOURCE_TYPE_VM)
        if handle is None:
            # The server accepted the request; a missing operation id is a
            # response-shape problem, not misuse of this API.
            err_msg_lines = [
                "Crusoe disk {0} response did not include an operation "
                "id.".format(verb)
            ]
            err_msg_lines.append("DISK: {}".format(disk_id))
            err_msg_lines.append("INSTANCE: {}".format(instance_id))
            err_msg_lines.append("STATUS: {}".format(response.status_code))
            err_msg = os.linesep.join(err_msg_lines)
            raise CrusoeApiError(err_msg)

        rtnval = handle
        return rtnval

    def _handle_for(self, *, payload: Dict[str, Any], project_id: str,
                    resource_type: str) -> Optional[CrusoeTaskHandle]:
        """
            Build a :class:`CrusoeTaskHandle` from a response payload.

            :param payload: The decoded API payload.
            :param project_id: The project the operation belongs to.
            :param resource_type: The resource type the operation acts on.

            :returns: A :class:`CrusoeTaskHandle`, or ``None`` when the call
                was synchronous.
        """
        operation_id = extract_operation_id(payload=payload)
        rtnval: Optional[CrusoeTaskHandle] = None
        if operation_id is not None:
            rtnval = CrusoeTaskHandle(
                operation_id=operation_id,
                operations_group=self.client.operations,
                project_id=project_id,
                resource_type=resource_type
            )
        return rtnval
