"""
    .. module:: groupsupport
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains shared helpers used by the Crusoe
                   api-group classes — URL composition, paging, and HTTP
                   error reclassification.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import os

from typing import Any, Callable, Dict, Iterator, List, Optional
from urllib.parse import quote

from requests import Response

from ccai.errors.exceptions import SemanticError

from ccai.restclient.crusoe.exceptions.crusoeexceptions import (
    CrusoeApiError, CrusoeAuthenticationError
)


# Crusoe v1alpha5 resource layout, taken from Crusoe's generated client
# (github.com/crusoecloud/client-go, swagger/v1alpha5/api_*.go).  Project
# scoped collections live under /projects/{project_id}/<segments>; each also
# exposes its async operations under <collection>/operations/{operation_id}.
VMS_SEGMENTS = ("compute", "vms", "instances")
DISKS_SEGMENTS = ("storage", "disks")
VPC_NETWORKS_SEGMENTS = ("networking", "vpc-networks")
VPC_SUBNETS_SEGMENTS = ("networking", "vpc-subnets")

# Account-level collections (not project scoped).
SSH_KEYS_SEGMENTS = ("users", "ssh-keys")
IMAGES_SEGMENTS = ("compute", "images")

# Neutral resource-type names accepted by the operations api group and
# carried by CrusoeTaskHandle, mapped onto the project-scoped collections.
RESOURCE_TYPE_VM = "vm"
RESOURCE_TYPE_DISK = "disk"
RESOURCE_TYPE_VPC = "vpc"
RESOURCE_TYPE_SUBNET = "subnet"

PROJECT_RESOURCE_SEGMENTS = {
    RESOURCE_TYPE_VM: VMS_SEGMENTS,
    "instance": VMS_SEGMENTS,
    RESOURCE_TYPE_DISK: DISKS_SEGMENTS,
    RESOURCE_TYPE_VPC: VPC_NETWORKS_SEGMENTS,
    RESOURCE_TYPE_SUBNET: VPC_SUBNETS_SEGMENTS,
}


def compose_project_leaf(*, base: str, project_id: str, resource_type: str,
                         segments: Optional[List[str]] = None) -> str:
    """
        Compose the leaf of a project-scoped Crusoe v1alpha5 collection
        (``/projects/{project_id}/<collection>[/<segments>]``).

        :param base: The API base path (e.g. ``/v1alpha5``).
        :param project_id: The owning project identifier.
        :param resource_type: A neutral resource-type name, a key of
            :data:`PROJECT_RESOURCE_SEGMENTS`.
        :param segments: Optional further segments below the collection.

        :returns: The composed leaf path.

        :raises: :class:`SemanticError` when the resource type is unknown or
            a segment is empty.
    """
    collection = PROJECT_RESOURCE_SEGMENTS.get(resource_type, None)
    if collection is None:
        err_msg_lines = ["Unknown Crusoe resource type."]
        err_msg_lines.append("RESOURCE_TYPE: {!r}".format(resource_type))
        err_msg_lines.append("EXPECTED ONE OF: {}".format(
            ", ".join(sorted(PROJECT_RESOURCE_SEGMENTS.keys()))))
        err_msg = os.linesep.join(err_msg_lines)
        raise SemanticError(err_msg)

    all_segments: List[str] = ["projects", project_id]
    all_segments.extend(collection)
    if segments is not None:
        all_segments.extend(segments)

    rtnval = compose_leaf(base=base, segments=all_segments)
    return rtnval


def encode_segment(*, segment: str) -> str:
    """
        Percent-encode a single URL path segment.

        Each segment is encoded independently with no characters left
        unescaped beyond the unreserved set, so embedded slashes and other
        reserved characters cannot break out of the segment.

        :param segment: The path segment to encode.

        :returns: The percent-encoded segment.

        :raises: :class:`SemanticError` when the segment is ``None`` or empty.
    """
    if segment is None:
        raise SemanticError("URL path segment must not be None.")
    if not isinstance(segment, str):
        raise SemanticError("URL path segment must be a string.")
    if len(segment) == 0:
        raise SemanticError("URL path segment must not be empty.")

    rtnval = quote(segment, safe="")
    return rtnval


def compose_leaf(*, base: str, segments: List[str]) -> str:
    """
        Compose a leaf path by percent-encoding each segment independently
        and joining them under ``base``.

        :param base: The API base path (e.g. ``/v1alpha5``).
        :param segments: The ordered list of path segments to encode.

        :returns: The composed leaf path beginning with ``/``.

        :raises: :class:`SemanticError` when any segment is empty / ``None``.
    """
    if segments is None:
        raise SemanticError("compose_leaf requires a non-None segments list.")

    encoded: List[str] = []
    for segment in segments:
        encoded.append(encode_segment(segment=segment))

    trimmed_base = base
    if trimmed_base.endswith("/"):
        trimmed_base = trimmed_base[:-1]

    joined = "/".join(encoded)
    rtnval = "{0}/{1}".format(trimmed_base, joined)
    return rtnval


def raise_for_status(*, response: Response, action: str) -> None:
    """
        Reclassify a non-2xx Crusoe response into a typed exception.

        HTTP 401 and 403 reclassify into :class:`CrusoeAuthenticationError`;
        every other non-2xx status reclassifies into :class:`CrusoeApiError`.

        :param response: The :class:`Response` to inspect.
        :param action: A short description of the attempted action.

        :returns: ``None``.

        :raises: :class:`CrusoeAuthenticationError`, :class:`CrusoeApiError`.
    """
    status = response.status_code
    if 200 <= status < 300:
        return

    err_msg_lines = ["Crusoe API call failed: {}.".format(action)]
    err_msg_lines.append("STATUS: {}".format(status))
    err_msg_lines.append("RESPONSE:")
    err_msg_lines.append(response.text)
    err_msg = os.linesep.join(err_msg_lines)

    if status == 401 or status == 403:
        raise CrusoeAuthenticationError(err_msg)

    raise CrusoeApiError(err_msg)


def safe_json(*, response: Response) -> Dict[str, Any]:
    """
        Parse a response body as a JSON object, degrading to an empty dict.

        :param response: The :class:`Response` to parse.

        :returns: The decoded object, or an empty dict.
    """
    try:
        payload = response.json()
    except ValueError:
        rtnval: Dict[str, Any] = {}
        return rtnval

    if not isinstance(payload, dict):
        rtnval = {}
        return rtnval

    rtnval = payload
    return rtnval


def iter_paged_items(*, fetch_page: Callable[[Optional[str]], Dict[str, Any]],
                     items_field: str = "items",
                     cursor_field: str = "next_page_token"
                     ) -> Iterator[Dict[str, Any]]:
    """
        Iterate a cursor-paginated Crusoe list endpoint.

        The traversal yields every item across every page; it terminates
        when the page payload reports no further cursor token.

        :param fetch_page: Callable accepting the current cursor token
            (``None`` on the first call) and returning a page dict.
        :param items_field: Name of the items field on each page payload.
        :param cursor_field: Name of the next-cursor field on each page.

        :returns: An iterator over the item dictionaries.

        :raises: :class:`CrusoeApiError` when the endpoint returns a cursor
            token that has already been seen (cursor cycle).
    """
    cursor: Optional[str] = None
    seen_cursors: List[str] = []
    while True:
        page = fetch_page(cursor)

        items = page.get(items_field, None)
        if items is None:
            items = []

        for item in items:
            yield item

        next_cursor = page.get(cursor_field, None)
        if next_cursor is None or len(str(next_cursor)) == 0:
            break

        next_cursor_str = str(next_cursor)
        if next_cursor_str in seen_cursors:
            err_msg_lines = ["Crusoe cursor pagination detected a cursor cycle."]
            err_msg_lines.append("REPEATED CURSOR: {}".format(next_cursor_str))
            err_msg = os.linesep.join(err_msg_lines)
            raise CrusoeApiError(err_msg)

        seen_cursors.append(next_cursor_str)
        cursor = next_cursor
    return
