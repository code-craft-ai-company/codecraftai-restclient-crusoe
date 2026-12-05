"""
    .. module:: crusoeclient
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Module that contains the :class:`CrusoeClient` REST client
                   for the Crusoe Cloud API (``api.crusoecloud.com``).

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


import base64
import hashlib
import hmac
import json
import os
import re
import time

from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from requests import Response, Session

from ccai.errors.exceptions import ConfigurationError

from ccai.credentials.crusoeapikeycredential import CrusoeApiKeyCredential

from ccai.restclient.base.restclientbase import RestClientBase

from ccai.restclient.crusoe.aspectscrusoe import (
    AspectsCrusoe, DEFAULT_CRUSOE_ASPECTS
)
from ccai.restclient.crusoe.apigroups.disksgroup import DisksGroup
from ccai.restclient.crusoe.apigroups.imagesgroup import ImagesGroup
from ccai.restclient.crusoe.apigroups.operationsgroup import OperationsGroup
from ccai.restclient.crusoe.apigroups.placementgroupsgroup import (
    PlacementGroupsGroup
)
from ccai.restclient.crusoe.apigroups.securitygroupsgroup import (
    SecurityGroupsGroup
)
from ccai.restclient.crusoe.apigroups.sshkeysgroup import SshKeysGroup
from ccai.restclient.crusoe.apigroups.subnetsgroup import SubnetsGroup
from ccai.restclient.crusoe.apigroups.tagsgroup import TagsGroup
from ccai.restclient.crusoe.apigroups.vmsgroup import VmsGroup
from ccai.restclient.crusoe.apigroups.vpcsgroup import VpcsGroup


CRUSOE_API_HOST = "api.crusoecloud.com"

CRUSOE_API_BASE_LEAF = "/v1alpha5"

# Crusoe request signature version implemented by this client.  Reference:
# https://docs.crusoe.ai/reference/api ("signature version 1.0") and Crusoe's
# own client, github.com/crusoecloud/client-go auth/auth.go.
CRUSOE_SIGNATURE_VERSION = "1.0"

# The characters of an unpadded URL-safe base64 string (RFC 4648 section 5).
SECRET_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def decode_secret_key(*, secret: str) -> bytes:
    """
        Decode a Crusoe API secret into the key used to sign requests.

        Crusoe issues the secret as URL-safe base64 without padding and signs
        with the decoded bytes, not with the text of the secret.  Trailing
        ``=`` padding is tolerated.

        :param secret: The secret of the Crusoe API key.

        :returns: The decoded signing key.

        :raises: :class:`ConfigurationError` when the secret is not URL-safe
            base64.
    """
    unpadded = secret.rstrip("=")

    is_base64url = SECRET_KEY_PATTERN.fullmatch(unpadded) is not None
    if is_base64url and len(unpadded) % 4 == 1:
        is_base64url = False

    if not is_base64url:
        err_msg_lines = ["CrusoeClient credential secret cannot be decoded."]
        err_msg_lines.append(
            "EXPECTED: URL-safe base64 without padding, as issued by Crusoe"
        )
        err_msg_lines.append("FOUND: a secret of {} characters that is not "
                             "URL-safe base64".format(len(secret)))
        err_msg = os.linesep.join(err_msg_lines)
        raise ConfigurationError(err_msg)

    padded = unpadded + "=" * (-len(unpadded) % 4)
    rtnval = base64.urlsafe_b64decode(padded)
    return rtnval


def canonicalize_query(*, params: Optional[Dict[str, Any]],
                       url_query: str = "") -> str:
    """
        Build the canonical query string that Crusoe's signature covers: the
        query parameters sorted by name and joined with ``&``.

        The parameters are gathered the way they are sent: the ones already
        in the URL first, then ``params``, where a ``None`` value is not sent
        and a list value is sent once per item.  Repeated names keep the
        order they are sent in, and names and values are form-encoded.

        :param params: The query parameters passed with the request, or
            ``None``.
        :param url_query: The query string already carried by the request
            URL, without the leading ``?``.

        :returns: The canonical query string, empty when there are no query
            parameters.
    """
    pairs: List[Tuple[str, Any]] = parse_qsl(url_query, keep_blank_values=True)

    if params is not None:
        for name, value in params.items():
            values = value
            is_single = isinstance(value, (str, bytes))
            if not is_single and not hasattr(value, "__iter__"):
                is_single = True
            if is_single:
                values = [value]
            for item in values:
                if item is not None:
                    pairs.append((name, item))

    # list.sort is stable, so repeated names keep the order they are sent in.
    pairs.sort(key=lambda pair: pair[0])

    rtnval = urlencode(pairs)
    return rtnval


def compute_signature(*, signing_key: bytes, path: str, query: str,
                      method: str, timestamp: str) -> str:
    """
        Compute a Crusoe version 1.0 request signature.

        The signed payload is four lines, each ended by a newline: the URL
        path, the canonical query string, the HTTP verb and the value of the
        ``X-Crusoe-Timestamp`` header.  The signature is the HMAC-SHA256 of
        that payload, encoded as URL-safe base64 without padding.  The
        request body is not part of the payload.

        :param signing_key: The decoded secret, see :func:`decode_secret_key`.
        :param path: The URL path of the request, including the API version
            prefix.
        :param query: The canonical query string, see
            :func:`canonicalize_query`; empty when there is no query.
        :param method: The HTTP verb in upper case.
        :param timestamp: The value sent in ``X-Crusoe-Timestamp``.

        :returns: The signature text carried in the Authorization header.
    """
    payload = "{0}\n{1}\n{2}\n{3}\n".format(path, query, method, timestamp)

    digest = hmac.new(signing_key, payload.encode("utf-8"),
                      hashlib.sha256).digest()

    rtnval = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return rtnval


class CrusoeClient(RestClientBase):
    """
        :class:`CrusoeClient` is the typed, aspect-driven REST client for the
        Crusoe Cloud API.  It is built on :class:`RestClientBase` and exposes
        the Crusoe surface — VPCs, subnets, security groups, SSH keys, disks,
        IB placement groups, virtual machines, images, tagging, and async
        operations — through per-domain api groups.

        Authentication uses a :class:`CrusoeApiKeyCredential` (access key id +
        secret).  Every outbound request is HMAC-signed with Crusoe's
        signature version 1.0: an RFC-3339 timestamp is carried in
        ``X-Crusoe-Timestamp`` and the signature over the path, the query
        string, the verb and that timestamp is carried as ``Authorization:
        Bearer 1.0:<access key id>:<signature>``.  All HTTP behaviour is
        carried by :class:`AspectsCrusoe`; no behaviour-modifying decorators
        are used.
    """

    def __init__(self, *, credential: CrusoeApiKeyCredential,
                 host: str = CRUSOE_API_HOST,
                 base_leaf: str = CRUSOE_API_BASE_LEAF,
                 aspects: AspectsCrusoe = DEFAULT_CRUSOE_ASPECTS) -> None:
        """
            Initialize the Crusoe Cloud REST client.

            :param credential: A :class:`CrusoeApiKeyCredential` carrying the
                access key id and secret.
            :param host: Override host name for the REST endpoint.
            :param base_leaf: API base path prefix (e.g. ``/v1alpha5``).
            :param aspects: Default :class:`AspectsCrusoe` applied when a call
                omits an explicit aspects argument.

            :returns: ``None``.

            :raises: :class:`ConfigurationError` when ``credential`` is not a
                :class:`CrusoeApiKeyCredential`, is missing material, or
                carries a secret that is not URL-safe base64.
        """
        if not isinstance(credential, CrusoeApiKeyCredential):
            err_msg_lines = ["CrusoeClient requires a CrusoeApiKeyCredential."]
            err_msg_lines.append("EXPECTED: CrusoeApiKeyCredential")
            err_msg_lines.append("FOUND: {}".format(type(credential).__name__))
            err_msg = os.linesep.join(err_msg_lines)
            raise ConfigurationError(err_msg)

        access_key_id = credential.access_key_id
        secret = credential.secret
        if access_key_id is None or len(access_key_id) == 0:
            raise ConfigurationError(
                "CrusoeClient credential is missing the access key id."
            )
        if secret is None or len(secret) == 0:
            raise ConfigurationError(
                "CrusoeClient credential is missing the secret."
            )

        signing_key = decode_secret_key(secret=secret)

        super().__init__(host=host, credential=credential, aspects=aspects)

        self._base_leaf = base_leaf
        self._access_key_id = access_key_id
        self._secret = secret
        self._signing_key = signing_key

        self._vpcs = VpcsGroup(self)
        self._subnets = SubnetsGroup(self)
        self._security_groups = SecurityGroupsGroup(self)
        self._ssh_keys = SshKeysGroup(self)
        self._disks = DisksGroup(self)
        self._placement_groups = PlacementGroupsGroup(self)
        self._vms = VmsGroup(self)
        self._images = ImagesGroup(self)
        self._tags = TagsGroup(self)
        self._operations = OperationsGroup(self)
        return

    @property
    def base_leaf(self) -> str:
        """
            The API base path prefix for this client.

            :returns: The base leaf string.
        """
        rtnval = self._base_leaf
        return rtnval

    @property
    def vpcs(self) -> VpcsGroup:
        """
            The VPCs api group.

            :returns: The :class:`VpcsGroup` instance.
        """
        rtnval = self._vpcs
        return rtnval

    @property
    def subnets(self) -> SubnetsGroup:
        """
            The subnets api group.

            :returns: The :class:`SubnetsGroup` instance.
        """
        rtnval = self._subnets
        return rtnval

    @property
    def security_groups(self) -> SecurityGroupsGroup:
        """
            The security groups api group.

            :returns: The :class:`SecurityGroupsGroup` instance.
        """
        rtnval = self._security_groups
        return rtnval

    @property
    def ssh_keys(self) -> SshKeysGroup:
        """
            The SSH keys api group.

            :returns: The :class:`SshKeysGroup` instance.
        """
        rtnval = self._ssh_keys
        return rtnval

    @property
    def disks(self) -> DisksGroup:
        """
            The disks api group.

            :returns: The :class:`DisksGroup` instance.
        """
        rtnval = self._disks
        return rtnval

    @property
    def placement_groups(self) -> PlacementGroupsGroup:
        """
            The placement groups api group.

            :returns: The :class:`PlacementGroupsGroup` instance.
        """
        rtnval = self._placement_groups
        return rtnval

    @property
    def vms(self) -> VmsGroup:
        """
            The virtual machines api group.

            :returns: The :class:`VmsGroup` instance.
        """
        rtnval = self._vms
        return rtnval

    @property
    def images(self) -> ImagesGroup:
        """
            The images api group.

            :returns: The :class:`ImagesGroup` instance.
        """
        rtnval = self._images
        return rtnval

    @property
    def tags(self) -> TagsGroup:
        """
            The tags api group.

            :returns: The :class:`TagsGroup` instance.
        """
        rtnval = self._tags
        return rtnval

    @property
    def operations(self) -> OperationsGroup:
        """
            The operations api group.

            :returns: The :class:`OperationsGroup` instance.
        """
        rtnval = self._operations
        return rtnval

    def resolve_aspects(self, *, aspects: Optional[AspectsCrusoe]
                        ) -> AspectsCrusoe:
        """
            Resolve the aspects a call runs with: the explicit ``aspects``
            argument when given, otherwise the aspects supplied to the
            constructor.

            :param aspects: The aspects passed to the call, or ``None``.

            :returns: The :class:`AspectsCrusoe` to apply.
        """
        rtnval = aspects
        if rtnval is None:
            rtnval = self._aspects
        return rtnval

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    def request(self, *, method: str, leaf: str,
                params: Optional[Dict[str, str]] = None,
                json_body: Optional[Union[Dict[str, Any], list]] = None,
                headers: Optional[Dict[str, str]] = None,
                aspects: Optional[AspectsCrusoe] = None) -> Response:
        """
            Issue a single HMAC-signed REST call against the Crusoe API.

            :param method: HTTP method to invoke.
            :param leaf: API leaf path beginning with ``/``.
            :param params: Optional query-string parameters.
            :param json_body: Optional dict/list serialized as the body.
            :param headers: Optional additional request headers.
            :param aspects: Behaviour-control aspects for the call; ``None``
                uses the client's aspects.

            :returns: The :class:`Response` object from the call.
        """
        aspects = self.resolve_aspects(aspects=aspects)

        call_url = self._format_call_url(leaf)
        send_timeouts = (aspects.connection_timeout, aspects.inactivity_timeout)

        body_bytes: Optional[bytes] = None
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")

        signed_headers = self.sign_request(method=method, leaf=leaf,
                                           params=params)
        send_headers: Dict[str, str] = {"Accept": "application/json"}
        if body_bytes is not None:
            send_headers["Content-Type"] = "application/json"
        send_headers.update(signed_headers)
        if headers is not None:
            send_headers.update(headers)

        session = self._signed_session(aspects=aspects)
        response: Response = session.request(method=method, url=call_url,
                                             params=params, data=body_bytes,
                                             headers=send_headers,
                                             timeout=send_timeouts,
                                             verify=self._verify_certificate)
        rtnval = response
        return rtnval

    def sign_request(self, *, method: str, leaf: str,
                     params: Optional[Dict[str, Any]] = None,
                     body_bytes: Optional[bytes] = None) -> Dict[str, str]:
        """
            Compute the authentication headers for a Crusoe request, following
            Crusoe's request signature version 1.0.

            The signature covers the URL path of the call, its canonical
            query string, the HTTP verb and the timestamp, see
            :func:`compute_signature`.  It is keyed by the decoded credential
            secret and sent as ``Authorization: Bearer 1.0:<access key id>:
            <signature>`` together with ``X-Crusoe-Timestamp``.

            :param method: HTTP method.
            :param leaf: API leaf path beginning with ``/``, as passed to
                :meth:`request`.
            :param params: The query-string parameters sent with the request,
                or ``None``.  They are part of the signature, so they must be
                the ones that are sent.
            :param body_bytes: Deprecated and ignored.  The request body is
                not part of Crusoe's signature; the keyword is still accepted
                for callers written against the earlier signature.

            :returns: A dictionary of authentication headers.
        """
        timestamp = self._timestamp()

        call_url = self._format_call_url(leaf)
        url_parts = urlsplit(call_url)

        # The path is signed in its decoded form, as Crusoe's own client
        # does; the leaf carries percent-encoded segments.
        path = unquote(url_parts.path)
        query = canonicalize_query(params=params, url_query=url_parts.query)

        signature = compute_signature(signing_key=self._signing_key,
                                      path=path, query=query,
                                      method=method.upper(),
                                      timestamp=timestamp)

        authorization = "Bearer {0}:{1}:{2}".format(CRUSOE_SIGNATURE_VERSION,
                                                    self._access_key_id,
                                                    signature)

        rtnval: Dict[str, str] = {
            "X-Crusoe-Timestamp": timestamp,
            "Authorization": authorization,
        }
        return rtnval

    def _signed_session(self, *, aspects: AspectsCrusoe) -> Session:
        """
            Return a :class:`Session` to issue the request through.

            :param aspects: Behaviour-control aspects, which may supply a
                pre-created session for tests.

            :returns: A :class:`Session` instance.
        """
        if aspects.session is not None:
            rtnval = aspects.session
            return rtnval

        if self._session is None:
            session = Session()
            session.verify = self._verify_certificate
            self._session = session

        rtnval = self._session
        return rtnval

    def _timestamp(self) -> str:
        """
            Produce an RFC-3339 UTC timestamp for request signing.

            :returns: The timestamp string.
        """
        rtnval = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return rtnval
