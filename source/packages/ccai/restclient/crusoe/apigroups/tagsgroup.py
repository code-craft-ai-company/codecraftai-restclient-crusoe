"""
    .. module:: tagsgroup
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`TagsGroup` api group
                   exposing the Crusoe Cloud resource tagging endpoint.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from typing import Any, Dict, List, Optional

from ccai.errors.exceptions import SemanticError

from ccai.restclient.base.restapigroup import RestApiGroup

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe
)
from ccai.restclient.crusoe.apigroups.groupsupport import (
    PROJECT_RESOURCE_SEGMENTS, SSH_KEYS_SEGMENTS, compose_leaf,
    compose_project_leaf, raise_for_status
)


# Neutral kinds with no Crusoe v1alpha5 resource of their own (see the
# SecurityGroupsGroup and PlacementGroupsGroup notes).
_UNSUPPORTED_RESOURCE_TYPES = {
    "security-group": "Crusoe v1alpha5 has no security-group resource.",
    "placement-group": "Crusoe v1alpha5 has no placement-group resource.",
}


def tags_to_labels(*, tags: List[Dict[str, str]]) -> Dict[str, str]:
    """
        Translate a neutral list-of-single-entry-dict tag set into the Crusoe
        labels-dict payload shape.

        :param tags: A list of single-entry tag dicts.

        :returns: A flattened label key/value dictionary.
    """
    rtnval: Dict[str, str] = {}
    for entry in tags:
        for key, value in entry.items():
            rtnval[key] = value
    return rtnval


class TagsGroup(RestApiGroup):
    """
        :class:`TagsGroup` exposes the Crusoe Cloud resource tagging endpoint.
        Neutral list-of-dict tags are translated into Crusoe's labels-dict
        payload shape internally.
    """

    def apply(self, *, project_id: str, resource_type: str, resource_id: str,
              tags: List[Dict[str, str]],
              aspects: Optional[AspectsCrusoe] = None) -> None:
        """
            Apply a key/value tag set to a resource by PATCH-ing its labels.

            :param project_id: The owning project identifier.
            :param resource_type: The neutral resource type key.
            :param resource_id: The venue-side resource identifier.
            :param tags: A list of single-entry tag dicts.
            :param aspects: Behaviour control for the call; ``None`` uses
                the client's aspects.

            :returns: ``None``.

            :raises: :class:`SemanticError` when the resource type is
                unknown; ``NotImplementedError`` for security groups and
                placement groups, which Crusoe v1alpha5 does not have.
        """
        if resource_id is None or len(resource_id) == 0:
            raise SemanticError("'resource_id' must be a non-empty string.")
        if tags is None:
            raise SemanticError("'tags' must be a list of tag dicts.")

        unsupported = _UNSUPPORTED_RESOURCE_TYPES.get(resource_type, None)
        if unsupported is not None:
            raise NotImplementedError(
                "Cannot tag a {!r}: {}".format(resource_type, unsupported))

        client = self.client
        if resource_type == "ssh-key":
            # SSH keys are per user in v1alpha5, not per project.
            leaf = compose_leaf(base=client.base_leaf,
                                segments=list(SSH_KEYS_SEGMENTS) +
                                [resource_id])
        elif resource_type in PROJECT_RESOURCE_SEGMENTS:
            leaf = compose_project_leaf(base=client.base_leaf,
                                        project_id=project_id,
                                        resource_type=resource_type,
                                        segments=[resource_id])
        else:
            raise SemanticError(
                "Unknown resource_type {!r} for tagging.".format(resource_type)
            )
        body: Dict[str, Any] = {"labels": tags_to_labels(tags=tags)}
        response = client.request(method="PATCH", leaf=leaf,
                                  json_body=body, aspects=aspects)
        raise_for_status(response=response, action="apply tags")
        return
