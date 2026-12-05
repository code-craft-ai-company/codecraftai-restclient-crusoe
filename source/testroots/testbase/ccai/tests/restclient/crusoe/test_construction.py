"""
    .. module:: test_construction
        :platform: Darwin, Linux, Unix, Windows
        :synopsis: Construction and authentication tests for
                   :class:`CrusoeClient`.

    .. moduleauthor:: Myron Walker <myron.walker@gmail.com>
"""

__author__ = "Myron Walker"
__copyright__ = "Copyright 2026, Code Craft AI LLC"
__credits__ = []


from ccai import testbase


from ccai.errors.exceptions import ConfigurationError

from ccai.credentials.basiccredential import BasicCredential
from ccai.credentials.crusoeapikeycredential import CrusoeApiKeyCredential

from ccai.restclient.crusoe.crusoeclient import CrusoeClient
from ccai.restclient.crusoe.apigroups.vpcsgroup import VpcsGroup
from ccai.restclient.crusoe.apigroups.vmsgroup import VmsGroup


def _credential(*, secret: str) -> CrusoeApiKeyCredential:
    rtnval = CrusoeApiKeyCredential(identifier="crusoe-test",
                                    categories=["cloud-venue"],
                                    access_key_id="AKID-TEST",
                                    secret=secret)
    return rtnval


def test_client_construction(crusoe_client: CrusoeClient) -> None:
    """
        The client exposes every api group after construction.
    """
    assert isinstance(crusoe_client.vpcs, VpcsGroup)
    assert isinstance(crusoe_client.vms, VmsGroup)
    assert crusoe_client.base_leaf == "/v1alpha5"
    return


def test_client_rejects_wrong_credential() -> None:
    """
        Constructing the client with a non-Crusoe credential raises
        ConfigurationError.
    """
    bad = BasicCredential(identifier="bad", categories=["basic"],
                          username="u", password="p")
    with testbase.raises(ConfigurationError):
        CrusoeClient(credential=bad)
    return


def test_sign_request_emits_headers(crusoe_client: CrusoeClient) -> None:
    """
        sign_request produces the timestamp header and the signature
        version 1.0 Authorization header that Crusoe documents, and nothing
        else.
    """
    headers = crusoe_client.sign_request(method="GET",
                                         leaf="/v1alpha5/projects/p/vpcs")

    assert sorted(headers.keys()) == ["Authorization", "X-Crusoe-Timestamp"]
    assert len(headers["X-Crusoe-Timestamp"]) > 0

    authorization = headers["Authorization"]
    assert authorization.startswith("Bearer 1.0:AKID-TEST:")

    # An HMAC-SHA256 digest is 32 bytes: 43 characters of unpadded base64.
    signature = authorization[len("Bearer 1.0:AKID-TEST:"):]
    assert len(signature) == 43
    assert "=" not in signature
    return


def test_sign_request_covers_query_and_ignores_body() -> None:
    """
        The signature changes with the query parameters and does not change
        with the request body, which Crusoe's signature does not cover.
    """
    client = CrusoeClient(credential=_credential(secret="SECRET-TEST"))
    client._timestamp = lambda: "2026-12-05T10:11:12Z"

    sig_a = client.sign_request(method="POST", leaf="/x",
                                params={"page_token": "a"})
    sig_b = client.sign_request(method="POST", leaf="/x",
                                params={"page_token": "b"})
    assert sig_a["Authorization"] != sig_b["Authorization"]

    sig_no_body = client.sign_request(method="POST", leaf="/x")
    sig_body_a = client.sign_request(method="POST", leaf="/x",
                                     body_bytes=b"{}")
    sig_body_b = client.sign_request(method="POST", leaf="/x",
                                     body_bytes=b'{"a":1}')
    assert sig_body_a == sig_no_body
    assert sig_body_b == sig_no_body
    return


def test_client_rejects_secret_that_is_not_base64url() -> None:
    """
        The signing key is the URL-safe base64 decoded secret, so a secret
        that cannot be decoded raises ConfigurationError at construction.
    """
    for bad_secret in ["not base64!", "abc+/def", "abcde"]:
        with testbase.raises(ConfigurationError):
            CrusoeClient(credential=_credential(secret=bad_secret))
    return
