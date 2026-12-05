"""
    .. module:: placementgroupsgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`PlacementGroupsGroup` api
                   group.  Crusoe Cloud v1alpha5 has no placement-group
                   resource, so every method raises ``NotImplementedError``.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import List, Optional

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.model.crusoeplacementgroup import (
    CrusoePlacementGroup
)
from ccai.restclient.crusoe.specs.crusoeplacementgroupspec import (
    CrusoePlacementGroupSpec
)


PLACEMENT_GROUPS_NOT_SUPPORTED = (
    "Crusoe Cloud v1alpha5 has no placement-group resource; the former "
    "/projects/{project_id}/ib-partitions paths used by this group do not "
    "exist on the Crusoe API."
)


def _not_supported(*, method: str) -> NotImplementedError:
    """
        Build the error raised by every :class:`PlacementGroupsGroup` method.

        :param method: The name of the method that was called.

        :returns: The ``NotImplementedError`` to raise.
    """
    rtnval = NotImplementedError("PlacementGroupsGroup.{}: {}".format(
        method, PLACEMENT_GROUPS_NOT_SUPPORTED))
    return rtnval


class PlacementGroupsGroup(RestApiGroup):
    """
        :class:`PlacementGroupsGroup` is kept so existing callers fail with a
        clear reason: Crusoe Cloud v1alpha5 has no placement-group resource,
        so every method raises ``NotImplementedError``.
    """

    def create(self, *, spec: CrusoePlacementGroupSpec,
               aspects: Optional[AspectsCrusoe] = None) -> CrusoePlacementGroup:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param spec: The :class:`CrusoePlacementGroupSpec` (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="create")

    def list(self, *, project_id: str,
             aspects: Optional[AspectsCrusoe] = None) -> List[CrusoePlacementGroup]:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param project_id: The owning project identifier (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="list")

    def delete(self, *, project_id: str, placement_group_id: str,
               aspects: Optional[AspectsCrusoe] = None) -> None:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param project_id: The owning project identifier (unused).
            :param placement_group_id: The placement group identifier
                (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="delete")
