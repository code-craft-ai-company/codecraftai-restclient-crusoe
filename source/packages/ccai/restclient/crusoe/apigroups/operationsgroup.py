"""
    .. module:: operationsgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`OperationsGroup` api group
                   exposing the Crusoe Cloud long-running operation endpoints.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import Optional

from ccai.errors.exceptions import SemanticError

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.apigroups.groupsupport import (
    compose_project_leaf, raise_for_status, safe_json
)
from ccai.restclient.crusoe.model.crusoeoperationresult import (
    CrusoeOperationResult
)


class OperationsGroup(RestApiGroup):
    """
        :class:`OperationsGroup` exposes the Crusoe Cloud operations endpoints
        consumed by :class:`CrusoeTaskHandle.wait` to poll async operations.

        Crusoe v1alpha5 has no global operations endpoint: operations are
        read per project and per resource collection, e.g.
        ``/projects/{project_id}/compute/vms/instances/operations/{id}``.
    """

    def get(self, *, project_id: str, resource_type: str, operation_id: str,
            aspects: Optional[AspectsCrusoe] = None) -> CrusoeOperationResult:
        """
            Retrieve the status of a single Crusoe operation.

            :param project_id: The project the operation belongs to.
            :param resource_type: The resource type the operation acts on:
                ``vm``, ``disk``, ``vpc`` or ``subnet``.
            :param operation_id: The Crusoe operation identifier.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A :class:`CrusoeOperationResult` record.

            :raises: :class:`SemanticError` when an identifier is empty or the
                resource type is unknown.
        """
        if operation_id is None or len(operation_id) == 0:
            raise SemanticError("'operation_id' must be a non-empty string.")
        if project_id is None or len(project_id) == 0:
            raise SemanticError("'project_id' must be a non-empty string.")

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=resource_type,
                                    segments=["operations", operation_id])
        response = client.request(method="GET", leaf=leaf, aspects=aspects)
        raise_for_status(response=response, action="get operation")

        rtnval = CrusoeOperationResult.from_dict(safe_json(response=response))
        return rtnval
