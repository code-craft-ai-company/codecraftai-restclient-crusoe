"""
    .. module:: subnetsgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`SubnetsGroup` api group
                   exposing the Crusoe Cloud subnet endpoints.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import ipaddress
import os

from typing import Dict, List, Optional

from ccai.errors.exceptions import SemanticError

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.apigroups.groupsupport import (
    RESOURCE_TYPE_SUBNET, compose_project_leaf, iter_paged_items,
    raise_for_status, safe_json
)
from ccai.restclient.crusoe.exceptions.crusoeexceptions import (
    CrusoeCidrValidationError
)
from ccai.restclient.crusoe.model.crusoesubnet import CrusoeSubnet
from ccai.restclient.crusoe.specs.crusoesubnetspec import CrusoeSubnetSpec


def cidr_is_contained(*, child_cidr: str, parent_cidr: str) -> bool:
    """
        Test whether ``child_cidr`` is fully contained within ``parent_cidr``.

        :param child_cidr: The candidate subnet CIDR.
        :param parent_cidr: The enclosing VPC CIDR.

        :returns: ``True`` when contained, otherwise ``False``.

        :raises: :class:`CrusoeCidrValidationError` when either CIDR cannot
            be parsed.
    """
    try:
        parent = ipaddress.ip_network(parent_cidr, strict=False)
        child = ipaddress.ip_network(child_cidr, strict=False)
    except (TypeError, ValueError) as xcpt:
        err_msg_lines = ["Failed to parse a CIDR for subnet containment."]
        err_msg_lines.append("CHILD: {!r}".format(child_cidr))
        err_msg_lines.append("PARENT: {!r}".format(parent_cidr))
        err_msg_lines.append("CAUSE: {}".format(xcpt))
        err_msg = os.linesep.join(err_msg_lines)
        raise CrusoeCidrValidationError(err_msg) from None

    if parent.version != child.version:
        rtnval = False
        return rtnval

    rtnval = child.subnet_of(parent)
    return rtnval


def _require_project_id(*, project_id: Optional[str]) -> None:
    """
        Require the project scope that Crusoe v1alpha5 subnet paths carry.

        :param project_id: The project identifier to check.

        :returns: ``None``.

        :raises: :class:`SemanticError` when ``project_id`` is missing.
    """
    if project_id is None or len(project_id) == 0:
        raise SemanticError(
            "'project_id' is required: Crusoe v1alpha5 keeps subnets under "
            "/projects/{project_id}/networking/vpc-subnets.")
    return


class SubnetsGroup(RestApiGroup):
    """
        :class:`SubnetsGroup` exposes the Crusoe Cloud subnet endpoints —
        idempotent create with CIDR-containment validation, transparent
        cursor-paged list, and no-op delete.
    """

    def create(self, *, spec: CrusoeSubnetSpec,
               project_id: Optional[str] = None,
               aspects: Optional[AspectsCrusoe] = None) -> CrusoeSubnet:
        """
            Create a subnet after validating CIDR containment in the VPC.

            :param spec: The :class:`CrusoeSubnetSpec` describing the subnet.
            :param project_id: The owning project identifier; defaults to
                ``spec.project_id``.  Crusoe v1alpha5 keeps subnets under
                ``/projects/{project_id}/networking/vpc-subnets``.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A :class:`CrusoeSubnet` record.

            :raises: :class:`CrusoeCidrValidationError` when the subnet CIDR
                is not contained within the VPC CIDR.
        """
        if spec is None:
            raise SemanticError("'spec' must be a CrusoeSubnetSpec.")

        contained = cidr_is_contained(child_cidr=spec.cidr,
                                      parent_cidr=spec.vpc_cidr)
        if contained is False:
            err_msg_lines = ["Subnet CIDR is not contained within the VPC."]
            err_msg_lines.append("SUBNET_CIDR: {}".format(spec.cidr))
            err_msg_lines.append("VPC_CIDR: {}".format(spec.vpc_cidr))
            err_msg = os.linesep.join(err_msg_lines)
            raise CrusoeCidrValidationError(err_msg)

        if project_id is None:
            project_id = spec.project_id
        _require_project_id(project_id=project_id)

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_SUBNET)
        response = client.request(method="POST", leaf=leaf,
                                  json_body=spec.to_payload(), aspects=aspects)
        raise_for_status(response=response, action="create subnet")

        rtnval = CrusoeSubnet.from_dict(safe_json(response=response))
        return rtnval

    def list(self, *, vpc_id: str, project_id: Optional[str] = None,
             aspects: Optional[AspectsCrusoe] = None) -> List[CrusoeSubnet]:
        """
            List every subnet in a VPC, following paging cursors.

            Crusoe v1alpha5 lists subnets per project; the result is
            filtered to the subnets of ``vpc_id``.

            :param vpc_id: The parent VPC identifier.
            :param project_id: The owning project identifier (required).
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: A list of :class:`CrusoeSubnet` records.
        """
        if vpc_id is None or len(vpc_id) == 0:
            raise SemanticError("'vpc_id' must be a non-empty string.")
        _require_project_id(project_id=project_id)

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_SUBNET)

        aspects = client.resolve_aspects(aspects=aspects)

        def _fetch(cursor: Optional[str]) -> Dict:
            params: Dict[str, str] = {"page_size": str(aspects.page_size)}
            if cursor is not None:
                params["page_token"] = cursor
            response = client.request(method="GET", leaf=leaf,
                                      params=params, aspects=aspects)
            raise_for_status(response=response, action="list subnets")
            page = safe_json(response=response)
            return page

        rtnval: List[CrusoeSubnet] = []
        for entry in iter_paged_items(fetch_page=_fetch, items_field="items"):
            subnet = CrusoeSubnet.from_dict(entry)
            if subnet.vpc_id == vpc_id:
                rtnval.append(subnet)
        return rtnval

    def delete(self, *, vpc_id: str, subnet_id: str,
               project_id: Optional[str] = None,
               aspects: Optional[AspectsCrusoe] = None) -> None:
        """
            Delete a subnet.  An unknown id is treated as already removed.

            :param vpc_id: The parent VPC identifier (not part of the
                v1alpha5 path; kept for compatibility).
            :param subnet_id: The subnet identifier to delete.
            :param project_id: The owning project identifier (required).
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: ``None``.
        """
        if subnet_id is None or len(subnet_id) == 0:
            raise SemanticError("'subnet_id' must be a non-empty string.")
        _require_project_id(project_id=project_id)

        client = self.client
        leaf = compose_project_leaf(base=client.base_leaf,
                                    project_id=project_id,
                                    resource_type=RESOURCE_TYPE_SUBNET,
                                    segments=[subnet_id])
        response = client.request(method="DELETE", leaf=leaf, aspects=aspects)

        status = response.status_code
        if 200 <= status < 300:
            return
        if status == 404:
            return

        raise_for_status(response=response, action="delete subnet")
        return
