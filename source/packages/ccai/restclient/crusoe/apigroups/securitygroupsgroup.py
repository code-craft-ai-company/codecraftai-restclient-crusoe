"""
    .. module:: securitygroupsgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`SecurityGroupsGroup` api
                   group.  Crusoe Cloud v1alpha5 has no security-group
                   resource, so every method raises ``NotImplementedError``.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import Any, Dict, List, Optional

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.model.crusoesecuritygroup import (
    CrusoeSecurityGroup
)
from ccai.restclient.crusoe.specs.crusoesecuritygroupspec import (
    CrusoeSecurityGroupSpec
)


SECURITY_GROUPS_NOT_SUPPORTED = (
    "Crusoe Cloud v1alpha5 has no security-group resource: network access is "
    "controlled by VPC firewall rules "
    "(/projects/{project_id}/networking/vpc-firewall-rules), which this "
    "client does not implement. The former /vpcs/{vpc_id}/security-groups "
    "paths do not exist on the Crusoe API."
)


def _not_supported(*, method: str) -> NotImplementedError:
    """
        Build the error raised by every :class:`SecurityGroupsGroup` method.

        :param method: The name of the method that was called.

        :returns: The ``NotImplementedError`` to raise.
    """
    rtnval = NotImplementedError("SecurityGroupsGroup.{}: {}".format(
        method, SECURITY_GROUPS_NOT_SUPPORTED))
    return rtnval


class SecurityGroupsGroup(RestApiGroup):
    """
        :class:`SecurityGroupsGroup` is kept so existing callers fail with a
        clear reason: Crusoe Cloud v1alpha5 has no security-group resource,
        so every method raises ``NotImplementedError``.
    """

    def create(self, *, spec: CrusoeSecurityGroupSpec,
               aspects: Optional[AspectsCrusoe] = None) -> CrusoeSecurityGroup:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param spec: The :class:`CrusoeSecurityGroupSpec` (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="create")

    def list(self, *, vpc_id: str,
             aspects: Optional[AspectsCrusoe] = None) -> List[CrusoeSecurityGroup]:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param vpc_id: The parent VPC identifier (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="list")

    def set_rules(self, *, vpc_id: str, security_group_id: str,
                  ingress_rules: List[Dict[str, Any]],
                  egress_rules: List[Dict[str, Any]],
                  aspects: Optional[AspectsCrusoe] = None) -> CrusoeSecurityGroup:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param vpc_id: The parent VPC identifier (unused).
            :param security_group_id: The security group identifier (unused).
            :param ingress_rules: The ingress rule set (unused).
            :param egress_rules: The egress rule set (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="set_rules")

    def delete(self, *, vpc_id: str, security_group_id: str,
               aspects: Optional[AspectsCrusoe] = None) -> None:
        """
            Not supported by Crusoe Cloud v1alpha5.

            :param vpc_id: The parent VPC identifier (unused).
            :param security_group_id: The security group identifier (unused).
            :param aspects: Behaviour control for the call (unused).

            :raises: ``NotImplementedError`` always.
        """
        raise _not_supported(method="delete")
